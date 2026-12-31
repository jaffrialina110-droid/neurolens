import unittest

from modules.research_workspace import (
    ResearchArtefact,
    ResearchGovernance,
    governance_blockers,
    publication_readiness,
    validate_artefact,
)


def artefact(kind, status="approved", **overrides):
    values = dict(
        artefact_id="A-1", project_id="P-1", title="Research item",
        artefact_type=kind, owner_display_name="Researcher",
        status=status, demo_record=False,
    )
    values.update(overrides)
    return ResearchArtefact(**values)


class ResearchWorkspaceTests(unittest.TestCase):
    def test_valid_artefact(self):
        self.assertEqual(validate_artefact(artefact("literature_review")), [])

    def test_external_content_location_rejected_in_preview(self):
        errors = validate_artefact(
            artefact("protocol", content_location="https://example.org/private")
        )
        self.assertIn("external content locations are not accepted in this preview", errors)

    def test_version_must_be_positive_integer(self):
        self.assertIn("version must be a positive integer", validate_artefact(
            artefact("manuscript", version=0)
        ))

    def test_human_research_governance_fails_closed(self):
        blockers = governance_blockers(ResearchGovernance(
            "P-1", True, "pending", False, False, False, ""
        ))
        self.assertEqual(len(blockers), 5)

    def test_non_human_research_still_requires_data_access_approval(self):
        blockers = governance_blockers(ResearchGovernance(
            "P-2", False, "not_required", False, False, False, ""
        ))
        self.assertEqual(blockers, ["separate data-access approval is missing"])

    def test_publication_readiness_is_not_publication(self):
        items = [
            artefact("literature_review"),
            artefact("research_gap"),
            artefact("research_question", status="draft"),
        ]
        result = publication_readiness(
            items, ("literature_review", "research_gap", "research_question")
        )
        self.assertFalse(result["ready_for_internal_review"])
        self.assertEqual(result["missing_approved_artefacts"], ["research_question"])
        self.assertFalse(result["publication_claimed"])


if __name__ == "__main__":
    unittest.main()
