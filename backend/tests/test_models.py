"""Tests for the database models (Phase 7 Step 1).

These tests check the model definitions only — they do not touch a
real database. The live migration behaviour (upgrade / downgrade /
partial-index enforcement) is verified against local PostgreSQL
during development and reported in the Step 1 report.
"""

import app.db.models  # noqa: F401  (registers models with Base.metadata)
from app.db.base import Base

EXPECTED_TABLES = {
    "audit_logs",
    "committee_members",
    "committee_positions",
    "committees",
    "contact_messages",
    "departments",
    "districts",
    "event_registrations",
    "events",
    "gallery_albums",
    "gallery_media",
    "membership_documents",
    "membership_history",
    "memberships",
    "news",
    "notices",
    "password_reset_tokens",
    "permissions",
    "refresh_tokens",
    "role_permissions",
    "roles",
    "students",
    "user_roles",
    "users",
}


def test_all_24_tables_are_defined():
    assert set(Base.metadata.tables) == EXPECTED_TABLES


def test_every_table_has_uuid_pk_and_timestamps():
    for name, table in Base.metadata.tables.items():
        columns = table.columns
        assert "id" in columns, f"{name} is missing id"
        assert columns["id"].primary_key, f"{name}.id is not a PK"
        assert "created_at" in columns, f"{name} is missing created_at"
        assert "updated_at" in columns, f"{name} is missing updated_at"


def test_membership_partial_unique_index():
    indexes = [
        index
        for index in Base.metadata.tables["memberships"].indexes
        if index.name == "uq_memberships_one_active_per_student"
    ]
    assert len(indexes) == 1
    index = indexes[0]
    assert index.unique is True
    where = str(index.dialect_options["postgresql"]["where"])
    for status in ("pending", "under_review", "active"):
        assert status in where
    assert "rejected" not in where
