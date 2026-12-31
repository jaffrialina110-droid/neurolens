import unittest
from datetime import datetime, timedelta, timezone

from modules.researcher_roles_permissions import (
    ResearcherProfile, approve_role_assignment, assignment_is_current,
    has_project_permission, public_researcher_profiles,
    validate_researcher_profile,
)


class ResearcherRolePermissionTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc)
        self.profile = ResearcherProfile(
            "r-1", "Researcher One", "PK", "Example University",
            account_status="active", identity_verified=True,
            affiliation_verified=True, listing_consent=True,
        )

    def grant(self, **changes):
        values = dict(
            assignment_id="a-1", project_id="p-1",
            role="analyst", scopes=("project_read", "analysis_run"),
            approved_by="reviewer-1", now=self.now,
            expires_at=self.now + timedelta(days=30),
            project_approved=True, ethics_approved=True,
            data_management_plan=True,
        )
        values.update(changes)
        return approve_role_assignment(self.profile, **values)

    def test_valid_profile(self):
        self.assertEqual(validate_researcher_profile(self.profile), [])

    def test_public_listing_requires_all_gates(self):
        self.assertEqual(public_researcher_profiles([self.profile]), [self.profile])
        hidden = ResearcherProfile(
            "r-2", "Pending", "PK", "University", account_status="active",
            identity_verified=True, affiliation_verified=False,
            listing_consent=True,
        )
        self.assertEqual(public_researcher_profiles([hidden]), [])

    def test_unverified_identity_cannot_receive_role(self):
        profile = ResearcherProfile(
            "r-3", "Unverified", "PK", "University", account_status="active"
        )
        with self.assertRaisesRegex(ValueError, "identity"):
            approve_role_assignment(
                profile, assignment_id="a", project_id="p", role="analyst",
                scopes=("project_read",), approved_by="reviewer",
                now=self.now, expires_at=self.now + timedelta(days=2),
                project_approved=True, ethics_approved=True,
                data_management_plan=True,
            )

    def test_demo_profile_blocked(self):
        demo = ResearcherProfile(
            "demo", "Demo", "PK", "Example", account_status="active",
            identity_verified=True, demo_record=True,
        )
        with self.assertRaisesRegex(ValueError, "demo"):
            approve_role_assignment(
                demo, assignment_id="a", project_id="p", role="analyst",
                scopes=("project_read",), approved_by="reviewer",
                now=self.now, expires_at=self.now + timedelta(days=2),
                project_approved=True, ethics_approved=True,
                data_management_plan=True,
            )

    def test_governance_approvals_required(self):
        with self.assertRaisesRegex(ValueError, "approvals"):
            self.grant(ethics_approved=False)

    def test_role_scope_escalation_blocked(self):
        with self.assertRaisesRegex(ValueError, "exceed"):
            self.grant(scopes=("project_read", "project_member_manage"))

    def test_duplicate_scope_rejected(self):
        with self.assertRaisesRegex(ValueError, "unique"):
            self.grant(scopes=("project_read", "project_read"))

    def test_expiry_must_follow_approval(self):
        with self.assertRaisesRegex(ValueError, "after"):
            self.grant(expires_at=self.now)

    def test_expired_assignment_is_not_current(self):
        assignment = self.grant(expires_at=self.now + timedelta(days=1))
        self.assertFalse(assignment_is_current(
            assignment, self.now + timedelta(days=2)
        ))

    def test_permission_is_project_and_researcher_scoped(self):
        assignment = self.grant()
        self.assertTrue(has_project_permission(
            assignment, researcher_id="r-1", project_id="p-1",
            scope="analysis_run", now=self.now,
        ))
        self.assertFalse(has_project_permission(
            assignment, researcher_id="r-2", project_id="p-1",
            scope="analysis_run", now=self.now,
        ))
        self.assertFalse(has_project_permission(
            assignment, researcher_id="r-1", project_id="p-2",
            scope="analysis_run", now=self.now,
        ))

    def test_revoked_assignment_denied(self):
        assignment = self.grant()
        from dataclasses import replace
        revoked = replace(assignment, status="revoked")
        self.assertFalse(has_project_permission(
            revoked, researcher_id="r-1", project_id="p-1",
            scope="analysis_run", now=self.now,
        ))


if __name__ == "__main__":
    unittest.main()
