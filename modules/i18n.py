"""Small, explicit NeuroLens interface translation catalog.

Unknown strings intentionally fall back to their original English text. This
keeps localization safe and incremental instead of silently mistranslating
scientific, clinical, or user-authored content.
"""

from modules.language_preferences import DEFAULT_LANGUAGE, SUPPORTED_LANGUAGES


ROMAN_ENGLISH = {
    "Language preference / Zubaan": "Zubaan ka intikhab",
    "Navigate NeuroLens": "NeuroLens mein safha chunein",
    "Initial Stage and Advanced Stage are kept as separate feature areas.":
        "Initial Stage aur Advanced Stage alag features ke taur par rakhe gaye hain.",
    "Welcome": "Khush Aamdeed",
    "Staging Feature Status": "Staging Features ki Soorat-e-Haal",
    "Account": "Account",
    "Lab": "Neuroscience Lab",
    "Cognitive Challenges": "Cognitive Challenges",
    "CSTC Circuit Learning": "CSTC Circuit Learning",
    "Explore Brain": "Dimagh ko Explore Karein",
    "Personal Healing": "Zaati Behtari ka Safar",
    "Private Journal": "Private Journal",
    "Research Library": "Research Library",
    "Personal eBook": "Personal eBook",
    "Photo Studio": "Photo Studio",
    "Progress Dashboard": "Progress Dashboard",
    "Ayna AI": "Ayna AI",
    "Appointments": "Appointments",
    "Owner Control Center": "Owner Control Center",
    "Staff Workspace": "Staff Workspace",
    "Advanced Stage": "Advanced Stage",
    "Guest language choice lasts for this session.":
        "Guest ki zubaan ki choice sirf is session tak rahegi.",
    "Language preference saved to your account.":
        "Zubaan ki preference aapke account mein save ho gayi.",
    "Full interface, Ayna AI and voice translation is being integrated.":
        "Puri app, Ayna AI aur voice ki translation par kaam jari hai.",
    "🤖 Ask Ayna AI": "Ayna AI se baat karein",
    "Explore cognition, behavior, neuroscience and research with Ayna.":
        "Ayna ke saath cognition, behavior, neuroscience aur research explore karein.",
    "Your AI Research Companion": "Aapki AI Research Companion",
    "🔊 Listen to this answer": "Yeh jawab sunein",
    "Ask Ayna about the brain, cognition or research...":
        "Ayna se dimagh, cognition ya research ke bare mein poochein...",
    "Ayna is thinking...": "Ayna soch rahi hai...",
    "Ask Ayna using your voice": "Apni awaaz se Ayna se poochein",
    "Record your question": "Apna sawal record karein",
    "Send voice question to Ayna": "Voice sawal Ayna ko bhejein",
    "Ayna has processed your voice question.":
        "Ayna ne aapka voice sawal process kar liya hai.",
    "Your current AI request limit has been reached.":
        "Aapki is session ki AI request limit poori ho gayi hai.",
    "Your NeuroLens Account": "Aapka NeuroLens Account",
    "Interactive Brain Explorer": "Interactive Brain Explorer",
    "CSTC Circuit Learning": "CSTC Circuit Learning",
    "Interactive Neuroscience Lab": "Interactive Neuroscience Lab",
    "Private Journal": "Private Journal",
    "Personal Healing Journey": "Zaati Behtari ka Safar",
    "NeuroLens Research Library": "NeuroLens Research Library",
    "Personal eBook Studio": "Personal eBook Studio",
    "✨ Cute Studio": "✨ Cute Studio",
    "📊 My Progress": "📊 Meri Progress",
    "📅 Appointments & Consultation": "📅 Appointments aur Consultation",
    "🛡️ NeuroLens Owner Control Center": "🛡️ NeuroLens Owner Control Center",
    "👥 NeuroLens Staff Workspace": "👥 NeuroLens Staff Workspace",
    "🚀 NeuroLens Advanced Stage": "🚀 NeuroLens Advanced Stage",
    "NeuroLens — Staging Feature Status": "NeuroLens — Staging Features ki Soorat-e-Haal",
    "Welcome to NeuroLens": "NeuroLens mein Khush Aamdeed",
    "Explore the science behind your mind.": "Apne zehan ke peeche science ko explore karein.",
    "Meet Ayna AI": "Ayna AI se milein",
    "Start Exploring": "Explore karna shuru karein",
    "Talk to Ayna AI": "Ayna AI se baat karein",
    "Explore NeuroLens": "NeuroLens explore karein",
    "Your Learning Journey": "Aapka Learning Journey",
}


def translate_text(text, language=DEFAULT_LANGUAGE):
    """Translate catalogued interface text; preserve unknown text unchanged."""
    if type(text) is not str:
        return text
    if type(language) is not str or language not in SUPPORTED_LANGUAGES:
        language = DEFAULT_LANGUAGE
    if language == "Roman English":
        return ROMAN_ENGLISH.get(text, text)
    return text
