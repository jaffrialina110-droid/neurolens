import unittest

from modules.global_specialist_directory import (
    SpecialistProfile,
    public_directory_profiles,
    search_specialists,
    validate_profile,
)


def profile(**overrides):
    values = dict(
        profile_id="P-001",
        display_name="Demo Person",
        country_code="PK",
        profession="Clinical Neuroscientist",
        specialties=("Cognition", "Attention"),
        languages=("English", "Urdu"),
        research_interests=("Decision-making",),
        listing_consent=True,
        credential_status="verified",
        demo_record=False,
    )
    values.update(overrides)
    return SpecialistProfile(**values)


class GlobalSpecialistDirectoryTests(unittest.TestCase):
    def test_valid_profile_metadata(self):
        self.assertEqual(validate_profile(profile()), [])

    def test_public_directory_requires_consent_verified_and_non_demo(self):
        profiles = [
            profile(),
            profile(profile_id="P-002", listing_consent=False),
            profile(profile_id="P-003", credential_status="pending"),
            profile(profile_id="P-004", demo_record=True),
        ]
        self.assertEqual([item.profile_id for item in public_directory_profiles(profiles)], ["P-001"])

    def test_search_filters_public_profiles(self):
        profiles = [
            profile(),
            profile(profile_id="P-002", country_code="GB", profession="Psychiatrist",
                    specialties=("Addiction medicine",), languages=("English",),
                    research_interests=("Substance use",)),
        ]
        result = search_specialists(
            profiles, country_code="gb", specialty="addiction", language="english"
        )
        self.assertEqual([item.profile_id for item in result], ["P-002"])

    def test_search_is_case_insensitive(self):
        result = search_specialists([profile()], profession="NEURO", research_interest="decision")
        self.assertEqual(len(result), 1)

    def test_invalid_country_and_consent_are_rejected(self):
        invalid = profile(country_code="PAK", listing_consent="yes")
        errors = validate_profile(invalid)
        self.assertIn("country_code must be a two-letter code", errors)
        self.assertIn("listing_consent must be boolean", errors)

    def test_demo_profiles_never_appear_in_public_results(self):
        demo = profile(demo_record=True)
        self.assertEqual(search_specialists([demo]), [])


if __name__ == "__main__":
    unittest.main()
