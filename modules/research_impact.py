"""Research impact and scientific outcomes tracking preview."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlsplit

OUTCOME_TYPES={"publication","dataset","software","protocol","training","policy","community"}
EVIDENCE_STATES={"self_reported","documented","independently_verified"}

@dataclass(frozen=True)
class ResearchOutput:
    output_id:str
    project_id:str
    title:str
    output_type:str
    date_created:str
    public_url:str=""
    doi:str=""
    evidence_state:str="self_reported"

@dataclass(frozen=True)
class ImpactMetric:
    project_id:str
    metric_name:str
    value:int
    period_start:str
    period_end:str
    source_url:str
    evidence_state:str="self_reported"

@dataclass(frozen=True)
class CollaborationOutcome:
    project_id:str
    partner_country:str
    partner_organisation:str
    outcome:str
    date_recorded:str
    consent_to_publish:bool=False

def _valid_date(value):
    try: date.fromisoformat(value); return True
    except (TypeError,ValueError): return False

def validate_output(item):
    errors=[]
    if not isinstance(item,ResearchOutput): return ["output record is invalid"]
    for name in ("output_id","project_id","title"):
        if not isinstance(getattr(item,name),str) or not getattr(item,name).strip(): errors.append(name+" is required")
    if item.output_type not in OUTCOME_TYPES: errors.append("output type is not recognized")
    if not _valid_date(item.date_created): errors.append("date_created must be an ISO date")
    if item.evidence_state not in EVIDENCE_STATES: errors.append("evidence state is not recognized")
    if item.public_url:
        p=urlsplit(item.public_url)
        if p.scheme!="https" or not p.netloc: errors.append("public URL must use HTTPS")
    if item.doi and not (item.doi.startswith("10.") and "/" in item.doi): errors.append("DOI format is not recognized")
    return errors

def validate_metric(item):
    errors=[]
    if not isinstance(item,ImpactMetric): return ["metric record is invalid"]
    if not item.project_id.strip(): errors.append("project_id is required")
    if not item.metric_name.strip(): errors.append("metric name is required")
    if type(item.value) is not int or item.value<0: errors.append("metric value must be a non-negative integer")
    if not _valid_date(item.period_start) or not _valid_date(item.period_end): errors.append("metric dates must be ISO dates")
    elif item.period_start>item.period_end: errors.append("metric period is reversed")
    p=urlsplit(item.source_url)
    if p.scheme!="https" or not p.netloc: errors.append("metric source must be an HTTPS URL")
    if item.evidence_state not in EVIDENCE_STATES: errors.append("evidence state is not recognized")
    return errors

def validate_collaboration(item):
    errors=[]
    if not isinstance(item,CollaborationOutcome): return ["collaboration record is invalid"]
    for name in ("project_id","partner_country","partner_organisation","outcome"):
        if not getattr(item,name).strip(): errors.append(name+" is required")
    if not _valid_date(item.date_recorded): errors.append("date_recorded must be an ISO date")
    if type(item.consent_to_publish) is not bool: errors.append("publication consent must be boolean")
    return errors

def summarize_impact(outputs,metrics,collaborations,project_id):
    selected_outputs=[o for o in outputs if o.project_id==project_id and not validate_output(o)]
    selected_metrics=[m for m in metrics if m.project_id==project_id and not validate_metric(m)]
    selected_partners=[c for c in collaborations if c.project_id==project_id and not validate_collaboration(c)]
    return {
      "outputs_by_type":{kind:sum(o.output_type==kind for o in selected_outputs) for kind in sorted(OUTCOME_TYPES)},
      "metric_count":len(selected_metrics),
      "documented_metric_count":sum(m.evidence_state in {"documented","independently_verified"} for m in selected_metrics),
      "collaboration_count":len(selected_partners),
      "public_collaborations":[c for c in selected_partners if c.consent_to_publish],
      "limitations":["Metrics are descriptive, not causal evidence of impact.",
       "Citation counts and reach depend on source coverage and date.",
       "Self-reported, documented and independently verified evidence must remain distinct.",
       "Do not publish identifiable participant or confidential partner information."]
    }

def render_research_impact(st):
    st.title("Global Research Impact & Scientific Outcomes")
    st.caption("Research World · outputs, reach and collaboration outcomes")
    st.warning("Preview only. No live citation-index, DOI registry, funder or policy-impact integrations are connected.")
    st.subheader("Impact dimensions")
    st.markdown("- Scholarly outputs: publications, datasets, protocols and software.\n- Knowledge exchange: training, workshops and open resources.\n- Translation: policy, practice and community outcomes.\n- Collaboration: cross-country partners and sustained research teams.")
    st.subheader("Evidence quality")
    st.markdown("Label every metric as self-reported, documented or independently verified. Record source, date range and method. Never treat downloads, citations or social reach alone as proof of societal benefit.")
    st.subheader("Research impact safeguards")
    st.markdown("Use consent for public partner stories, aggregate sensitive data, disclose missing coverage and avoid causal claims without an appropriate evaluation design.")
    st.metric("Live external data connections",0)
