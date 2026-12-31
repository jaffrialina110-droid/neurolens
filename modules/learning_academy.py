"""Global research training and education academy preview."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date

COURSE_STATES={"draft","published","archived"}
LEVELS={"introductory","intermediate","advanced"}
LEARNING_FORMATS={"self_paced","live_online","hybrid","in_person"}
ENROLLMENT_STATES={"enrolled","in_progress","completed","withdrawn"}
ASSESSMENT_STATES={"not_started","in_progress","passed","not_passed"}
CREDENTIAL_STATES={"not_issued","pending_review","issued","revoked","expired"}

@dataclass(frozen=True)
class LearningCourse:
    course_id:str
    title:str
    provider:str
    description:str
    domain:str
    level:str
    format:str
    duration_hours:int
    language:str
    prerequisites:tuple[str,...]=()
    learning_outcomes:tuple[str,...]=()
    source_url:str=""
    state:str="draft"
    certificate_available:bool=False

@dataclass(frozen=True)
class CourseEnrollment:
    enrollment_id:str
    course_id:str
    learner_id:str
    status:str="enrolled"
    progress_percent:int=0
    assessment_status:str="not_started"
    enrolled_on:str=""
    completed_on:str=""

@dataclass(frozen=True)
class LearningCredential:
    credential_id:str
    enrollment_id:str
    credential_title:str
    issuer:str
    issue_date:str
    credential_status:str="pending_review"
    verification_url:str=""
    verified_by:str=""

def validate_course(course):
    if not isinstance(course,LearningCourse): return ["course record is invalid"]
    errors=[]
    for field in ("course_id","title","provider","description","domain","language"):
        value=getattr(course,field)
        if not isinstance(value,str) or not value.strip(): errors.append(field+" is required")
    if course.level not in LEVELS: errors.append("course level is invalid")
    if course.format not in LEARNING_FORMATS: errors.append("learning format is invalid")
    if type(course.duration_hours) is not int or course.duration_hours<1: errors.append("duration_hours must be a positive integer")
    if course.state not in COURSE_STATES: errors.append("course state is invalid")
    if course.source_url and not course.source_url.startswith("https://"): errors.append("course source URL must use HTTPS")
    if course.state=="published" and not course.learning_outcomes: errors.append("published courses require learning outcomes")
    return errors

def public_courses(courses):
    return tuple(x for x in courses if not validate_course(x) and x.state=="published")

def search_courses(courses,query="",domain="",level="",language="",learning_format=""):
    output=[]
    for course in public_courses(courses):
        if query.lower() not in (course.title+" "+course.provider+" "+course.description).lower(): continue
        if domain and domain.lower()!=course.domain.lower(): continue
        if level and level!=course.level: continue
        if language and language.lower()!=course.language.lower(): continue
        if learning_format and learning_format!=course.format: continue
        output.append(course)
    return tuple(sorted(output,key=lambda x:(x.domain,x.title.lower())))

def validate_enrollment(enrollment,course_ids):
    if not isinstance(enrollment,CourseEnrollment): return ["enrollment record is invalid"]
    errors=[]
    if not enrollment.enrollment_id.strip(): errors.append("enrollment ID is required")
    if enrollment.course_id not in set(course_ids): errors.append("known course is required")
    if not enrollment.learner_id.strip(): errors.append("learner ID is required")
    if enrollment.status not in ENROLLMENT_STATES: errors.append("enrollment status is invalid")
    if type(enrollment.progress_percent) is not int or not 0<=enrollment.progress_percent<=100: errors.append("progress must be an integer from 0 to 100")
    if enrollment.assessment_status not in ASSESSMENT_STATES: errors.append("assessment status is invalid")
    if enrollment.status=="completed" and (enrollment.progress_percent!=100 or enrollment.assessment_status!="passed"):
        errors.append("completion requires 100 percent progress and a passed assessment")
    for field in ("enrolled_on","completed_on"):
        value=getattr(enrollment,field)
        if value:
            try: date.fromisoformat(value)
            except (TypeError,ValueError): errors.append(field+" must be an ISO date")
    if enrollment.status=="completed" and not enrollment.completed_on: errors.append("completed_on is required for completed enrollment")
    return errors

def validate_credential(credential,enrollment_ids):
    if not isinstance(credential,LearningCredential): return ["credential record is invalid"]
    errors=[]
    for field in ("credential_id","enrollment_id","credential_title","issuer","issue_date"):
        if not getattr(credential,field).strip(): errors.append(field+" is required")
    if credential.enrollment_id not in set(enrollment_ids): errors.append("known enrollment is required")
    try: date.fromisoformat(credential.issue_date)
    except (TypeError,ValueError): errors.append("issue_date must be an ISO date")
    if credential.credential_status not in CREDENTIAL_STATES: errors.append("credential status is invalid")
    if credential.verification_url and not credential.verification_url.startswith("https://"): errors.append("verification URL must use HTTPS")
    if credential.credential_status=="issued" and not credential.verified_by.strip(): errors.append("issued credentials require a recorded verifier")
    return errors

def learning_pathway(courses):
    published=public_courses(courses)
    return {level:tuple(x for x in published if x.level==level) for level in ("introductory","intermediate","advanced")}

def render_learning_academy(st):
    st.title("Global Research Training & Education Academy")
    st.caption("Professional World · structured learning and researcher development")
    st.warning("Academy preview only. No live course providers, teaching sessions, examinations, accredited qualifications or certificate issuer integrations are connected.")
    st.subheader("Research learning catalogue")
    st.markdown("Explore introductory, intermediate and advanced learning in cognitive neuroscience, research methods, ethics, data governance, statistics, AI and scientific communication.")
    st.subheader("Personal learning pathways")
    st.markdown("Build a pathway from foundations to specialist skills using prerequisites, learning outcomes, course format, duration and language.")
    st.subheader("Progress and assessment")
    st.markdown("Track enrolment, progress, assessments and completion. Course completion must be based on the provider's actual requirements.")
    st.subheader("Certificates and credentials")
    st.markdown("Distinguish attendance certificates, course-completion certificates and accredited qualifications. Only the issuing organization can confirm authenticity; NeuroLens must not imply accreditation.")
    st.subheader("Mentorship and career development")
    st.markdown("Connect learning to research mentorship, project experience, presentation skills and professional development, with clear mentor roles and safeguarding.")
    st.metric("Live course-provider integrations",0)
