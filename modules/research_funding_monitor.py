"""Global research funding and project performance monitoring preview."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date

MILESTONE_STATES={"not_started","in_progress","completed","delayed","blocked","cancelled"}
RISK_LEVELS={"low","medium","high","critical"}
EVIDENCE_STATES={"self_reported","documented","independently_verified"}

@dataclass(frozen=True)
class ProjectMilestone:
    milestone_id:str
    project_id:str
    title:str
    owner_role:str
    due_date:str
    status:str="not_started"
    completion_percent:int=0
    evidence_reference:str=""
    demo_record:bool=False

@dataclass(frozen=True)
class ProjectRisk:
    risk_id:str
    project_id:str
    category:str
    description:str
    likelihood:int
    impact:int
    mitigation:str
    owner_role:str
    status:str="open"
    demo_record:bool=False

@dataclass(frozen=True)
class FundingSnapshot:
    grant_id:str
    project_id:str
    currency:str
    awarded_minor_units:int
    committed_minor_units:int
    spent_minor_units:int
    reporting_deadline:str
    evidence_state:str="self_reported"
    demo_record:bool=False

@dataclass(frozen=True)
class PerformanceEvidence:
    evidence_id:str
    project_id:str
    metric_name:str
    value:int
    period_start:str
    period_end:str
    source_reference:str
    evidence_state:str
    demo_record:bool=False

def _date(value):
    try: date.fromisoformat(value); return True
    except (TypeError,ValueError): return False

def validate_milestone(item):
    if not isinstance(item,ProjectMilestone): return ["milestone is invalid"]
    errors=[]
    for f in ("milestone_id","project_id","title","owner_role"):
        v=getattr(item,f)
        if not isinstance(v,str) or not v.strip(): errors.append(f+" is required")
    if not _date(item.due_date): errors.append("due date must be ISO format")
    if item.status not in MILESTONE_STATES: errors.append("milestone status is invalid")
    if type(item.completion_percent) is not int or not 0<=item.completion_percent<=100: errors.append("completion must be an integer from 0 to 100")
    if item.status=="completed" and item.completion_percent!=100: errors.append("completed milestone must be 100 percent")
    if item.status=="not_started" and item.completion_percent!=0: errors.append("not-started milestone must be 0 percent")
    if not isinstance(item.evidence_reference,str): errors.append("evidence reference must be text")
    if type(item.demo_record) is not bool: errors.append("demo flag must be boolean")
    return errors

def validate_risk(item):
    if not isinstance(item,ProjectRisk): return ["risk record is invalid"]
    errors=[]
    for f in ("risk_id","project_id","category","description","mitigation","owner_role"):
        v=getattr(item,f)
        if not isinstance(v,str) or not v.strip(): errors.append(f+" is required")
    for f in ("likelihood","impact"):
        v=getattr(item,f)
        if type(v) is not int or not 1<=v<=5: errors.append(f+" must be an integer from 1 to 5")
    if item.status not in {"open","mitigating","accepted","closed"}: errors.append("risk status is invalid")
    if type(item.demo_record) is not bool: errors.append("demo flag must be boolean")
    return errors

def validate_funding_snapshot(item):
    if not isinstance(item,FundingSnapshot): return ["funding snapshot is invalid"]
    errors=[]
    for f in ("grant_id","project_id","currency"):
        v=getattr(item,f)
        if not isinstance(v,str) or not v.strip(): errors.append(f+" is required")
    if len(item.currency)!=3 or not item.currency.isalpha() or item.currency!=item.currency.upper(): errors.append("currency must be a three-letter uppercase code")
    for f in ("awarded_minor_units","committed_minor_units","spent_minor_units"):
        v=getattr(item,f)
        if type(v) is not int or v<0: errors.append(f+" must be non-negative integer minor units")
    if all(type(getattr(item,f)) is int and getattr(item,f)>=0 for f in ("awarded_minor_units","committed_minor_units","spent_minor_units")):
        if item.spent_minor_units>item.committed_minor_units: errors.append("spending cannot exceed committed funds")
        if item.committed_minor_units>item.awarded_minor_units: errors.append("commitments cannot exceed awarded funds")
    if not _date(item.reporting_deadline): errors.append("reporting deadline must be ISO date")
    if item.evidence_state not in EVIDENCE_STATES: errors.append("evidence state is invalid")
    if type(item.demo_record) is not bool: errors.append("demo flag must be boolean")
    return errors

def validate_performance_evidence(item):
    if not isinstance(item,PerformanceEvidence): return ["performance evidence is invalid"]
    errors=[]
    for f in ("evidence_id","project_id","metric_name","source_reference"):
        v=getattr(item,f)
        if not isinstance(v,str) or not v.strip(): errors.append(f+" is required")
    if type(item.value) is not int or item.value<0: errors.append("metric value must be a non-negative integer")
    if not _date(item.period_start) or not _date(item.period_end): errors.append("period dates must be ISO format")
    elif item.period_start>item.period_end: errors.append("period start cannot be after end")
    if item.evidence_state not in EVIDENCE_STATES: errors.append("evidence state is invalid")
    if type(item.demo_record) is not bool: errors.append("demo flag must be boolean")
    return errors

def project_performance_summary(project_id,milestones,risks,funding_snapshots,evidence,today=None):
    if not isinstance(project_id,str) or not project_id.strip(): return {"valid":False,"error":"project ID is required"}
    today=today or date.today()
    ms=[m for m in milestones if isinstance(m,ProjectMilestone) and m.project_id==project_id and not m.demo_record and not validate_milestone(m)]
    rs=[r for r in risks if isinstance(r,ProjectRisk) and r.project_id==project_id and not r.demo_record and not validate_risk(r)]
    fs=[f for f in funding_snapshots if isinstance(f,FundingSnapshot) and f.project_id==project_id and not f.demo_record and not validate_funding_snapshot(f)]
    es=[e for e in evidence if isinstance(e,PerformanceEvidence) and e.project_id==project_id and not e.demo_record and not validate_performance_evidence(e)]
    overdue=[m.milestone_id for m in ms if m.status not in {"completed","cancelled"} and date.fromisoformat(m.due_date)<today]
    open_risks=[r for r in rs if r.status!="closed"]
    funding=[]
    for f in fs:
        remaining=f.awarded_minor_units-f.committed_minor_units
        utilization=round((f.spent_minor_units/f.awarded_minor_units)*100,1) if f.awarded_minor_units else 0.0
        funding.append({"grant_id":f.grant_id,"currency":f.currency,"awarded_minor_units":f.awarded_minor_units,
                        "committed_minor_units":f.committed_minor_units,"spent_minor_units":f.spent_minor_units,
                        "uncommitted_minor_units":remaining,"utilization_percent":utilization,
                        "reporting_overdue":date.fromisoformat(f.reporting_deadline)<today})
    return {"valid":True,"project_id":project_id,"milestone_count":len(ms),
            "completed_milestones":sum(m.status=="completed" for m in ms),
            "overdue_milestone_ids":overdue,"open_risk_count":len(open_risks),
            "high_or_critical_risk_count":sum(r.likelihood*r.impact>=15 for r in open_risks),
            "funding":funding,"evidence_count":len(es),
            "evidence_by_state":{s:sum(e.evidence_state==s for e in es) for s in sorted(EVIDENCE_STATES)},
            "limitations":"Operational monitoring only. Metrics do not establish scientific quality, causal impact, or individual performance."}

def render_research_funding_monitor(st):
    st.title("Global Research Monitoring, Milestones & Project Performance")
    st.caption("Research World · project delivery, grant finance and evidence monitoring")
    st.warning("Preview only. Do not enter participant-level data, bank details, confidential funder documents or identifiable clinical information.")
    st.subheader("Milestone monitoring")
    st.markdown("Track deliverables, accountable roles, due dates, completion status and supporting evidence references.")
    st.subheader("Grant finance monitoring")
    st.markdown("Compare awarded, committed and spent amounts using integer minor units and a single grant currency. Monitor reporting deadlines without initiating payments.")
    st.subheader("Risk register")
    st.markdown("Record schedule, funding, staffing, governance and technical risks with likelihood, impact, mitigation and accountable roles.")
    st.subheader("Evidence-backed project outcomes")
    st.markdown("Separate self-reported, documented and independently verified evidence. Operational progress is not a measure of scientific validity or causal impact.")
    st.metric("Connected grant payment systems",0)
