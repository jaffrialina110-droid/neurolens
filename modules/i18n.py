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
    "Some interface sections are still being translated.":
        "App ke kuch interface sections ki translation abhi jari hai.",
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
    "Change password": "Password tabdeel karein",
    "Current password": "Maujooda password",
    "New password": "Naya password",
    "Confirm new password": "Naye password ki tasdeeq karein",
    "Update password": "Password update karein",
    "Logout": "Logout",
    "Login": "Login",
    "Create Account": "Account banayein",
    "Login to NeuroLens": "NeuroLens mein login karein",
    "Username or email": "Username ya email",
    "Password": "Password",
    "Create your account": "Apna account banayein",
    "Display name": "Display name",
    "Username": "Username",
    "Email address": "Email address",
    "Email": "Email",
    "Account role": "Account ka role",
    "Login successful.": "Login kamyab raha.",
    "Login failed. Check your details.": "Login nahi ho saka. Apni details check karein.",
    "Passwords do not match.": "Passwords match nahi karte.",
    "Welcome": "Khush Aamdeed",
    "Confirm password": "Password ki tasdeeq karein",
    "Use at least 10 characters with uppercase, lowercase and a number.":
        "Kam az kam 10 characters use karein, jin mein uppercase, lowercase aur number ho.",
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
    "Explore cognition, behavior & the brain": "Cognition, behavior aur dimagh ko explore karein",
    "Explore the science behind your mind.": "Apne zehan ke peeche science ko explore karein.",
    "Meet Ayna AI": "Ayna AI se milein",
    "Start Exploring": "Explore karna shuru karein",
    "Talk to Ayna AI": "Ayna AI se baat karein",
    "Explore NeuroLens": "NeuroLens explore karein",
    "Your Learning Journey": "Aapka Learning Journey",
    "Explore cognition, behavior, brain circuits, learning, memory and artificial intelligence through interactive neuroscience experiences.":
        "Interactive neuroscience experiences ke zariye cognition, behavior, brain circuits, learning, memory aur artificial intelligence explore karein.",
    "Hello! I am Ayna, your NeuroLens AI learning companion. Let's explore the brain, behavior and cognition together.":
        "Assalam-o-alaikum! Main Ayna hoon, aapki NeuroLens AI learning companion. Aayein dimagh, behavior aur cognition explore karein.",
    "Educational AI assistant — not a medical professional.":
        "Yeh educational AI assistant hai, medical professional nahi.",
    "Explore brain regions and their cognitive functions.":
        "Dimagh ke regions aur unke cognitive functions explore karein.",
    "Learn direct, indirect and hyperdirect pathways.":
        "Direct, indirect aur hyperdirect pathways ke bare mein seekhein.",
    "Try cognitive experiments and learning activities.":
        "Cognitive experiments aur learning activities try karein.",
    "Reconstruct brain images using interactive puzzles.":
        "Interactive puzzles ke zariye brain images dobara arrange karein.",
    "Practice memory, attention, Stroop and decision tasks.":
        "Memory, attention, Stroop aur decision tasks ki practice karein.",
    "Explore reflection and evidence-informed coping tools.":
        "Reflection aur evidence-informed coping tools explore karein.",
    "Keep personal reflections in a protected space.":
        "Apni personal reflections mehfooz jagah par rakhein.",
    "Discover neuroscience and research publications.":
        "Neuroscience aur research publications daryaft karein.",
    "Write and organize your own chapters and stories.":
        "Apne chapters aur stories likhein aur organize karein.",
    "Create portraits, effects and downloadable edits.":
        "Portraits, effects aur downloadable edits banayein.",
    "Review your learning activity and self-reports.":
        "Apni learning activity aur self-reports review karein.",
    "Submit a request for a discussion with the creator.":
        "Creator ke saath discussion ke liye request bhejein.",
    "Discover the brain": "Dimagh ko daryaft karein",
    "Understand neural circuits": "Neural circuits ko samjhein",
    "Explore cognitive processes": "Cognitive processes explore karein",
    "Practice interactive challenges": "Interactive challenges ki practice karein",
    "Read scientific research": "Scientific research parhein",
    "Track your learning progress": "Apni learning progress track karein",
    "Explore selected brain structures, their functions and their connections with cognitive processes.": "Chune gaye brain structures, unke functions aur cognitive processes ke saath unke connections explore karein.",
    "Select a brain region": "Brain region select karein",
    "Location:": "Maqam:",
    "Main functions": "Bunyadi functions",
    "Scientific explanation": "Scientific wazahat",
    "Neural connections": "Neural connections",
    "Explore cognitive roles": "Cognitive roles explore karein",
    "This function is one of the processes associated with the selected brain region. Its performance depends on distributed brain networks rather than one isolated region.": "Yeh function selected brain region se mutaliq processes mein se ek hai. Iski performance mukhtalif brain networks par depend karti hai, sirf ek region par nahi.",
    "Educational overview. Brain functions are distributed and should not be interpreted as one-region-one-function.": "Yeh taleemi overview hai. Brain functions mukhtalif networks mein distributed hotay hain; inhein one-region-one-function ke taur par nahi samajhna chahiye.",
    "Cortico-Striato-Thalamo-Cortical circuits connect cortical regions, basal ganglia structures and thalamic nuclei.": "Cortico-Striato-Thalamo-Cortical circuits cortical regions, basal ganglia structures aur thalamic nuclei ko connect karte hain.",
    "This section focuses on structural circuit organization. Functional and molecular explanations can be explored as separate learning layers.": "Yeh section circuit ki structural organization par focus karta hai. Functional aur molecular explanations ko alag learning layers mein explore kiya ja sakta hai.",
    "Choose a circuit": "Circuit select karein",
    "Important structures": "Aham structures",
    "Simplified teaching diagrams do not represent every collateral projection, feedback connection or cell-type-specific pathway.": "Simplified teaching diagrams har collateral projection, feedback connection ya cell-type-specific pathway ko represent nahi karte.",
    "Circuit direction:": "Circuit ki direction:",
    "Step-by-step circuit nodes:": "Circuit nodes ki step-by-step tafseel:",
    "Direct Pathway": "Direct Pathway",
    "Indirect Pathway": "Indirect Pathway",
    "Hyperdirect Pathway": "Hyperdirect Pathway",
    "The direct pathway is commonly described as facilitating selected actions through reduced inhibitory output from basal ganglia output nuclei.": "Direct pathway ko aam tor par selected actions ko facilitate karne wala pathway samjha jata hai, jahan basal ganglia output nuclei ki inhibitory output kam hoti hai.",
    "The indirect pathway contributes to suppressing competing or unwanted actions through a sequence of inhibitory and excitatory connections.": "Indirect pathway inhibitory aur excitatory connections ke sequence ke zariye competing ya unwanted actions ko suppress karne mein hissa leta hai.",
    "The hyperdirect pathway provides a relatively rapid route from cortex to the subthalamic nucleus, which can increase basal ganglia output inhibition.": "Hyperdirect pathway cortex se subthalamic nucleus tak nisbat-an tez route deta hai, jo basal ganglia output ki inhibition barha sakta hai.",
    "Reduced inhibitory output": "Kam inhibitory output",
    "Disinhibition": "Inhibition mein kami",
    "Increased facilitation of selected activity": "Selected activity ki facilitation mein izafa",
    "Increased excitatory drive": "Excitatory drive mein izafa",
    "Increased inhibitory output": "Inhibitory output mein izafa",
    "Greater inhibition": "Zyada inhibition",
    "Reduced facilitation": "Facilitation mein kami",
    "Increased inhibition": "Inhibition mein izafa",
    "Reduced thalamocortical facilitation": "Thalamocortical facilitation mein kami",
    "Welcome to your interactive cognitive learning lab. Choose an experiment and explore your task performance.": "Aapki interactive cognitive learning lab mein khush aamdeed. Experiment select karein aur apni task performance explore karein.",
    "Neuroscience Learning Environment": "Neuroscience Learning Environment",
    "These experiments measure task performance, such as response accuracy and completion time. They do not directly measure brain activity.": "Yeh experiments task performance measure karte hain, jaise response accuracy aur completion time. Yeh directly brain activity measure nahi karte.",
    "Select your experiment": "Apna experiment select karein",
    "Practice five cognitive task categories and review your task performance.": "Paanch cognitive task categories ki practice karein aur apni task performance review karein.",
    "Learning and Self-Observation": "Learning aur khud ka mushahida",
    "Results describe performance on these specific tasks only. They are not clinical assessments, IQ tests or direct measurements of brain activity.": "Results sirf in specific tasks par performance batate hain. Yeh clinical assessments, IQ tests ya brain activity ki direct measurement nahi hain.",
    "Choose a cognitive challenge": "Cognitive challenge select karein",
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
