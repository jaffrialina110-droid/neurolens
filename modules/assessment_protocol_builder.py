"""Cognitive assessment and research protocol builder.
Protocol specifications only; no test administration, participant data or diagnosis.
"""
from dataclasses import dataclass, field
from typing import Optional

DOMAINS={"attention","memory","executive_function","learning","decision_making"}
METHODS={"reaction_time_task","accuracy_task","questionnaire","interview","physiological_measure","neuroimaging"}
SCORING_TYPES={"accuracy","median_reaction_time","error_count","self_report_scale","descriptive"}
PROTOCOL_STATUSES={"draft","review_required","approved_for_research","retired"}

@dataclass(frozen=True)
class MeasureSpec:
    measure_id:str
    name:str
    domain:str
    method:str
    scoring_type:str
    unit:str
    task_version:str
    instructions:str
    min_value:Optional[float]=None
    max_value:Optional[float]=None
    notes:str=""

@dataclass(frozen=True)
class ResearchProtocol:
    protocol_id:str
    title:str
    version:str
    research_question:str
    target_population:str
    measures:tuple[MeasureSpec,...]=field(default_factory=tuple)
    consent_required:bool=True
    ethics_status:str="not_submitted"
    data_management_plan:bool=False
    status:str="draft"

def validate_measure(m):
    errors=[]
    if not m.measure_id.strip() or not m.name.strip(): errors.append("Measure ID and name are required.")
    if m.domain not in DOMAINS: errors.append("Unsupported cognitive domain.")
    if m.method not in METHODS: errors.append("Unsupported method.")
    if m.scoring_type not in SCORING_TYPES: errors.append("Unsupported scoring type.")
    if not m.unit.strip(): errors.append("A unit or explicit descriptive label is required.")
    if not m.task_version.strip(): errors.append("Task or instrument version is required.")
    if not m.instructions.strip(): errors.append("Standardized instructions are required.")
    if m.min_value is not None and m.max_value is not None and m.min_value>m.max_value: errors.append("Minimum value cannot exceed maximum value.")
    return errors

def validate_protocol(p):
    errors=[]
    for key in ("protocol_id","title","version","research_question","target_population"):
        if not getattr(p,key).strip(): errors.append(key.replace("_"," ").title()+" is required.")
    if p.status not in PROTOCOL_STATUSES: errors.append("Invalid protocol status.")
    if not p.consent_required: errors.append("Participant-facing research protocols must require informed consent.")
    if p.status=="approved_for_research":
        if p.ethics_status!="approved": errors.append("Research approval requires documented ethics approval.")
        if not p.data_management_plan: errors.append("Research approval requires a data management plan.")
        if not p.measures: errors.append("Research approval requires at least one defined measure.")
    seen=set()
    for m in p.measures:
        errors.extend(validate_measure(m))
        if m.measure_id in seen: errors.append("Measure IDs must be unique within a protocol.")
        seen.add(m.measure_id)
    return errors

def protocol_readiness(p):
    checks={"question_defined":bool(p.research_question.strip()),"population_defined":bool(p.target_population.strip()),"informed_consent_required":p.consent_required,"ethics_approval_recorded":p.ethics_status=="approved","data_management_plan":p.data_management_plan,"measures_defined":bool(p.measures) and all(not validate_measure(m) for m in p.measures)}
    return {"checks":checks,"ready_for_review":all(checks.values()),"status":p.status}

def score_observation(m,value):
    errors=validate_measure(m)
    if errors: return {"valid":False,"errors":errors}
    if not isinstance(value,(int,float)) or isinstance(value,bool): return {"valid":False,"errors":["Raw value must be numeric."]}
    if m.min_value is not None and value<m.min_value: return {"valid":False,"errors":["Value is below the configured range."]}
    if m.max_value is not None and value>m.max_value: return {"valid":False,"errors":["Value is above the configured range."]}
    return {"valid":True,"measure_id":m.measure_id,"value":value,"unit":m.unit,"interpretation":"Descriptive value only; no clinical or population norm inferred."}

def data_quality_flags(record):
    flags=[]
    for key in ("participant_code","measure_id","task_version","recorded_at","device_context"):
        if not str(record.get(key,"")).strip(): flags.append("Missing "+key.replace("_"," ")+".")
    if record.get("consent_confirmed") is not True: flags.append("Consent not confirmed; exclude from research use.")
    if record.get("protocol_deviation"): flags.append("Protocol deviation requires review.")
    if record.get("missing_data"): flags.append("Missing data requires documentation.")
    return flags

def render_assessment_protocol_builder(st):
    st.title("Cognitive Assessment & Research Protocol Builder")
    st.caption("Protocol design workspace • Owner preview")
    st.warning("This tool defines research protocols only. It does not administer standardized assessments, store participant responses, diagnose, or provide clinical cut-offs.")
    st.subheader("Protocol checklist")
    for item in ("Research question and target population defined","Measure name, version, method and scoring unit specified","Standardized participant instructions documented","Informed consent and ethics review addressed","Data management, access and retention plan documented","Device, language, timing and protocol deviations recorded"):
        st.markdown("- "+item)
    st.subheader("Measurement design")
    st.write("Accuracy, reaction time, error counts and self-report scales are different evidence types and should not be collapsed into one score.")
    st.subheader("Data quality review")
    st.write("Check missing fields, consent, task version, device context, protocol deviations and missing data before analysis.")
    st.info("Ready for review is not ethics-approved. Only an authorized ethics body can grant approval.")
