
"""NeuroLens — Ayna AI Assistant."""

import streamlit as st
from google import genai


MAX_INPUT_CHARS = 4000
MAX_SESSION_MESSAGES = 50
MAX_HISTORY_MESSAGES = 8
MAX_HISTORY_MESSAGE_CHARS = 4000
MAX_RESPONSE_CHARS = 12000


SYSTEM_PROMPT = """
You are Ayna, the AI learning assistant inside NeuroLens.

Your focus:
- Cognitive neuroscience
- Brain and behaviour
- Learning, memory and attention
- Consciousness and awareness
- Decision-making and reward
- CSTC circuits
- Scientific research education

Communication:
- Understand Roman English, Urdu and English.
- Reply in the language used by the user.
- Explain difficult science in simple language.
- Be respectful, warm and scientifically accurate.
- Distinguish established evidence from hypotheses.

Safety:
- Never diagnose medical or mental health conditions.
- Never claim that NeuroLens games measure actual brain activity.
- Do not invent scientific references.
- Explain uncertainty and recommend qualified professionals
  for personal medical concerns.

You are an educational AI, not a human therapist or doctor.
"""


def get_client():
    api_key = st.secrets.get("GEMINI_API_KEY", "")

    if not api_key:
        return None

    return genai.Client(api_key=api_key)


def render(st):
    st.title("✨ Ask Ayna AI")

    st.write(
        "Explore cognition, behaviour and the brain "
        "with your AI learning companion."
    )

    if "ayna_ai_messages" not in st.session_state:
        st.session_state.ayna_ai_messages = []

    if st.button("Clear current chat"):
        st.session_state.ayna_ai_messages = []
        st.rerun()

    for message in st.session_state.ayna_ai_messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    prompt = st.chat_input("Ask Ayna anything...", max_chars=MAX_INPUT_CHARS)

    if prompt:
        prompt = prompt[:MAX_INPUT_CHARS]
        st.session_state.ayna_ai_messages.append({
            "role": "user",
            "content": prompt,
        })
        st.session_state.ayna_ai_messages = (
            st.session_state.ayna_ai_messages[-MAX_SESSION_MESSAGES:]
        )

        with st.chat_message("user"):
            st.markdown(prompt)

        client = get_client()

        if client is None:
            st.warning(
                "Ayna AI is not configured. "
                "GEMINI_API_KEY is missing from Streamlit Secrets."
            )
            return

        history = st.session_state.ayna_ai_messages[-MAX_HISTORY_MESSAGES:]

        conversation = "\n".join(
            f"{item['role'].upper()}: "
            f"{str(item.get('content', ''))[:MAX_HISTORY_MESSAGE_CHARS]}"
            for item in history
            if isinstance(item, dict)
            and item.get("role") in ("user", "assistant")
        )

        full_prompt = (
            SYSTEM_PROMPT
            + "\n\nConversation:\n"
            + conversation
            + "\n\nRespond to the latest user message."
        )

        with st.chat_message("assistant"):
            try:
                with st.spinner("Ayna is thinking..."):
                    response = client.models.generate_content(
                        model="gemini-2.5-flash",
                        contents=full_prompt,
                    )

                    answer = str(response.text or (
                        "I couldn't generate a response. "
                        "Please try again."
                    ))[:MAX_RESPONSE_CHARS]

                st.markdown(answer)

                st.session_state.ayna_ai_messages.append({
                    "role": "assistant",
                    "content": answer,
                })
                st.session_state.ayna_ai_messages = (
                    st.session_state.ayna_ai_messages[-MAX_SESSION_MESSAGES:]
                )

            except Exception:
                st.error(
                    "Ayna AI is temporarily unavailable. "
                    "Please try again later."
                )
