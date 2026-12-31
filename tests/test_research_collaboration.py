import unittest

from modules.research_collaboration import (
    CollaborationRequest,
    ResearchProject,
    discoverable_projects,
    search_projects,
    validate_collaboration_request,
    validate_project,
)


def project(**overrides):
    values = dict(
        project_id="R-01",
        title="Cognition project",
        research_domain="Cognitive neuroscience",
        summary="Literature-led research",
        methods=("Literature review", "Statistical analysis"),
        countries=("PK", "GB"),
        roles_needed=("Data analyst", "Literature reviewer"),
        status="open",
        uses_human_participant_data=False,
        ethics_status="not_started",
        owner_consent=True,
        demo_record=False,
    )
    values.update(overrides)
    return ResearchProject(**values)


class ResearchCollaborationTests(unittest.TestCase):
    def test_valid_project(self):
        self.assertEqual(validate_project(project()), [])

    def test_open_human_data_project_requires_ethics_approval(self):
        item = project(uses_human_participant_data=True, ethics_status="pending")
        self.assertIn(
            "human-participant project cannot open before ethics approval",
            validate_project(item),
        )

    def test_discovery_requires_open_consent_and_non_demo(self):
        items = [
            project(),
            project(project_id="R-02", owner_consent=False),
            project(project_id="R-03", status="draft"),
            project(project_id="R-04", demo_record=True),
        ]
        self.assertEqual([p.project_id for p in discoverable_projects(items)], ["R-01"])

    def test_search_filters_domain_country_role_method(self):
        result = search_projects(
            [project()], domain="NEURO", country="pk",
            role="analyst", method="literature"
        )
        self.assertEqual(len(result), 1)

    def test_collaboration_request_requires_consent_and_listed_role(self):
        item = project()
        request = CollaborationRequest(
            "Q-01", "R-01", "Researcher", "Data analyst",
            "I can contribute to analysis.", True
        )
        self.assertEqual(validate_collaboration_request(request, item), [])
        invalid = CollaborationRequest(
            "Q-02", "R-01", "Researcher", "Principal investigator",
            "", False
        )
        errors = validate_collaboration_request(invalid, item)
        self.assertIn("requested role is not listed for this project", errors)
        self.assertIn("applicant consent is required", errors)


if __name__ == "__main__":
    unittest.main()
