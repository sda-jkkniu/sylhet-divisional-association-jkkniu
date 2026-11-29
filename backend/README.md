# SDA Backend — FastAPI

Backend for the Sylhet Divisional Association – JKKNIU website and
Association Management System.

## Phase 6 — Backend Foundation

- **D1:** FastAPI project scaffold (`app/main.py`, `app/core/`, `app/api/`, `app/db/`)
- **D2:** Environment configuration via `pydantic-settings` (`app/core/config.py`)
- **D3:** PostgreSQL connection via SQLAlchemy (`app/db/session.py`, `check_database()`)
- **D4:** Health Check API (`app/api/v1/health.py`, `GET /api/v1/health`)
- **D5:** CORS (from `ALLOWED_ORIGINS`), security headers, 10 MB request limit
- **D6:** Versioned API structure (`app/api/v1/`, standard error format)
- **D7:** Automated tests (`tests/`, `pytest`) and lint/format (`ruff`)
- **Phase 7 Step 1:** Database models (`app/db/models/`, 21 tables) + Alembic

## Setup (Cloud Workspace / local development)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example ../.env   # then fill in real values locally — never commit .env
uvicorn app.main:app --reload --port 8000
```

- API root: http://localhost:8000/
- Health check: http://localhost:8000/api/v1/health
- Interactive docs: http://localhost:8000/docs

## Tests & lint

```bash
.venv/bin/python -m pytest -v   # 17 tests: health, CORS, security, models, seed
.venv/bin/ruff check app tests conftest.py alembic
.venv/bin/ruff format --check app tests conftest.py alembic
```

PostgreSQL must be running locally for the health test that checks a
real database connection (`pg_ctlcluster 16 main start`).

## Database (Phase 7)

- Models live in `app/db/models/` — 21 tables, UUID primary keys,
  `created_at`/`updated_at` on every table.
- The membership rule (one live membership per student) is a Partial
  Unique Index on `memberships.student_id`, not just app code.
- Migrations use Alembic. The URL comes from settings (`DATABASE_URL`),
  never from `alembic.ini`.

```bash
.venv/bin/alembic revision --autogenerate -m "describe the change"
.venv/bin/alembic upgrade head      # apply
.venv/bin/alembic downgrade base    # roll everything back
.venv/bin/alembic check             # models vs database in sync?
```

## Authentication (Phase 8 Step 1)

- Passwords: bcrypt, cost 12. Plain passwords are never stored.
- `POST /api/v1/auth/login` — email + password; sets an
  `access_token` cookie (JWT, 8 hours) and a `refresh_token` cookie
  (opaque, 7 days). Both are httpOnly.
- `POST /api/v1/auth/refresh` — rotates the refresh token. Replaying
  an already-rotated token is treated as theft: every refresh token
  of that user is revoked.
- `POST /api/v1/auth/logout` — revokes the refresh token, clears
  cookies. `GET /api/v1/auth/me` — the logged-in user.
  `POST /api/v1/auth/change-password` — also revokes all refresh
  tokens, so every session must log in again.
- Lockout: 5 failed logins inside 15 minutes lock the account for
  15 minutes (HTTP 423). Auth events are written to `audit_logs`.
- Note: logout revokes the refresh token and clears the cookies,
  but an already-issued access token stays valid until it expires
  (at most 8 hours) — that is normal for stateless JWTs; the
  frontend deletes the cookies, so the user is logged out.
- The access token is also accepted as an `Authorization: Bearer`
  header (API clients and tests).
- Admin accounts are created by the `create_admin.py` script
  (Phase 8 Step 3) — there is no public registration endpoint.

## RBAC (Phase 8 Step 2)

- Permissions are named `resource.action` (22 total). The final
  9-role matrix lives in `scripts/seed.py` (`ROLE_PERMISSIONS`) —
  89 assignments. Cross-checked with Phase 2/3: committee positions
  are managed by SA, PR, GS (`committees.manage`); contact messages
  are visible to SA, GS, WOC only (`contact_messages.view`).
- Use `Depends(require_permission("students.view"))` on an endpoint.
  A denied request writes an `auth.permission_denied` audit row and
  answers 403.
- Re-running the seed syncs the matrix: assignments removed from
  `ROLE_PERMISSIONS` are deleted from the database too.

## Password reset (Phase 8 Step 2)

- `POST /api/v1/auth/forgot-password` always answers the same
  generic message, whether or not the email has an account. The
  token is stored SHA-256 hashed, valid for 1 hour, single-use; a
  new request invalidates earlier unused tokens.
- `POST /api/v1/auth/reset-password` sets the new password and
  revokes every refresh token, so all sessions must log in again.
- Delivery: in development the token is returned in the
  forgot-password response (no email route exists yet); in
  production it must be sent by email (Phase 17).

## Public API (Phase 9 Step 1)

- Read-only, no login: `GET /api/v1/public/home` (notices, upcoming
  events, current committee, gallery preview, stats),
  `/public/notices`, `/public/news`, `/public/events`,
  `/public/committees`, `/public/students`, `/public/gallery/albums`,
  `/public/reference/districts`, `/public/reference/departments`.
  Each list/detail also exists (`/public/notices/{id}` etc.).
- Only published / consented data: notices and news need
  `is_published=true`; events must be published, ongoing or
  completed (draft/cancelled answer 404); students need
  `public_directory_consent=true`.
- Restricted student data (phone, email, university student ID,
  district, upazila, addresses) never appears in a public
  response, and there is no district filter. A photo URL appears
  only when `profile_photo_consent=true`.
- Lists are paginated: `?limit=` (default 20, clamped to 50) and
  `?offset=` (default 0); body is
  `{"total", "limit", "offset", "items"}`. Students also filter by
  `?department=` (code, e.g. STAT), `?session=` and `?status=`.

## Student API (Phase 10 Step 1)

- Admin student management, all under `/api/v1/students`, login
  required: `POST /students` (`students.create`), `GET /students`
  and `GET /students/{id}` (`students.view`), `PATCH /students/{id}`
  and `DELETE /students/{id}` (`students.edit`). Create/edit belong
  to Super Admin and Student/Data Manager only.
- List: `?q=` search, `?department=` (code), `?session=`,
  `?district=` (name), `?status=` (current/alumni), `?limit=` (clamped
  to 50), `?offset=`; `?include_inactive=true` shows deactivated
  students to privileged roles only.
- Privacy: sensitive fields (phone, email, university student ID,
  district, upazila, addresses) are returned only to Super Admin,
  President, General Secretary and Student/Data Manager. A Member
  (or any other `students.view` holder) gets the basic shape only,
  searches by name only, and never sees deactivated students.
- Duplicates: a taken university student ID or email answers 409
  (`conflict`). `DELETE` is a soft-delete (`is_active=false`,
  never hard-deleted); `PATCH {"is_active": true}` reactivates.
  Create/update/deactivate write audit rows (`students.created`,
  `students.updated`, `students.deactivated`).
- Step 2 hardening: student IDs are trimmed and compared
  case-insensitively, emails are trimmed and lowercased on write,
  and functional unique indexes enforce both at the database level
  (migration `a9eb7c9facc4`); a race between the pre-check and the
  insert still answers 409. Edit/deactivate audits record every
  changed field as `old_value` → `new_value` (including the consent
  flags `public_directory_consent` and `profile_photo_consent`).
- Step 3 bulk import/export (new deps `openpyxl`, `python-multipart`):
  `GET /students/import/template` (CSV, or XLSX with `?format=xlsx`)
  downloads the empty template with the exact headers plus one
  [MOCK] example row; `POST /students/import/preview` validates a
  CSV/XLSX file (max 5 MB, max 1000 rows) and reports valid/invalid
  rows, per-row errors and in-file/database duplicates without
  writing anything; `POST /students/import` inserts only the valid
  rows (one `students.imported` audit row each, `source: bulk_import`);
  `GET /students/export` downloads the filtered list as CSV with
  the same privacy shaping as the list endpoint. Import columns:
  full_name, full_name_bn, department_code, session, district_name,
  upazila, university_student_id, phone, email, current_address,
  permanent_address, status (current/alumni), public_directory_consent,
  profile_photo_consent (TRUE/FALSE).

## Member API (Phase 11 Step 1)

- `GET /members/me` — the caller's own linked student record
  (full shape — own data). 404 when no student is linked to the
  account or the linked student is deactivated.
- `PATCH /members/me` — a Member updates only the five OD-09
  fields: `phone`, `email`, `current_address`,
  `public_directory_consent`, `profile_photo_consent`. Any other
  field is rejected (422); a taken email answers 409. Every change
  writes a `members.profile_updated` audit row with
  `old_value` → `new_value` per field.
- `POST /students/{id}/link-user` (`students.edit`) — link an
  existing login account to a student. One account per student
  and one student per account (unique `users.student_id`,
  migration `1b2085fd15d6`); conflicts answer 409; audited as
  `students.user_linked`.

## Membership API (Phase 11 Step 2)

- `POST /memberships/apply` — public, no login (FR-MEM-02).
  Multipart form: student fields (full_name, department_code,
  session, district_name, upazila, university_student_id, phone,
  email, addresses, status) + two mandatory documents
  (`student_id_document`, `address_proof_document`, <=5 MB each,
  PDF/JPG/PNG/WebP). Creates the student when new (or links the
  existing one by student ID), a pending membership with
  application ID `SDA-YYYY-NNNN`, both documents, a
  `MembershipHistory` row and a `memberships.applied` audit row.
  A second live (pending / under review / active) application
  for the same student answers 409. Rate-limited to 5
  applications per hour per IP (`app/core/rate_limit.py`,
  per-process in-memory). Documents are stored under
  `backend/uploads/memberships/<membership-id>/` — private,
  never served as static files (the folder is gitignored and
  excluded from batch pushes).
- `GET /memberships` / `GET /memberships/{id}`
  (`memberships.view`) — list (status filter, search by
  application ID / membership number / name / student ID) and
  detail with documents and status history.
- `POST /memberships/{id}/under-review`
  (`memberships.review`) — pending -> under review.
- `POST /memberships/{id}/approve` (`memberships.review`) —
  pending/under review -> active. Assigns Membership ID
  `SDA-M-YYYY-NNNN` (migration `52e48685d13c`), a 1-year term
  (`valid_from` now, `valid_until` +365 days), creates or links
  the student's User account, grants the `Member` role and
  returns a one-time temporary password exactly once in the
  response — never stored plain, never logged, never in any
  audit row. A student without an email cannot be approved (400).
- `POST /memberships/{id}/reject` (`memberships.review`) —
  pending/under review -> rejected; `{"reason": "..."}` is
  mandatory. A rejected student may apply again.
- `GET /memberships/{id}/documents/{document_id}`
  (`memberships.review` only) — downloads one private document.
  Every status change writes `MembershipHistory` + audit, with
  the `old_value` -> `new_value` field pattern in the audit
  details for the changed fields.

## Membership status (Phase 11 Step 3)

- `MembershipStatus` gained `expired` and `suspended`
  (migration `fbd8f79b47e0`; no DDL — the column is VARCHAR, so
  the values are valid once the Python enum knows them).
- `POST /memberships/{id}/renew` (`memberships.review`) —
  active or expired -> active for one more year: an active term
  extends from the current `valid_until`, an expired term starts
  fresh from now. Optional `{"note": "..."}`.
- `POST /memberships/{id}/suspend` / `POST
  /memberships/{id}/reactivate` (`memberships.review`) — active
  <-> suspended; `{"reason": "..."}` is mandatory for both.
- `POST /memberships/expire-overdue` (`memberships.review`) —
  flips every active membership past its `valid_until` to
  expired (one history + audit row each); returns
  `{"expired_count", "expired_ids"}`. Call it from an admin
  action or a cron (Phase 17).
- `GET /memberships/{id}/history` (`memberships.view`) — the
  full status timeline (`MembershipHistory`: old -> new, note,
  who, when) plus the membership's audit rows.

## Committee API (Phase 12 Step 1)

- `POST /committees` (`committees.manage`) — create a committee
  (`name`, `name_bn`, `committee_type` executive/advisory/other,
  `term_start`, `term_end`, `is_current`, `description`).
  `term_end` must be on or after `term_start` (400).
- `GET /committees` / `GET /committees/{id}`
  (`committees.view`) — list (filters `committee_type`,
  `is_current`, name search) and detail with positions and
  members, privacy-shaped like the student list (full shape for
  executive roles, basic shape otherwise).
- `PATCH /committees/{id}` (`committees.manage`) — partial
  update with field-level audit (`committees.updated`,
  `old_value` -> `new_value`).
- `DELETE /committees/{id}` (`committees.manage`) — only an
  empty, non-current committee (409 otherwise), audited as
  `committees.deleted`.
- **`is_current` is per `committee_type`:** marking a committee
  current archives only the previous current committee of the
  SAME type (audited as `committees.current_changed`), so one
  active Executive and one active Advisory council coexist.
  `committee_type` lives on the `committees` table (migration
  `de49ee1d308b`, server default `executive`).

## Committee positions & members (Phase 12 Step 2)

- `POST /committees/{id}/positions` (`committees.manage`) —
  create a position (`title`, `title_bn`, `max_members`,
  `sort_order`); `PATCH /committees/{id}/positions/{position_id}`
  — edit with field-level audit; `DELETE` — only when no
  members are assigned (409 otherwise). A duplicate title in
  the same committee answers 409; `max_members` cannot be
  lowered below the current member count.
- `POST /committees/{id}/members` (`committees.manage`) —
  assign a student to a position; `PATCH
  /committees/{id}/members/{member_id}` — move to another
  position in the same committee (old -> new position audited);
  `DELETE` — remove from the committee (obyaahoti).
- **409 guards:** inactive students cannot be assigned; one
  student holds at most one position per committee (unique
  constraint backstop); a full position (`max_members`
  reached) rejects new members; the same position title in two
  committees with overlapping terms is rejected.
- Every position/member change is audited
  (`committee_positions.created/updated/deleted`,
  `committee_members.assigned/position_changed/removed`).

## Committee RBAC, public sync & audit (Phase 12 Step 3)

- All committee write endpoints require `committees.manage`
  (Super Admin, President, General Secretary); `Member` gets
  403 and unauthenticated callers 401 (verified for all 9
  write endpoints in `tests/test_committee_public_sync.py`).
- The public committee shape now includes `committee_type`,
  and `/public/home` prefers the current **Executive**
  committee when an Advisory council is current at the same
  time (per-type `is_current`). Public pages hide members
  without `public_directory_consent` and deactivated
  (`is_active=False`) students.
- The audit trail is verified end to end: create archives the
  previous same-type current committee
  (`committees.current_changed`), rename writes
  `committees.updated` with `old_value` -> `new_value`.

## Event API (Phase 13 Step 1)

- `POST /events` (`events.create`) — create an event; it
  always starts as `draft`. `slug` is auto-generated from the
  title (unique, 409 on a clash) or supplied explicitly
  (lowercase letters/digits/hyphens, 400 otherwise).
- `GET /events` / `GET /events/{id-or-slug}`
  (`events.view`) — list (filters `status`, name search,
  `upcoming`) and detail, by UUID id or by slug.
- `PATCH /events/{id-or-slug}` (`events.edit`) — partial
  update with field-level audit. Status follows the lifecycle
  `draft -> published -> ongoing -> completed` (any
  non-terminal status may go `cancelled`; `completed` and
  `cancelled` are terminal — 409 otherwise). A title change
  never renames the slug; `end_time` must be on or after
  `event_date` (400); `max_participants` cannot drop below
  the active registration count (409).
- `DELETE /events/{id-or-slug}` (`events.edit`) — only a
  draft event with no registrations (409 otherwise), audited
  as `events.deleted`.
- New columns (migration `d98159a95dc5`): `slug` (unique,
  backfilled from existing titles), `end_time`,
  `description_bn`. The seed event's slug is
  `mock-sample-orientation-event`.

## Event registration & attendance (Phase 13 Step 2)

- `POST /events/{id}/register` — member self-service: the
  caller's own linked student record (404 when unlinked, 401
  when unauthenticated). `DELETE /events/{id}/register` —
  cancel your own registration (frees the seat); a cancelled
  registration can be re-registered (the same row flips back
  to `registered`).
- `POST /events/{id}/registrations` (`events.edit`) —
  admin/organiser registers any active student.
- **409 guards:** event must be `published`/`ongoing`
  (draft/cancelled/completed rejected), `registration_open`
  must be true, the event must not have ended, the student
  must be active, the seat count (`registered` + `attended`
  only) must stay within `max_participants`, and a student
  cannot register twice.
- `GET /events/{id}/registrations` (`events.view`) — the
  participant list (status filter, privacy-shaped like the
  student list). `PATCH
  /events/{id}/registrations/{reg_id}` (`events.edit`) —
  mark `attended` (only from `registered`, 409 otherwise).
  `GET /events/{id}/registrations/export` (`events.view`) —
  CSV download, privileged columns for executive roles,
  basic columns otherwise.
- Every registration change is audited
  (`event_registrations.registered/cancelled/attended`).

## Event RBAC, public sync & audit (Phase 13 Step 3)

- The public event shape now carries `registrations_count`
  (registered + attended) — a bare number, never any
  participant's personal information. Draft and cancelled
  events stay hidden from `/public/events` and the homepage;
  published / ongoing / completed are visible.
- RBAC matrix verified over all write endpoints (create,
  edit, delete, admin registration, attendance): only
  Super Admin, President, General Secretary, Website
  Operations Coordinator and Event Manager may write;
  Member and Technical Team get 403, unauthenticated 401.

## Notice & News API (Phase 14 Step 1)

- `POST /notices` / `POST /news` (`notices.create` /
  `news.create`) — create as `draft`. News `slug` is
  auto-generated from the title (unique, 409 on a clash) or
  supplied explicitly; a title change never renames it.
- `GET /notices` / `GET /news` (`notices.view` /
  `news.view`) — list (status, category, name search;
  pinned notices first) and detail (news by id or slug).
- `PATCH` (`notices.edit` / `news.edit`) — partial update
  with field-level audit. Status follows `draft -> published
  -> archived` (draft may archive directly; `archived` is
  terminal — 409 otherwise). `published_at` is set on the
  first publish.
- `DELETE` — only draft or archived items (published -> 409,
  archive first), audited.
- `POST /notices/{id}/attachment` — PDF upload (max 10 MB,
  PDF only, 400/413 otherwise); the file is served publicly
  at `/api/v1/public/files/notices/{id}/{filename}`.
- New columns (migration `52dde9692b08`): `status`
  (draft/published/archived, backfilled from the old
  `is_published`), `is_pinned` + `category` on notices,
  `slug` (unique, backfilled from titles) on news; the old
  `is_published` columns are dropped. The public API now
  filters on `status == published`.

## Gallery API (Phase 14 Step 2)

- `POST /gallery/albums` / `GET /gallery/albums` /
  `GET /gallery/albums/{id}` / `PATCH` / `DELETE`
  (`gallery.manage` for writes, `gallery.view` for reads).
  Albums are `draft` or `published` (either direction).
  Delete is allowed for a draft album (with its media and
  files) or an empty published album; a published album
  with media is 409 (move it to draft first).
- `POST /gallery/albums/{id}/media` — one photo
  (JPG/PNG/WebP, max 5 MB) or video (MP4, max 50 MB) per
  call, validated by the shared helper in
  `app/core/uploads.py` (400 for other formats, 413 when
  oversize). Bilingual captions (`caption_en` /
  `caption_bn`), `sort_order` (defaults to the next free
  slot), and `is_cover` (at most one cover per album —
  setting a new cover clears the old one).
- `PATCH /gallery/albums/{id}/media/{media_id}` and
  `DELETE .../media/{media_id}` — caption/order/cover
  edits (field-level audit) and removal (file deleted too).
- `POST /news/{id}/cover` — news cover photo through the
  same image helper (photo only, max 5 MB).
- Files live under `uploads/<kind>/<owner-hex>/` with uuid
  names and are served publicly at
  `/api/v1/public/files/<kind>/<owner-id>/<filename>`
  (traversal-checked).
- New columns (migration `63a159d09c7e`): `status`
  (draft/published, existing albums backfilled as
  published) on gallery albums, `caption_bn` on media.

## Content RBAC, public sync & audit (Phase 14 Step 3)

- RBAC matrix verified over every write endpoint:
  notices/news (create, edit, delete, PDF attachment,
  cover upload) — Super Admin, President, General
  Secretary, Website Operations Coordinator, Content
  Editor only; gallery (albums + media) — Super Admin,
  Website Operations Coordinator, Content Editor only
  (President and General Secretary get 403 on gallery
  writes). Member gets 403 everywhere, unauthenticated
  401; Technical Team may read notices/news.
- Public sync: `/public/notices`, `/public/news`,
  `/public/gallery/albums` and `/public/home` show
  `published` content only (draft and archived hidden,
  detail 404). Pinned notices sort first on the public
  list and the homepage. The home gallery preview and
  the public album list/detail take media only from
  published albums.
- Audit trail verified: notice/news/gallery creation,
  status changes (draft -> published old -> new), title
  and caption edits, cover flips and media uploads.

## Admin Dashboard (Phase 15 Step 1)

- `GET /api/v1/admin/overview` — aggregate counts for the
  dashboard landing page (active students by current /
  alumni, pending + active memberships, upcoming events,
  published notices / news / albums) and the 10 most
  recent audit rows. Any staff role may read it; a pure
  Member gets 403.
- `users.must_change_password` (migration `60b93d72c6cb`,
  default false — existing accounts unaffected). Accounts
  created with a one-time temporary password at membership
  approval get the flag; `POST /auth/change-password` and
  `POST /auth/reset-password` clear it.
- `GET /auth/me` and the login response now carry the
  user's `roles`, `permissions` and `must_change_password`
  so the frontend can build role-based navigation and
  force a password change.
- Membership approval fix (same change): when approval
  reuses an existing account, its password is now reset to
  the returned one-time password (previously the response
  carried `temporary_password: null` and the member had no
  way in).
- Frontend `/admin` shell: navy sidebar (hamburger drawer
  on mobile), top bar with language switcher + logout,
  menu filtered by the user's permissions
  (`frontend/lib/admin/nav.ts`); `/admin` overview page
  with stat cards + recent activity. A temporary-password
  login redirects to `/account/change-password` from every
  route until the password is changed.

## Admin Dashboard (Phase 15 Step 2)

- `GET /api/v1/members/me/registrations` — the Member's
  own event registrations (event + status), the only
  registration list a Member may read (they hold no
  ``events.*`` permission).
- Frontend `/admin/students`: search + department /
  district / session / status filters, role-shaped table
  (phone/email only for privileged roles), create/edit in
  a modal (department/district picked from the public
  reference endpoints), soft-deactivate, role-shaped CSV
  export. `/admin/students/import`: template download
  (CSV/XLSX), file upload, per-row preview with errors,
  import of the valid rows only.
- Frontend `/admin/memberships`: status filter chips +
  search; detail page with student record, private
  document download (reviewers only), status history
  timeline and review actions — approve (the one-time
  temporary password + Membership ID are shown once, in
  a warning modal with copy buttons), reject / suspend /
  reactivate with a mandatory reason, under-review,
  renew, expire-overdue.
- Member self-service: `/account` (own profile — only
  the five OD-09 fields editable, verified fields
  read-only) and `/my-events` (own registrations with
  cancel), both inside the dashboard shell; a Member now
  gets their own sidebar menu instead of the staff-only
  note. `/account/change-password` also renders inside
  the shell now.
- Frontend build lesson (Next.js 16): `usePathname` in
  the shell layout breaks prerendering of dynamic routes
  — the shell streams behind a `<Suspense>` boundary.

## Admin Dashboard (Phase 15 Step 3)

- No backend change in this step — the Phase 12/13
  committee and event APIs are reused as-is.
- Frontend `/admin/committees`: type / current filters,
  search, create/edit in a modal (term dates, type,
  current flag with the same-type auto-archive warning),
  delete (guarded by the API). Detail page
  `/admin/committees/[id]`: position CRUD (delete
  blocked while members are assigned), member assign
  (student search + position pick), change position,
  remove; the 409 guards are translated into plain
  Bangla/English (term overlap, duplicate member, full
  position, inactive student).
- Frontend `/admin/events`: status filter chips +
  search, create/edit in a modal (bilingual title and
  description, date-times picked in Dhaka time and sent
  with the +06:00 offset, venue, seat limit, registration
  open), lifecycle buttons (draft → published → ongoing
  → completed, cancel anytime), delete for drafts only.
  Detail page `/admin/events/[id]`: event info, lifecycle
  actions, participant list (privacy-shaped, status
  filter), attendance marking, admin registration of a
  student, CSV export.
- Frontend build lesson (dictionary): `eventDate` and
  `cancelled` keys already existed from Step 2 — the new
  form label was renamed `eventDateTime` and the
  duplicate status key removed.

## Admin Dashboard (Phase 15 Step 4)

- New model `ContactMessage` (name, email, subject,
  message, status unread/read/resolved) + migration
  `06e24a745f59`; the database now has 24 tables and
  `test_all_24_tables_are_defined` covers the set.
- New admin endpoints (all permission-gated, field-level
  audit where they change data): `GET /admin/users`
  (search + role filter) and `PATCH /admin/users/{id}/roles`
  (replaces the role set; a Super Admin cannot remove
  their own Super Admin role — 400), `GET /admin/audit-logs`
  (action / resource type / user / date filters),
  `GET /admin/contact-messages` + `PATCH .../{id}`
  (mark read / resolved). New public endpoint
  `POST /public/contact` (5/hour/IP) stores messages —
  no email is sent in the MVP.
- Frontend `/admin/notices` (bilingual form, pin,
  category, lifecycle draft -> published -> archived,
  10 MB PDF upload), `/admin/news` (bilingual form,
  slug shown, lifecycle, cover upload), `/admin/gallery`
  (album list + publish toggle) + `/admin/gallery/[id]`
  (photo/video upload from phone or PC, bilingual
  captions, single cover, sort order), `/admin/users`
  (search + role filter, role checkboxes, own Super
  Admin role locked), `/admin/audit-logs` (filters +
  old -> new values), `/admin/messages` (inbox, mark
  read / resolved). All six nav items are enabled.
- Departments are reference data in `scripts/seed.py` — adding a
  department later needs no code change, only a seed entry.

## Public engagement (Phase 16 Step 1)

- Public `GET /api/v1/memberships/status?application_id=...`
  (no login, 10/hour/IP): returns status, application and
  membership numbers, dates and rejection reason only —
  no student details. The apply endpoint now also takes
  the OD-08 consent fields (`public_directory_consent`,
  `profile_photo_consent`) and stores them on the student
  record (a returning applicant restates them on re-apply).
- Frontend `/contact` (bilingual validation, success
  confirmation), 5-step `/membership/apply` (personal,
  academic, address, two mandatory documents <=5 MB,
  OD-08 consents + review, application number shown on
  success) and `/membership/status` (lookup by
  application number, status labels in Bangla/English).
- Frontend build lesson: a `const` used only in a type
  position still counts as unused — delete it, don't
  leave dead declarations.

## Public pages & member event registration (Phase 16 Step 2)

- `/events/[id]` now has a self-service Register / Cancel
  card for logged-in members (POST/DELETE
  `/events/{id}/register`, state from
  GET `/members/me/registrations`): seats shown as
  registered / total, seats-full / closed / ended /
  not-linked cases get friendly Bangla/English messages,
  logged-out visitors get a login link.
- `/my-events` page (the Member menu already linked to
  it, but the file was missing — 404) now lists the
  member's own registrations with cancel.
- The last four Phase 5 placeholders are real pages:
  `/about` (identity + live stats from /public/home),
  `/membership` (SRS eligibility, process, 1-year term,
  links to Apply/Status); `/vision-mission` and
  `/history` honestly say the final text is being
  prepared (OD-10 open) instead of inventing prose.
  Stale "coming soon" descriptions of already-real
  pages were fixed in the dictionary.
- Backend error envelope: errors arrive as
  ``{"error": {"code", "message"}}`` — the frontend
  maps ``ApiError.message`` (the backend detail string)
  to dictionary keys for friendly messages.
- Live-check lesson: role names in the DB are slugs
  (``member``, not ``Member``), and UUID PKs have no
  server default — hand-written test inserts must pass
  ``gen_random_uuid()`` for ``id`` on users/user_roles.

## End-to-end & security verification (Phase 16 Step 3)

- Verified live on the local DB (script kept at
  ``~/workspace/sda-e2e/e2e-phase16.py``): (1) contact
  POST -> inbox -> read -> resolved, with 2 audit rows;
  (2) apply -> status lookup (no student data) -> admin
  document review (401 unauthenticated, 200 admin) ->
  approve (one-time temp password) -> first login
  (``must_change_password=true``) -> password change ->
  login with the new password, ``/account`` +
  ``/my-events`` 200; (3) member register (201) ->
  admin marks attended, member sees attended.
- Security spot-checks: every admin route returns 401
  unauthenticated and 403 for a Member
  (``/admin/overview``, ``/admin/users``,
  ``/admin/audit-logs``, student write routes, admin
  membership detail); the public directory never
  returns phone/email and hides non-consenting
  students; public event detail shows only a
  registration count.
- Cleanup order matters (FKs): delete registrations,
  membership documents/history, memberships, messages,
  users, then the student; public applies leave
  user-less audit rows — remove only the orphaned ones.

## Hosted database (Neon, Phase 7 Step 3)

Production database: Neon PostgreSQL (Free Tier, OD-03). The
connection string lives only in `backend/.env` as `NEON_DATABASE_URL`
and is never committed. Use it through an env override so the local
`DATABASE_URL` keeps working:

```bash
DATABASE_URL="$NEON_DATABASE_URL" .venv/bin/alembic upgrade head
DATABASE_URL="$NEON_DATABASE_URL" .venv/bin/python -m scripts.seed
```

Cloud Workspace networking notes (verified 2026-11-29):
- Direct TCP to port 5432 is intercepted by the egress proxy, so
  connect through a local `socat` CONNECT tunnel:

```bash
socat TCP-LISTEN:15433,fork,reuseaddr \
  PROXY:hatch-egress-proxy:<neon-host>:5432,proxyport=3128
```

  then use the same connection string with the host replaced by
  `localhost:15433`.
- The pooler (PgBouncer) does not support `channel_binding=require`;
  use `channel_binding=prefer`.
- Without SNI (connecting via localhost) Neon cannot route the
  connection — append `&options=endpoint%3D<endpoint-id>` (the first
  part of the Neon hostname).
- `alembic/env.py` escapes `%` as `%%` when setting
  `sqlalchemy.url`, because alembic.ini is read with configparser
  interpolation.

## Seed data (Phase 7 Step 2)

```bash
.venv/bin/alembic upgrade head
.venv/bin/python -m scripts.seed    # idempotent — safe to run twice
```

Seeds 4 districts, 4 starter departments, 9 roles + 22 permissions
(90 role-permission assignments), and `[MOCK]`-marked sample
students, memberships, committee, notice, news, event and gallery
rows. No users are seeded — admin accounts arrive in Phase 8.
Tests use a throwaway `sda_test` database (the dev DB user needs
CREATEDB for that, local dev only).

## Project layout

```text
backend/
├── app/
│   ├── main.py          # FastAPI app entry point
│   ├── core/
│   │   └── config.py    # Settings from environment variables
│   ├── api/             # API routers, versioned under /api/v1
│   │   └── v1/           # v1 routers (health — D4; more in later phases)
│   └── db/              # Database session/engine (session.py — D3)
├── requirements.txt
└── README.md
```

## Notes

- No real secrets, passwords or API keys are stored in this repository.
  Copy `.env.example` to `.env` and keep `.env` out of GitHub (see `.gitignore`).
- Database tables/migrations arrive in Phase 7; authentication/RBAC in Phase 8.
