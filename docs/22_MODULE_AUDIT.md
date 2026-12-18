# NeuroLens 22-Module / Navigation Audit

Audit date: 2026-12-18  
Audited ref: `recovery-platform-development`  
Scope: static inspection of `app.py` navigation, page-function registry, and repository tree. This is a code-structure audit, not a runtime or clinical validation.

## Important interpretation

A page name appearing in navigation is not proof that its feature works. A page-function name being defined is only evidence that a Python entry point exists; its internal behavior, authorization, database compatibility, mobile layout, and runtime execution need separate review. No completion percentage is assigned from this static scan alone.

## Findings

- The sidebar navigation registry contains 35 page labels.
- The page-function registry contains 39 route entries (including four additional billing/appointment pages that are not in the sidebar list).
- 13 registered navigation labels have no matching page function in the inspected `app.py` definitions. The final router therefore displays its “page not available” warning for those entries.
- Several page functions exist, but this audit does not establish that their features are complete or safe for production.
- `page_photo_studio` and `page_progress_dashboard` are each defined twice in `app.py`; Python uses the later definition. These duplicates need a behavior-by-behavior comparison before removing either definition.
- The legacy router and its helper definitions remain earlier in the file. The final startup block now calls the later `run_neurolens` implementation; the earlier startup guard was removed in the preceding commit.
- The repository has deeply nested module paths (for example, multiple repeated `modules/` directories). This makes imports and ownership harder to audit and should be cleaned up only with a dedicated migration and import review.

## Navigation labels with a page-function symbol found

These labels have a matching function symbol in the final route registry and `app.py`: Welcome, Account, Lab, Cognitive Challenges, CSTC Circuit Learning, Explore Brain, Personal Healing, Private Journal, Recovery Space, Professional Portal, Patient Consent Centre, Research Library, Personal eBook, Photo Studio, Progress Dashboard, My Progress, Ayna AI, Ask Ayna, Appointments, Owner Control Center, Staff Workspace, Advanced Stage.

This is only route-symbol evidence. It does not mean all these modules are complete.

## Navigation labels with no matching page-function symbol

- Brain Journey
- Brain Puzzle
- Research Book
- Private Ask Ayna
- AI Mood & Behaviour
- NeuroSocial
- Behaviour Decoding Forum
- Eye Tracking
- EEG / Biosignal Lab
- Brain Exercises
- Payment Demo
- System Health
- Settings

These entries currently route to the final router's unavailable-page warning rather than a working page function.

## Registered routes outside the 35-label sidebar

The route registry also includes Secure Appointment Requests, Consultation Fees & Billing, Account Plans & Fees, and Payment History & Refunds. These have page-function symbols, but are not present in the visible sidebar navigation list captured in this audit. Their reachability must be checked before calling them user-accessible.

## Next engineering actions

1. Decide which of the 13 unavailable navigation entries should be hidden, visibly marked Planned, or implemented. Do not silently map them to unrelated pages.
2. Compare the two definitions each of `page_photo_studio` and `page_progress_dashboard`; consolidate only after preserving the intended behavior.
3. Review whether the four billing/appointment routes should be deliberately added to navigation with appropriate login and role guards.
4. Audit each of the 22 user-planned modules against its actual implementation, not just navigation names.
5. Run import/startup and module-level tests in a project runtime, then do a mobile-width manual review.
6. Keep the development branch separate. Do not merge or deploy until explicitly approved.

## Not verified by this audit

No Streamlit app launch, Python test suite, database migration, hosted environment, payment provider, or live user workflow was executed. No conclusion is made about clinical effectiveness, professional credential validity, or production security.


## Duplicate page-definition follow-up (2026-12-18)

A direct comparison of the two definitions of each duplicated page in `app.py` found:

- `page_photo_studio` at lines 3948 and 4384: both definitions are exactly identical (123 lines each). The later definition currently overrides the earlier one. Removing one copy is a low-risk cleanup candidate, subject to reviewing surrounding section boundaries.
- `page_progress_dashboard` at lines 4071 and 4507: the definitions are not identical. Their dashboard logic shares the same first 213 lines, but the earlier definition contains two additional navigation buttons: **Open Interactive Lab** and **Explore the Brain**. The later definition (the active one) does not contain those buttons. The later definition is 15 lines shorter.

**Decision:** Do not remove or replace the Progress Dashboard definition until the two navigation actions are deliberately preserved or confirmed obsolete. No source-code cleanup was made in this follow-up; this is a static source comparison, not a runtime test.


## Brain Journey wiring update (2026-12-18)

Repository tree inspection found an existing `modules/brain_journey.py` module with an exported `render_brain_journey` function. It was not connected to the final page router. The development branch now imports that renderer and defines `page_brain_journey()` as its navigation wrapper, so the existing **Brain Journey** navigation entry has a matching page function.

This is a source-wiring change only. The Streamlit page has not been launched, the animation asset has not been runtime-checked, and its voice/AI interactions have not been tested. The other 12 page-function candidates remain without matching definitions in `app.py` at this static inspection point.


## Brain Puzzle follow-up (2026-12-18)

A focused source check found:

- The feature flag `FEATURES["brain_puzzle"]` is enabled.
- The sidebar contains the **Brain Puzzle** label and the final route registry points it to `page_brain_puzzle`.
- No `page_brain_puzzle` definition was found in the inspected final `app.py` route section.
- The likely top-level module candidates `modules/brain_puzzle.py`, `modules/brain_picture_puzzle.py`, and `modules/brain_puzzle_world.py` do not exist on the development branch at those paths.
- GitHub code search did not return a matching existing implementation. This is not proof that no deeply nested or differently named implementation exists.

**Decision:** Do not create a placeholder route that suggests the puzzle is working, and do not map it to Brain Journey. The next safe step is to inspect the full repository file tree and assets for an existing brain image/puzzle implementation. If none exists, implement the planned 3×3/4×4 image-reconstruction game as a separate module, with an explicit image asset and session-scoped puzzle state. No Brain Puzzle source code was changed in this audit.


## Brain Puzzle connection update (2026-12-18)

Repository-tree inspection identified an existing root-level `puzzle.py` implementation and a root-level `brain.png` asset. The earlier check only tested likely `modules/...` paths and therefore missed this implementation.

Changes on the development branch:

- Imported `puzzle_screen` from the existing root-level `puzzle.py` in `app.py`.
- Added `page_brain_puzzle()` to the final router's function namespace. It respects the existing `brain_puzzle` feature flag and passes the repository's actual `brain.png` path.
- Updated `puzzle.py` to embed the local image as a data URI before rendering the isolated HTML component, avoiding reliance on an iframe-relative local file URL.
- Preserved the existing 3×3, 4×4, and 5×5 levels and touch/mouse drag interactions; no duplicate puzzle module was created.

**Validation status:** source wiring and file paths were statically checked against the repository tree. The Streamlit app and iframe were not launched; mobile drag behavior and completion messaging remain untested. This is not a runtime-verified feature yet.


## Research Book connection update (2026-12-18)

Repository-tree inspection identified an existing `modules/research.py` implementation with `research_screen()` and `render()`. The existing Research Library in `app.py` is a separate Europe PMC publication search and bookmark page; it is not substituted for the Research Book.

Changes on the development branch:

- Imported `research_screen` from `modules.research` in `app.py`.
- Added `page_research_book()` calling the existing research screen. The final route registry already maps the Research Book label to this function.
- Preserved the existing Simple Mode / Research Mode, topic summaries, concept map, suggested references, and session-state research notes.

**Validation status:** route and import were statically checked. Streamlit runtime and topic content accuracy were not independently tested; research notes currently save in session state, not persistent user storage.


## Private Ask Ayna audit and safe route (2026-12-18)

Findings:

- The sidebar route already listed `page_private_ask_ayna`, but no such function existed in `app.py` and no dedicated Private Ask Ayna module was found in the development-branch tree.
- The existing `modules/modules/modules/modules/ayna_ai.py` is the general Ask Ayna AI. It keeps the visible conversation in Streamlit session state; it is not a dedicated encrypted private-chat store.
- The existing Private Journal vault is a separate feature. It uses per-user vault records, PBKDF2-HMAC-SHA256 derivation, Fernet-wrapped master keys, and a recovery code. This does not mean Ayna AI conversations are encrypted or private-persisted.
- The inspected Private Journal flow uses a 6–12 digit PIN, PBKDF2-HMAC-SHA256 (310,000 iterations) for secret verification and 480,000 iterations for key derivation, plus a five-failure/five-minute lockout. Runtime/security testing is still required; this is not a full security certification.

Change:

- Added `page_private_ask_ayna()` as an authenticated, explicit unavailable-state page. It does not accept or store sensitive messages and explains the missing safeguards instead of pretending private chat is operational.

Still required before enabling private AI chat: dedicated per-user encrypted message storage, secure key management, authorization checks on every read/write/delete, retention and account-deletion behavior, export/deletion controls, rate limiting, audit review, and automated security tests. No chat history is copied from the general Ask Ayna feature.

**Validation:** static source inspection only. Streamlit runtime and security tests were not run.


## AI Mood & Behaviour connection update (2026-12-18)

Found existing `modules/behaviour.py` with text mood reflection, optional Gemini analysis, audio input, and spoken response. It was not connected: sidebar referenced `page_mood_behaviour`, but no route function existed.

Changes on the development branch:

- Imported `behaviour_screen` and added `page_mood_behaviour()` to the final router namespace.
- Added an `ai_mood_behaviour` feature flag (enabled in the current development branch).
- Updated Gemini setup to use configured `GEMINI_API_KEY` and model `gemini-2.5-flash`.
- Added explicit consent checkboxes before submitting text or voice to AI processing.
- Used the uploaded audio's reported MIME type rather than hardcoding WAV.
- Escaped AI-returned display text before inserting it into HTML.
- Added self-reflection / non-diagnostic and AI-provider processing disclosure.

Limitations: local text fallback uses simple keyword matching and can misread context, sarcasm, negation or multilingual phrasing. Audio analysis requires configured Gemini access and supported audio input. The page does not persist mood history and does not measure brain activity or diagnose mental-health conditions. Static review only; runtime, audio MIME compatibility, provider behavior, and security tests have not been run.


## NeuroSocial and Behaviour Decoding Forum audit (2026-12-18)

Repository tree and `app.py` search found no dedicated NeuroSocial or Forum module, database schema, post/comment handlers, messaging backend, moderation workflow, or privacy controls. Sidebar route registry referenced `page_neurosocial` and `page_forum`, but those route functions were absent. The Advanced NeuroSocial feature flag is currently disabled.

Changes on the development branch:

- Added `page_neurosocial()` with an explicit disabled/unavailable state; it does not collect profiles, posts, comments, messages, or notification data.
- Added `page_forum()` with an explicit unavailable state; it does not accept posts or comments.
- Kept the Advanced NeuroSocial feature flag disabled. No mock community backend or fake messaging capability was introduced.

Before implementation, design and test: user-controlled profiles and visibility, private-by-default recovery information, consent-based direct messaging, block/report controls, moderation queue and escalation policy, abuse/rate limiting, deletion/export/retention, age and safety policy, and strict separation of public community data from private recovery records. Static review only; no runtime tests.


## Eye Tracking and EEG / Biosignal Lab audit (2026-12-18)

Repository tree inspection found no eye-tracking, gaze, pupil, webcam, EEG, or biosignal implementation module. No OpenCV/MediaPipe camera processing, sensor interface, calibration routine, or device data pipeline was found in the inspected app source. Sidebar registry referenced `page_eye_tracking` and `page_eeg_lab`, but the functions were absent.

Changes on the development branch:

- Added `page_eye_tracking()` as an explicit unavailable-state page. It does not request camera access or collect face/eye data.
- Added `page_eeg_lab()` as an explicit unavailable-state page. It does not connect to sensors or claim to measure brain activity.
- No hardware integration or simulated physiological result was added.

Before implementation: define supported devices and permissions, calibration and signal-quality checks, local-first processing, data retention/deletion, consent and withdrawal, accessibility alternatives, and non-diagnostic interpretation. Browser/Streamlit hardware permissions and device compatibility require testing on target devices. Static review only; no runtime tests.


## Brain Exercises / Adaptive Cognitive Exercises audit (2026-12-18)

Repository inspection found two existing task implementations: `modules/exercises.py` (adaptive difficulty across Attention, Working Memory, Memory, Decision Making, Inhibitory Control and Cognitive Flexibility) and the deeply nested `modules/modules/modules/modules/modules/cognitive_challenges.py` (Memory Sequence, Attention, Stroop, Pattern Recognition and Decision & Reward). The app already has a separate `page_cognitive_challenges()` implementation and route. The sidebar's `Brain Exercises` route referenced a missing `page_brain_exercises` function.

Changes on the development branch:

- Imported the existing `exercises_screen` from `modules.exercises`.
- Added `page_brain_exercises()` and connected the existing sidebar route to it.
- Kept the existing `cognitive_challenges` feature flag as the gate.
- No new clinical scoring or brain-activity claims added. Existing exercise history is held in Streamlit session state and is not durable across sessions.

Static code review only. Adaptive difficulty uses recent task accuracy as a practice-level heuristic; it is not a validated assessment. Runtime, state-transition, mobile layout and accessibility tests have not been run. The second deeply nested cognitive_challenges module was not changed because a separate page implementation already exists in app.py.


## Payment Demo, System Health and Settings audit (2026-12-18)

The sidebar route registry referenced `page_payment_demo`, `page_system_health`, and `page_settings`, but no corresponding page functions were found. The repository does contain a consultation payment ledger and a `user_settings` table with a language field; neither establishes a live payment gateway or a full settings center.

Changes on the development branch:

- Added a Payment Demo unavailable-state page that explicitly states no checkout, card collection, gateway, or provider webhook is connected.
- Added a limited System Health page that checks only a local SQLite `SELECT 1` connection and does not expose secrets or user records. It is not a full infrastructure/security health check.
- Added an authenticated Settings page to read and save the signed-in user's language preference (English/Urdu) in the existing `user_settings` table. UI translation coverage is not claimed.

Static code review only. No runtime test or payment provider test was run. The save path uses SQLite upsert; compatibility and account/session behavior still need runtime testing.


## 22-module roadmap comparison (2026-12-18)

A separate evidence-based matrix is now maintained in `docs/22_MODULE_ROADMAP_STATUS.md`. It distinguishes connected source, partial implementations, placeholders, and modules needing deeper review. Static inspection counted 35 sidebar labels; each has a candidate page function in the current route registry, but this does not mean all 35 pages are fully implemented or runtime-tested. The matrix deliberately assigns no overall completion percentage because acceptance criteria and executed tests are not yet available.
