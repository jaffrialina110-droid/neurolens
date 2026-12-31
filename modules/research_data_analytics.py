"""Governed research data validation and descriptive analytics.

This module operates on explicitly supplied, in-memory demo/analysis rows.
It does not store participant data, identify people, infer diagnoses, or run
clinical norming. Research use requires consent and applicable approvals.
"""
from collections import defaultdict
from math import sqrt
from typing import Iterable

ALLOWED_EVIDENCE_TYPES = {"task_observation", "self_report", "research_measure"}
REQUIRED_FIELDS = {"participant_code", "measure_id", "value", "evidence_type", "consent_confirmed"}
SENSITIVE_FIELDS = {"name", "email", "phone", "address", "national_id", "patient_id", "medical_record_number"}

def validate_data_dictionary(dictionary: dict) -> list[str]:
    errors=[]
    for key in ("measure_id","label","domain","unit","evidence_type","version"):
        if not str(dictionary.get(key,"")).strip():
            errors.append("Missing data dictionary field: "+key)
    if dictionary.get("evidence_type") not in ALLOWED_EVIDENCE_TYPES:
        errors.append("Unsupported evidence type.")
    if dictionary.get("minimum") is not None and dictionary.get("maximum") is not None:
        if dictionary["minimum"] > dictionary["maximum"]:
            errors.append("Minimum cannot exceed maximum.")
    return errors

def validate_record(record: dict, dictionary: dict) -> list[str]:
    errors=[]
    missing=[k for k in REQUIRED_FIELDS if k not in record or record[k] in (None,"")]
    if missing: errors.append("Missing required fields: "+", ".join(sorted(missing)))
    if any(k in record and record[k] not in (None,"") for k in SENSITIVE_FIELDS):
        errors.append("Direct identifiers are not accepted; use a governed pseudonymous code.")
    if record.get("consent_confirmed") is not True:
        errors.append("Consent is not confirmed; record is ineligible for research analysis.")
    if record.get("evidence_type") not in ALLOWED_EVIDENCE_TYPES:
        errors.append("Unsupported evidence type.")
    if record.get("evidence_type") != dictionary.get("evidence_type"):
        errors.append("Record evidence type does not match the data dictionary.")
    if record.get("measure_id") != dictionary.get("measure_id"):
        errors.append("Measure ID does not match the data dictionary.")
    value=record.get("value")
    if not isinstance(value,(int,float)) or isinstance(value,bool):
        errors.append("Value must be numeric.")
    else:
        if dictionary.get("minimum") is not None and value<dictionary["minimum"]:
            errors.append("Value is below the configured range.")
        if dictionary.get("maximum") is not None and value>dictionary["maximum"]:
            errors.append("Value is above the configured range.")
    return errors

def clean_records(records: Iterable[dict], dictionary: dict) -> dict:
    dictionary_errors=validate_data_dictionary(dictionary)
    if dictionary_errors:
        return {"valid_records":[],"rejected_records":[{"record":None,"errors":dictionary_errors}]}
    valid,rejected=[],[]
    for index,record in enumerate(records):
        errors=validate_record(record,dictionary)
        if errors: rejected.append({"row":index+1,"errors":errors})
        else: valid.append({k:record[k] for k in ("participant_code","measure_id","value","evidence_type")})
    return {"valid_records":valid,"rejected_records":rejected}

def descriptive_summary(values: Iterable[float]) -> dict:
    vals=sorted(v for v in values if isinstance(v,(int,float)) and not isinstance(v,bool))
    if not vals: return {"n":0,"mean":None,"median":None,"minimum":None,"maximum":None,"sample_sd":None}
    n=len(vals); mean=sum(vals)/n
    if n<2: sd=None
    else: sd=sqrt(sum((x-mean)**2 for x in vals)/(n-1))
    mid=n//2
    median=vals[mid] if n%2 else (vals[mid-1]+vals[mid])/2
    return {"n":n,"mean":mean,"median":median,"minimum":vals[0],"maximum":vals[-1],"sample_sd":sd}

def group_summary(records: Iterable[dict], group_field: str="evidence_type") -> dict:
    groups=defaultdict(list)
    for row in records:
        group=row.get(group_field)
        if group is not None: groups[str(group)].append(row["value"])
    return {key:descriptive_summary(vals) for key,vals in sorted(groups.items())}

def analysis_report(records: Iterable[dict], dictionary: dict) -> dict:
    cleaned=clean_records(records,dictionary)
    rows=cleaned["valid_records"]
    return {
        "measure_id":dictionary.get("measure_id"),
        "unit":dictionary.get("unit"),
        "evidence_type":dictionary.get("evidence_type"),
        "valid_n":len(rows),
        "rejected_n":len(cleaned["rejected_records"]),
        "overall":descriptive_summary(r["value"] for r in rows),
        "by_evidence_type":group_summary(rows,"evidence_type"),
        "limitations":[
            "Descriptive statistics only; no causal or clinical inference.",
            "No population norms, diagnosis, or general intelligence score are produced.",
            "Interpret results in light of sampling, language, education, device, practice and protocol context.",
            "Research use requires appropriate consent, ethics approval and governed data access.",
        ],
        "rejected_records":cleaned["rejected_records"],
    }

def render_research_data_analytics(st):
    st.title("Research Data & Analytics Engine")
    st.caption("Governed data-quality and descriptive-analysis workspace • Owner preview")
    st.warning("Preview uses illustrative data only. Do not enter identifiable, patient, or confidential participant information.")
    st.subheader("Analysis workflow")
    for item in ("Define a versioned data dictionary and evidence type","Check consent and remove direct identifiers","Validate measure IDs, numeric ranges and missing fields","Review rejected rows before analysis","Generate descriptive summaries with limitations","Document sampling, language, education, device and protocol context"):
        st.markdown("- "+item)
    st.subheader("Evidence separation")
    st.write("Task observations, self-reports and research measures remain distinct. This engine does not merge them into a composite cognition score.")
    st.subheader("Analytics scope")
    st.write("Current scope: data validation, row-level quality flags, sample size, mean, median, range and sample standard deviation. Inferential statistics and clinical interpretation are intentionally excluded.")
