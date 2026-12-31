"""Scientific knowledge intelligence preview for NeuroLens.

This module organizes researcher-supplied metadata. It does not fetch papers,
verify citations, judge evidence quality, or generate validated scientific claims.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple
from urllib.parse import urlparse
import re


@dataclass(frozen=True)
class LiteratureRecord:
    record_id: str
    title: str
    year: int
    source_type: str
    doi: str = ""
    url: str = ""
    topics: Tuple[str, ...] = ()
    methods: Tuple[str, ...] = ()
    population: str = ""
    key_finding: str = ""
    limitations: str = ""
    demo_record: bool = False


@dataclass(frozen=True)
class EvidenceLink:
    claim_id: str
    literature_record_id: str
    relationship: str
    reviewer_status: str = "unreviewed"


def validate_literature_record(record: LiteratureRecord) -> list[str]:
    if not isinstance(record, LiteratureRecord):
        raise TypeError("record must be a LiteratureRecord")
    errors = []
    if not record.record_id.strip():
        errors.append("record_id is required")
    if not record.title.strip():
        errors.append("title is required")
    if type(record.year) is not int or not 1800 <= record.year <= 2200:
        errors.append("year must be a valid four-digit publication year")
    if record.source_type not in {"journal_article", "preprint", "book", "report", "conference"}:
        errors.append("source_type is not recognized")
    if record.doi and not re.fullmatch(r"10\.\d{4,9}/\S+", record.doi.strip(), re.I):
        errors.append("DOI format is invalid")
    if record.url:
        parsed = urlparse(record.url)
        if parsed.scheme != "https" or not parsed.netloc:
            errors.append("source URL must be an absolute HTTPS URL")
    for field in ("topics", "methods"):
        value = getattr(record, field)
        if not isinstance(value, tuple) or any(not isinstance(x, str) or not x.strip() for x in value):
            errors.append(f"{field} must be a tuple of non-empty strings")
    return errors


def filter_literature(records, *, topic="", method="", year_from=None, year_to=None):
    topic, method = topic.strip().casefold(), method.strip().casefold()
    result = []
    for record in records:
        if validate_literature_record(record):
            continue
        if topic and not any(topic in item.casefold() for item in record.topics):
            continue
        if method and not any(method in item.casefold() for item in record.methods):
            continue
        if year_from is not None and record.year < year_from:
            continue
        if year_to is not None and record.year > year_to:
            continue
        result.append(record)
    return sorted(result, key=lambda item: (item.year, item.title.casefold()), reverse=True)


def build_evidence_map(records, links):
    valid_ids = {record.record_id for record in records if not validate_literature_record(record)}
    grouped = {}
    for link in links:
        if link.literature_record_id not in valid_ids:
            continue
        if link.relationship not in {"supports", "contradicts", "contextualizes", "unclear"}:
            continue
        grouped.setdefault(link.claim_id, []).append(link)
    return grouped


def publication_trend_counts(records):
    counts = {}
    for record in records:
        if not validate_literature_record(record):
            counts[record.year] = counts.get(record.year, 0) + 1
    return dict(sorted(counts.items()))


def draft_research_gap_questions(records):
    """Return prompts for human review, never a claim that a gap exists."""
    topics = sorted({topic for record in records for topic in record.topics})
    methods = sorted({method for record in records for method in record.methods})
    populations = sorted({record.population for record in records if record.population})
    return [
        f"Which populations are underrepresented across the supplied sources? ({', '.join(populations) or 'not specified'})",
        f"Which methods or designs are missing or rarely used? ({', '.join(methods) or 'not specified'})",
        f"Do findings differ across these topic areas, and what explains the differences? ({', '.join(topics) or 'not specified'})",
        "Which findings are contradictory, and have they been independently replicated?",
        "What limitations, bias risks and confounders remain unresolved?",
        "Which proposed gap is genuinely novel after a systematic and up-to-date search?",
    ]


def render_knowledge_intelligence(st):
    st.title("🧠 Global Knowledge & Scientific Intelligence")
    st.caption("Research World · literature mapping and evidence organization")
    st.warning(
        "Research preview: enter only public bibliographic metadata. No live scholarly "
        "database is connected. Citations, findings and evidence are not independently verified."
    )
    st.subheader("Literature map · demonstration records")
    records = [
        LiteratureRecord("DEMO-L1", "Cognitive control and decision processes", 2023,
                         "journal_article", doi="10.1234/demo.2023.01",
                         topics=("cognitive control", "decision-making"),
                         methods=("systematic review",), population="Adults",
                         demo_record=True),
        LiteratureRecord("DEMO-L2", "Reward learning across contexts", 2021,
                         "conference", topics=("reward learning", "decision-making"),
                         methods=("computational modelling",), population="Not specified",
                         demo_record=True),
        LiteratureRecord("DEMO-L3", "Attention and adaptive behaviour", 2024,
                         "report", topics=("attention", "cognitive control"),
                         methods=("experimental study",), population="Adults",
                         demo_record=True),
    ]
    topic = st.text_input("Filter by topic", placeholder="e.g. decision-making")
    method = st.text_input("Filter by method", placeholder="e.g. systematic review")
    selected = filter_literature(records, topic=topic, method=method)
    for record in selected:
        st.markdown(f"**{record.title}**")
        st.caption(f"{record.year} · {record.source_type.replace('_', ' ').title()} · Demo record")
        st.write("Topics: " + ", ".join(record.topics))
        st.write("Methods: " + ", ".join(record.methods))
    st.subheader("Evidence mapping")
    st.write("Connect each research claim to sources as supporting, contradicting, contextual or unclear.")
    st.info("Evidence links need human review; source count alone does not establish certainty.")
    st.subheader("Research trend discovery")
    counts = publication_trend_counts(records)
    if counts:
        st.write("Supplied demo record counts by year:")
        st.bar_chart({"Records": counts})
    st.caption("This is a count of sample records, not a field-wide publication trend.")
    st.subheader("AI-assisted research-gap prompts")
    for question in draft_research_gap_questions(records):
        st.write("• " + question)
    st.info(
        "These are prompts for a researcher to investigate, not AI-confirmed gaps. "
        "Novelty requires a current, reproducible search and expert assessment."
    )
    st.subheader("Citation and evidence safeguards")
    st.markdown(
        "- Verify DOI, title, authors, publication status and retraction/correction notices.\n"
        "- Keep preprints distinct from peer-reviewed publications.\n"
        "- Record search date, databases, search strings, inclusion criteria and screening decisions.\n"
        "- Separate source findings from researcher interpretation.\n"
        "- Track contradictory findings, bias, sample limitations and replication status.\n"
        "- Do not fabricate citations or infer causal claims from correlational evidence."
    )
