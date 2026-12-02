"""Disabled legacy Private Ask Ayna prototype.

The former implementation used a shared hard-coded PIN and unsalted SHA-256,
so it must not protect private conversations or be presented as a secure lock.
The secure primitives in modules.private_lock are not yet integrated into this
legacy UI. Keep this route fail-closed until a reviewed account-bound flow,
persistent lockout, encrypted storage, and recovery process are implemented.
"""


def security_screen():
    """Fail closed; never initialize or expose the insecure legacy chat."""
    import streamlit as st

    st.error(
        "Legacy Private Ask Ayna is disabled because its old PIN protection "
        "is not secure."
    )
    st.info(
        "Private access will return only after account-bound PIN protection, "
        "encrypted storage, lockout, and recovery are fully integrated and tested."
    )


def render():
    security_screen()
