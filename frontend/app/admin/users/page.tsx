/**Admin users page (Phase 15 Step 4).

Super Admin only: user list with search and role filter,
and role changes (checkboxes for the 9 roles). A Super
Admin cannot remove their own Super Admin role — the
checkbox is disabled on their own row and the backend
rejects it too.
*/

"use client";

import { useMemo, useState } from "react";
import { useAuth } from "@/lib/auth/auth-context";
import { useLanguage } from "@/lib/i18n/language-context";
import { useApi } from "@/lib/api/use-api";
import { ApiError } from "@/lib/api/client";
import {
  listUsers,
  updateUserRoles,
  type AdminUser,
} from "@/lib/api/admin";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { EmptyState, ErrorState, LoadingState } from "@/components/common/states";
import { Modal } from "@/components/admin/Modal";

const PAGE_SIZE = 20;
const ALL_ROLES = [
  "super_admin",
  "president",
  "general_secretary",
  "website_operations_coordinator",
  "student_data_manager",
  "content_editor",
  "event_manager",
  "technical_team",
  "member",
];

export default function AdminUsersPage() {
  const { t } = useLanguage();
  const { user } = useAuth();
  const [q, setQ] = useState("");
  const [role, setRole] = useState("");
  const [page, setPage] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [editingUser, setEditingUser] = useState<AdminUser | null>(null);
  const [selectedRoles, setSelectedRoles] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  const params = useMemo(
    () => ({
      q: q.trim() || undefined,
      role: role || undefined,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
    }),
    [q, role, page],
  );
  const key = useMemo(
    () => JSON.stringify({ ...params, refresh }),
    [params, refresh],
  );
  const { data, failed, retry } = useApi(() => listUsers(params), key);

  const totalPages =
    data === null ? 0 : Math.max(1, Math.ceil(data.total / PAGE_SIZE));

  function toggleRole(name: string) {
    setSelectedRoles((prev) =>
      prev.includes(name)
        ? prev.filter((r) => r !== name)
        : [...prev, name],
    );
  }

  async function handleSaveRoles() {
    if (editingUser === null || selectedRoles.length === 0) return;
    setError("");
    setBusy(true);
    try {
      await updateUserRoles(editingUser.id, selectedRoles);
      setEditingUser(null);
      setNotice(t.admin.rolesSaved);
      setRefresh((n) => n + 1);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : t.common.loadError);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-2xl font-bold">{t.admin.usersTitle}</h2>
      {notice ? (
        <p className="rounded-md bg-green-light px-3 py-2 text-sm font-medium text-green">
          {notice}
        </p>
      ) : null}
      {error ? (
        <p className="rounded-md bg-red-50 px-3 py-2 text-sm font-medium text-error">
          {error}
        </p>
      ) : null}

      <Card>
        <CardContent className="flex flex-col gap-3 px-4 py-4">
          <input
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(0);
            }}
            placeholder={t.admin.searchPlaceholder}
            className="h-11 w-full rounded-md border border-line bg-white px-3 text-base"
          />
          <select
            value={role}
            onChange={(e) => {
              setRole(e.target.value);
              setPage(0);
            }}
            className="h-11 rounded-md border border-line bg-white px-3 text-base"
          >
            <option value="">{t.admin.roles}</option>
            {ALL_ROLES.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </CardContent>
      </Card>

      {failed ? (
        <ErrorState onRetry={retry} />
      ) : data === null ? (
        <LoadingState />
      ) : data.items.length === 0 ? (
        <EmptyState message={t.admin.noUsers} />
      ) : (
        <div className="flex flex-col gap-3">
          {data.items.map((row) => (
            <Card key={row.id}>
              <CardContent className="flex flex-col gap-2 px-4 py-4">
                <p className="font-semibold">{row.full_name}</p>
                <p className="text-sm text-muted">{row.email}</p>
                <p className="text-sm text-muted">
                  {t.admin.roles}: {row.roles.join(", ") || "—"}
                  {row.must_change_password ? " · must_change_password" : ""}
                </p>
                <div>
                  <Button
                    variant="outline"
                    onClick={() => {
                      setEditingUser(row);
                      setSelectedRoles(row.roles);
                      setError("");
                      setNotice("");
                    }}
                  >
                    {t.admin.changeRoles}
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {data !== null && data.total > 0 ? (
        <div className="flex items-center justify-between gap-2 text-sm">
          <span>
            {t.admin.showing} {page * PAGE_SIZE + 1}–
            {Math.min((page + 1) * PAGE_SIZE, data.total)} {t.admin.of}{" "}
            {data.total}
          </span>
          <div className="flex gap-2">
            <Button
              variant="outline"
              disabled={page === 0}
              onClick={() => setPage((p) => Math.max(0, p - 1))}
            >
              {t.admin.previous}
            </Button>
            <Button
              variant="outline"
              disabled={page + 1 >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              {t.admin.next}
            </Button>
          </div>
        </div>
      ) : null}

      {editingUser !== null ? (
        <Modal
          title={t.admin.changeRoles}
          onClose={() => setEditingUser(null)}
        >
          <p className="text-sm font-medium">{editingUser.full_name}</p>
          <p className="text-sm text-muted">{editingUser.email}</p>
          {user?.email === editingUser.email ? (
            <p className="mt-3 rounded-md bg-warning-light px-3 py-2 text-sm font-medium text-warning">
              {t.admin.selfRoleWarning}
            </p>
          ) : null}
          <div className="mt-3 flex flex-col gap-2">
            {ALL_ROLES.map((name) => {
              const isOwnSuperAdmin =
                user?.email === editingUser.email && name === "super_admin";
              return (
                <label key={name} className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={selectedRoles.includes(name)}
                    disabled={isOwnSuperAdmin}
                    onChange={() => toggleRole(name)}
                    className="h-5 w-5"
                  />
                  {name}
                </label>
              );
            })}
          </div>
          {error ? (
            <p className="mt-3 rounded-md bg-red-50 px-3 py-2 text-sm font-medium text-error">
              {error}
            </p>
          ) : null}
          <div className="mt-4 flex gap-2">
            <Button
              disabled={busy || selectedRoles.length === 0}
              onClick={() => void handleSaveRoles()}
            >
              {t.admin.save}
            </Button>
            <Button variant="outline" onClick={() => setEditingUser(null)}>
              {t.admin.cancel}
            </Button>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}
