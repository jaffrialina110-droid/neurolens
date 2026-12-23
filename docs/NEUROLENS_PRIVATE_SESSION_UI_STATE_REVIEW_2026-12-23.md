# Private-session plaintext UI-state review — 2026-12-23

## Scope

Source-level review of `app.py` Private Journal and Personal eBook Studio UI state, following the existing encrypted-at-rest and idle-session review. This is not a live deployment inspection or a claim of secure memory erasure.

## Findings

### 1. Decrypted records are returned as local page variables

- `get_private_journal_entries()` decrypts account-scoped rows into a local `decrypted_entries` list and returns it to `page_private_journal()`.
- `load_ebook_chapters()` decrypts account-scoped rows into a local `output` list and returns it to `page_personal_ebook()`.
- The inspected call sites render these lists directly; no explicit assignment of the decrypted lists to `st.session_state.journal_entries` or `st.session_state.ebook_chapters` was found in these page functions.
- This reduces persistent application-level session-state exposure, but does not prove plaintext is erased from Python process memory, Streamlit internals, browser memory, rendered DOM, screenshots, or user-created downloads.

### 2. Private editor widgets contain plaintext while rendered

- The Private Journal editor uses an unkeyed `st.text_area` for the current entry.
- The eBook editor uses an unkeyed `st.text_area` for chapter content.
- Streamlit maintains widget values across reruns while widgets remain active. The source does not explicitly clear these editor values as part of `clear_private_session()`.
- Because these text areas have no explicit keys, there is no stable, targeted application key currently available for an intentional pre-render cleanup routine.
- The pages call `private_session_active()` before rendering the decrypted entries/editors. On timeout, they return to the locked UI. The lock button also clears the vault key and reruns the app. Streamlit's normal widget lifecycle may discard state for widgets no longer rendered, but this review does not treat that framework behavior as a verified secure-erasure guarantee.

### 3. Unlock/recovery inputs have explicit widget keys

- Journal PIN/recovery inputs use `journal_unlock_pin`, `journal_recovery_code`, `journal_recovery_new_pin`, `journal_new_pin`, and `journal_confirm_pin`.
- The eBook unlock PIN uses `ebook_unlock_pin`.
- `clear_private_session()` currently clears only the unlocked flag, last-activity timestamp, and master key. It does not explicitly clear these widget keys.
- Streamlit may clean up state for widgets that are not rendered in a subsequent run; this behavior is not a substitute for a tested private-input lifecycle.

## Risk and recommendation

Treat residual UI/widget plaintext as a **defense-in-depth gap**, not as proof that another account can read the content. Account-switch cleanup removes the named application data keys and clears the vault master key, and the encrypted database reads remain user-scoped.

Do not add widget-key deletion blindly inside `clear_private_session()`: that helper is called from paths that can run after widgets have already been instantiated, and Streamlit can reject mutation of widget state after instantiation. A safe remediation needs a deliberate two-phase cleanup design (set a cleanup marker, then remove stable sensitive widget keys at the start of a later run before rendering those widgets), plus Streamlit runtime tests for lock, timeout, logout, account switch, failed unlock, and recovery.

Before implementing, assign stable keys to private text widgets and define exactly which fields should be cleared on each transition. Avoid clearing ordinary unsaved text on a harmless rerun unless the UI clearly warns users that locking discards unsaved content. Do not claim secure memory erasure.

## Test coverage gap

Existing vault runtime and atomicity tests cover key/session gating and database transactions. The inspected test inventory does not show a dedicated Streamlit UI lifecycle test proving that journal/eBook editor values and PIN/recovery widget values are cleared after lock, idle timeout, logout, account switch, or recovery.

## Status

Documentation-only security finding. No application code changed by this review. The draft PR remains unmerged and undeployed.

### 4. eBook Studio has no page-level lock control

- The inspected `page_personal_ebook()` page provides an unlock control and save/delete/export actions, but no explicit "Lock" button.
- The Private Journal page does provide a lock button. A user currently has to navigate there to use that control, or wait for the configured inactivity timeout.
- This is a consistency and user-control gap. It does not bypass the timeout check on protected eBook data operations, but the user has no direct lock action on the eBook page.
- Consider adding a matching explicit lock control after designing the same safe widget cleanup lifecycle described above. The action should clear the master key, mark sensitive widget cleanup for the next run, and rerun without attempting to mutate already-instantiated widget keys.

### 5. Account-switch cleanup does not explicitly name private widget keys

- `clear_account_scoped_session_data()` removes application-level account data and clears the private master key, but its explicit key list does not include `journal_unlock_pin`, `journal_recovery_code`, `journal_recovery_new_pin`, `journal_new_pin`, `journal_confirm_pin`, or `ebook_unlock_pin`.
- The journal and eBook content text areas are currently unkeyed, so there is no stable key in the inspected source for targeted cleanup.
- This reinforces the need for a tested, staged cleanup routine. It is not evidence that another account can decrypt or read the prior account's encrypted journal; the vault key is cleared and database queries remain account-scoped.
