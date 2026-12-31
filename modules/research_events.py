"""Global research events and conference directory preview."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone

EVENT_TYPES={"conference","symposium","workshop","webinar","summer_school","seminar","networking"}
EVENT_STATES={"draft","announced","registration_open","registration_closed","completed","cancelled","unverified"}
REGISTRATION_STATES={"interested","registered","waitlisted","attended","cancelled"}
FORMATS={"online","in_person","hybrid"}

@dataclass(frozen=True)
class ResearchEvent:
    event_id:str
    title:str
    organizer:str
    event_type:str
    format:str
    country_code:str
    start_at:str
    end_at:str
    registration_deadline:str
    source_url:str
    research_domains:tuple[str,...]
    status:str="unverified"
    registration_url:str=""
    verified_on:str=""

@dataclass(frozen=True)
class EventRegistration:
    event_id:str
    participant_id:str
    status:str="interested"
    registered_at:str=""
    accessibility_notes:str=""

def _aware_datetime(value):
    try:
        parsed=datetime.fromisoformat(value)
        return parsed if parsed.tzinfo is not None and parsed.utcoffset() is not None else None
    except (TypeError,ValueError):
        return None

def validate_event(item):
    if not isinstance(item,ResearchEvent): return ["event record is invalid"]
    errors=[]
    for field in ("event_id","title","organizer","country_code","source_url"):
        value=getattr(item,field)
        if not isinstance(value,str) or not value.strip(): errors.append(field+" is required")
    if len(item.country_code)!=2 or not item.country_code.isalpha(): errors.append("country code must be two letters")
    if item.event_type not in EVENT_TYPES: errors.append("event type is not supported")
    if item.format not in FORMATS: errors.append("event format is not supported")
    if item.status not in EVENT_STATES: errors.append("event status is not supported")
    start,end,deadline=(_aware_datetime(item.start_at),_aware_datetime(item.end_at),_aware_datetime(item.registration_deadline))
    if start is None: errors.append("start_at must be timezone-aware ISO datetime")
    if end is None: errors.append("end_at must be timezone-aware ISO datetime")
    if deadline is None: errors.append("registration_deadline must be timezone-aware ISO datetime")
    if start and end and end<=start: errors.append("event end must be after start")
    if start and deadline and deadline>start: errors.append("registration deadline cannot be after event start")
    if not item.source_url.startswith("https://"): errors.append("source URL must use HTTPS")
    if item.registration_url and not item.registration_url.startswith("https://"): errors.append("registration URL must use HTTPS")
    if not item.research_domains: errors.append("at least one research domain is required")
    if item.verified_on and _aware_datetime(item.verified_on+"T00:00:00+00:00") is None: errors.append("verified_on must be an ISO date")
    return errors

def public_events(items):
    return tuple(x for x in items if not validate_event(x) and x.status in {"announced","registration_open","registration_closed","completed"} )

def search_events(items,query="",country_code="",event_type="",domain="",event_format="",status=""):
    output=[]
    for item in public_events(items):
        haystack=(item.title+" "+item.organizer+" "+" ".join(item.research_domains)).lower()
        if query.lower() not in haystack: continue
        if country_code and item.country_code.upper()!=country_code.upper(): continue
        if event_type and item.event_type!=event_type: continue
        if domain and domain.lower() not in {x.lower() for x in item.research_domains}: continue
        if event_format and item.format!=event_format: continue
        if status and item.status!=status: continue
        output.append(item)
    return tuple(sorted(output,key=lambda x:x.start_at))

def validate_registration(item,event_ids):
    if not isinstance(item,EventRegistration): return ["registration record is invalid"]
    errors=[]
    if item.event_id not in set(event_ids): errors.append("known event is required")
    if not item.participant_id.strip(): errors.append("participant ID is required")
    if item.status not in REGISTRATION_STATES: errors.append("registration status is invalid")
    if item.registered_at and _aware_datetime(item.registered_at) is None: errors.append("registered_at must be timezone-aware ISO datetime")
    return errors

def event_schedule(events):
    valid=[x for x in public_events(events) if x.status!="cancelled"]
    return tuple(sorted(valid,key=lambda x:x.start_at))

def render_research_events(st):
    st.title("Global Research Events & Conferences Network")
    st.caption("Professional World · international scientific events and networking")
    st.warning("Preview directory only. No live event feeds, ticketing, registrations, travel booking or organizer verification are connected.")
    st.subheader("Discover scientific events")
    st.markdown("Browse conferences, symposiums, workshops, webinars, summer schools and seminars by country, research domain, event format and date.")
    st.subheader("Registration and participation")
    st.markdown("Track interest, registration, waitlist, attendance and cancellation. Follow the organizer's official registration page for real participation.")
    st.subheader("Research networking")
    st.markdown("Prepare poster and oral presentation opportunities, workshops, mentoring sessions and collaboration follow-ups. Do not publish participant contact details without consent.")
    st.subheader("Event trust checks")
    st.markdown("Verify organizer identity, official source, venue, dates, registration fees, refund terms, accessibility, visa requirements and any claimed accreditation before paying or travelling.")
    st.metric("Live event providers connected",0)
