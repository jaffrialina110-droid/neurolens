"""Consent-first international specialist directory preview for NeuroLens.

All records are fictional demonstrations. No real professional is verified or
listed by this module. Real directory publication requires credential review,
professional consent, privacy review and jurisdictional controls.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SpecialistProfile:
    profile_id: str
    display_name: str
    country_code: str
    profession: str
    specialties: tuple[str, ...]
    languages: tuple[str, ...]
    research_interests: tuple[str, ...]
    listing_consent: bool
    credential_status: str
    demo_record: bool = True


def validate_profile(profile: SpecialistProfile) -> list[str]:
    if not isinstance(profile, SpecialistProfile):
        raise TypeError("profile must be a SpecialistProfile")
    errors = []
    for field in ("profile_id", "display_name", "country_code", "profession"):
        value = getattr(profile, field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{field} is required")
    if isinstance(profile.country_code, str) and (
        len(profile.country_code) != 2 or not profile.country_code.isalpha()
    ):
        errors.append("country_code must be a two-letter code")
    for field in ("specialties", "languages", "research_interests"):
        values = getattr(profile, field)
        if not isinstance(values, tuple) or any(
            not isinstance(item, str) or not item.strip() for item in values
        ):
            errors.append(f"{field} must be a tuple of non-empty strings")
    if type(profile.listing_consent) is not bool:
        errors.append("listing_consent must be boolean")
    if type(profile.demo_record) is not bool:
        errors.append("demo_record must be boolean")
    if profile.credential_status not in {"pending", "verified", "rejected", "expired", "suspended"}:
        errors.append("credential_status is not recognized")
    return errors


def public_directory_profiles(profiles: list[SpecialistProfile]) -> list[SpecialistProfile]:
    """Return only consented, verified, non-demo profiles."""
    visible = []
    for profile in profiles:
        if validate_profile(profile):
            continue
        if (
            profile.listing_consent is True
            and profile.credential_status == "verified"
            and profile.demo_record is False
        ):
            visible.append(profile)
    return visible


def search_specialists(
    profiles: list[SpecialistProfile],
    *,
    country_code: str = "",
    profession: str = "",
    specialty: str = "",
    language: str = "",
    research_interest: str = "",
) -> list[SpecialistProfile]:
    """Search public profiles only; matching is case-insensitive."""
    country_code = country_code.strip().casefold()
    profession = profession.strip().casefold()
    specialty = specialty.strip().casefold()
    language = language.strip().casefold()
    research_interest = research_interest.strip().casefold()

    def matches(profile: SpecialistProfile) -> bool:
        return (
            (not country_code or profile.country_code.casefold() == country_code)
            and (not profession or profession in profile.profession.casefold())
            and (not specialty or any(specialty in item.casefold() for item in profile.specialties))
            and (not language or any(language in item.casefold() for item in profile.languages))
            and (not research_interest or any(
                research_interest in item.casefold() for item in profile.research_interests
            ))
        )

    return [profile for profile in public_directory_profiles(profiles) if matches(profile)]


def render_specialist_directory(st):
    st.title("🌍 Global Specialist Network")
    st.caption("International discovery preview · privacy and consent first")
    st.warning(
        "All profiles below are fictional examples. This is not a live professional "
        "directory, and no real specialist has been credential-verified through NeuroLens."
    )
    demo_profiles = [
        SpecialistProfile(
            "DEMO-SP-001", "Demo Specialist A", "PK", "Clinical Neuroscientist",
            ("Cognition", "Attention"), ("English", "Urdu"),
            ("Decision-making", "Neuroplasticity"), True, "verified", True
        ),
        SpecialistProfile(
            "DEMO-SP-002", "Demo Specialist B", "GB", "Clinical Psychologist",
            ("Addiction recovery", "Behaviour change"), ("English",),
            ("Substance use", "Relapse prevention"), True, "verified", True
        ),
        SpecialistProfile(
            "DEMO-SP-003", "Demo Specialist C", "AE", "Psychiatrist",
            ("Mental health", "Addiction medicine"), ("Arabic", "English"),
            ("Clinical neuroscience",), False, "verified", True
        ),
    ]
    st.info(
        f"{len(public_directory_profiles(demo_profiles))} real public profiles available. "
        "Demo profiles are intentionally excluded from public search."
    )
    st.subheader("Discovery filters")
    country = st.text_input("Country code (optional)", placeholder="e.g. PK")
    profession = st.text_input("Profession (optional)", placeholder="e.g. Neuroscientist")
    specialty = st.text_input("Specialty (optional)", placeholder="e.g. Addiction")
    language = st.text_input("Language (optional)", placeholder="e.g. English")
    interest = st.text_input("Research interest (optional)", placeholder="e.g. Cognition")
    results = search_specialists(
        demo_profiles,
        country_code=country,
        profession=profession,
        specialty=specialty,
        language=language,
        research_interest=interest,
    )
    st.subheader("Public specialist results")
    if not results:
        st.info("No real consented and verified profiles are currently available.")
    else:
        for profile in results:
            st.markdown(f"**{profile.display_name}** · {profile.profession}")
            st.caption(
                f"{profile.country_code} · {', '.join(profile.specialties)} · "
                f"Languages: {', '.join(profile.languages)}"
            )
    st.subheader("Profile publication requirements")
    st.markdown(
        "- Explicit opt-in before any profile becomes publicly searchable.\n"
        "- Human credential review and current jurisdiction-specific licence checks.\n"
        "- Professionals control approved public fields and can withdraw listing consent.\n"
        "- Never display licence numbers, identity documents, private contact details or patient data.\n"
        "- Show verification scope, jurisdiction and last-reviewed date only after an auditable review.\n"
        "- No public profile means no inference that a professional is unqualified."
    )
