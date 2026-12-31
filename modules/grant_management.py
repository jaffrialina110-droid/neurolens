"""Global research funding and grant management preview."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

GRANT_STATES={"draft","internal_review","submitted","under_review","awarded","declined","closed"}
EXPENSE_STATES={"proposed","approved","rejected","paid","reconciled"}

@dataclass(frozen=True)
class GrantApplication:
    grant_id:str
    project_id:str
    funder:str
    title:str
    currency:str
    requested_minor_units:int
    deadline:str
    status:str="draft"

@dataclass(frozen=True)
class BudgetLine:
    grant_id:str
    category:str
    description:str
    amount_minor_units:int
    currency:str
    status:str="proposed"

@dataclass(frozen=True)
class GrantMilestone:
    grant_id:str
    name:str
    due_date:str
    status:str="pending"

@dataclass(frozen=True)
class FunderReport:
    grant_id:str
    reporting_period_start:str
    reporting_period_end:str
    narrative:str
    expenditure_minor_units:int
    currency:str
    submitted:bool=False

def _date(value):
    try: date.fromisoformat(value); return True
    except (TypeError,ValueError): return False

def _money(value):
    return type(value) is int and value>=0

def validate_grant(item):
    if not isinstance(item,GrantApplication): return ["grant record is invalid"]
    errors=[]
    for field in ("grant_id","project_id","funder","title","currency"):
        if not isinstance(getattr(item,field),str) or not getattr(item,field).strip(): errors.append(field+" is required")
    if not _money(item.requested_minor_units): errors.append("requested amount must be non-negative integer minor units")
    if not _date(item.deadline): errors.append("deadline must be an ISO date")
    if item.status not in GRANT_STATES: errors.append("grant status is not recognized")
    return errors

def validate_budget_line(item,grant):
    if not isinstance(item,BudgetLine): return ["budget line is invalid"]
    errors=[]
    if not isinstance(grant,GrantApplication) or validate_grant(grant): return ["valid parent grant is required"]
    if item.grant_id!=grant.grant_id: errors.append("budget line must belong to its grant")
    if not item.category.strip() or not item.description.strip(): errors.append("category and description are required")
    if not _money(item.amount_minor_units): errors.append("amount must be non-negative integer minor units")
    if item.currency!=grant.currency: errors.append("budget currency must match grant currency")
    if item.status not in EXPENSE_STATES: errors.append("budget status is not recognized")
    return errors

def budget_summary(grant,lines):
    if validate_grant(grant): raise ValueError("valid grant required")
    valid=[x for x in lines if not validate_budget_line(x,grant)]
    total=sum(x.amount_minor_units for x in valid if x.status not in {"rejected"})
    approved=sum(x.amount_minor_units for x in valid if x.status in {"approved","paid","reconciled"})
    paid=sum(x.amount_minor_units for x in valid if x.status in {"paid","reconciled"})
    return {"requested_minor_units":grant.requested_minor_units,"planned_minor_units":total,
            "approved_minor_units":approved,"paid_minor_units":paid,
            "remaining_minor_units":grant.requested_minor_units-approved,
            "over_budget":approved>grant.requested_minor_units}

def validate_milestone(item):
    if not isinstance(item,GrantMilestone): return ["milestone is invalid"]
    errors=[]
    if not item.grant_id.strip() or not item.name.strip(): errors.append("grant and milestone name are required")
    if not _date(item.due_date): errors.append("due date must be an ISO date")
    if item.status not in {"pending","in_progress","completed","delayed","cancelled"}: errors.append("milestone status is not recognized")
    return errors

def validate_funder_report(item,grant):
    if not isinstance(item,FunderReport): return ["report is invalid"]
    errors=[]
    if not isinstance(grant,GrantApplication) or validate_grant(grant): return ["valid parent grant required"]
    if item.grant_id!=grant.grant_id: errors.append("report must belong to its grant")
    if not _date(item.reporting_period_start) or not _date(item.reporting_period_end): errors.append("reporting dates must be ISO dates")
    elif item.reporting_period_start>item.reporting_period_end: errors.append("reporting period is reversed")
    if not item.narrative.strip(): errors.append("narrative is required")
    if not _money(item.expenditure_minor_units): errors.append("expenditure must be non-negative integer minor units")
    if item.currency!=grant.currency: errors.append("report currency must match grant currency")
    if type(item.submitted) is not bool: errors.append("submitted must be boolean")
    return errors

def render_grant_management(st):
    st.title("Global Research Funding & Grant Management")
    st.caption("Research World · funding lifecycle, budgets and milestones")
    st.warning("Preview only. No funder portal, bank account, payment, tax filing or grant submission is connected.")
    st.subheader("Grant lifecycle")
    st.markdown("Draft → Internal review → Submitted → Under review → Awarded / Declined → Closed")
    st.subheader("Budget management")
    st.markdown("Plan budgets by category and currency. Record approval, payment and reconciliation separately; store money as integer minor units to avoid floating-point errors.")
    st.subheader("Milestones and reporting")
    st.markdown("Track deliverables, due dates, responsible roles and funder reporting periods. Keep receipts and restricted financial records in approved secure storage.")
    st.subheader("Governance")
    st.markdown("Require authorized approvals, conflict-of-interest declarations, funder eligibility checks and auditable changes. Do not mix grant financial records with identifiable participant or clinical data.")
    st.metric("Live funder and banking integrations",0)
