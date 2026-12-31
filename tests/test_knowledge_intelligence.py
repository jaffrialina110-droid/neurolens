import unittest

from modules.knowledge_intelligence import (
    EvidenceLink,
    LiteratureRecord,
    build_evidence_map,
    draft_research_gap_questions,
    filter_literature,
    publication_trend_counts,
    validate_literature_record,
)


def record(record_id="L1", year=2024, **kwargs):
    values = dict(
        record_id=record_id, title="Attention and decision making",
        year=year, source_type="journal_article",
        doi="10.1234/example.1",
        topics=("attention", "decision-making"),
        methods=("experimental study",), population="Adults",
    )
    values.update(kwargs)
    return LiteratureRecord(**values)


class KnowledgeIntelligenceTests(unittest.TestCase):
    def test_valid_record(self):
        self.assertEqual(validate_literature_record(record()), [])

    def test_rejects_invalid_doi_and_non_https_url(self):
        errors = validate_literature_record(record(doi="bad-doi", url="http://example.org"))
        self.assertIn("DOI format is invalid", errors)
        self.assertIn("source URL must be an absolute HTTPS URL", errors)

    def test_filters_topic_method_and_year(self):
        items = [record("L1", 2020), record("L2", 2024, topics=("memory",))]
        result = filter_literature(items, topic="ATTEN", method="experimental", year_from=2022)
        self.assertEqual([item.record_id for item in result], [])

    def test_evidence_map_excludes_unknown_source(self):
        links = [
            EvidenceLink("C1", "L1", "supports"),
            EvidenceLink("C1", "missing", "supports"),
            EvidenceLink("C2", "L1", "not-a-valid-relationship"),
        ]
        grouped = build_evidence_map([record()], links)
        self.assertEqual(len(grouped["C1"]), 1)
        self.assertNotIn("C2", grouped)

    def test_trend_counts_are_counts_not_field_claims(self):
        counts = publication_trend_counts([record("L1", 2022), record("L2", 2022), record("L3", 2024)])
        self.assertEqual(counts, {2022: 2, 2024: 1})

    def test_gap_questions_are_prompts(self):
        questions = draft_research_gap_questions([record()])
        self.assertTrue(any("underrepresented" in item for item in questions))
        self.assertTrue(any("replicated" in item for item in questions))


if __name__ == "__main__":
    unittest.main()
