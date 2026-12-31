import unittest
from datetime import datetime, timezone
from dataclasses import replace

from modules.publication_authorship import (
    Manuscript, AuthorContribution, AuthorshipAgreement, ReviewRecord,
    PublicationRecord, create_manuscript, advance_stage,
    validate_manuscript, validate_author_contribution,
    validate_authorship_agreement, authorship_readiness,
    validate_review, validate_publication,
)


class PublicationAuthorshipTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 31, 12, tzinfo=timezone.utc)
        self.item = Manuscript("m1", "p1", "Cognition and learning", 1, "r1",
                               abstract="Study overview")

    def test_create_requires_aware_timestamp(self):
        created = create_manuscript(self.item, now=self.now)
        self.assertTrue(created.created_at_utc.endswith("+00:00"))
        with self.assertRaises(ValueError):
            create_manuscript(self.item, now=datetime(2026, 12, 31))

    def test_invalid_manuscript_rejected(self):
        self.assertTrue(validate_manuscript(replace(self.item, version=0)))

    def test_stage_transition_is_sequential(self):
        drafting = advance_stage(self.item, next_stage="drafting")
        self.assertEqual(drafting.stage, "drafting")
        with self.assertRaises(ValueError):
            advance_stage(self.item, next_stage="submitted")

    def test_abstract_required_before_submission(self):
        invalid = replace(self.item, abstract="", stage="ready_for_submission")
        self.assertTrue(validate_manuscript(invalid))

    def test_author_contribution_validated(self):
        record = AuthorContribution("m1", "r1", ("conceptualization", "writing_original_draft"),
                                    "author", 1, True)
        self.assertEqual(validate_author_contribution(record), [])

    def test_authorship_readiness_requires_confirmations_and_order(self):
        records = [
            AuthorContribution("m1", "r1", ("conceptualization",), "author", 1, True),
            AuthorContribution("m1", "r2", ("formal_analysis",), "author", 2, True),
        ]
        agreement = AuthorshipAgreement("m1", 1, "Substantive contribution criteria",
                                        True, ("r1", "r2"), self.now.isoformat())
        self.assertTrue(authorship_readiness(records, agreement)["ready"])
        unagreed = replace(agreement, author_order_agreed=False)
        self.assertFalse(authorship_readiness(records, unagreed)["ready"])

    def test_review_decision_requires_completed_state(self):
        record = ReviewRecord("m1", 1, "reviewer-1", "in_progress", "major_revision")
        self.assertTrue(validate_review(record))
        self.assertEqual(validate_review(replace(record, state="completed")), [])

    def test_publication_requires_doi_shape(self):
        record = PublicationRecord("m1", "Title", "Journal", "2026-12-31", "bad-doi", True)
        self.assertTrue(validate_publication(record))
        self.assertEqual(validate_publication(replace(record, doi="10.1234/example")), [])

    def test_unknown_contribution_rejected(self):
        record = AuthorContribution("m1", "r1", ("invented",), "author", 1)
        self.assertTrue(validate_author_contribution(record))

    def test_publication_verified_flag_is_not_inferred(self):
        record = PublicationRecord("m1", "Title", "Journal", "2026-12-31", "10.1234/x", False)
        self.assertEqual(validate_publication(record), [])
        self.assertFalse(record.verified)


if __name__ == "__main__":
    unittest.main()
