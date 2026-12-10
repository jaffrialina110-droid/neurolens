# NeuroLens Staging Branch Protection Runbook

## Why this is required

The `neurolens-staging-preview` branch currently has branch protection disabled.
CI passing on pushes is useful, but without branch rules a direct push or force-push can bypass the intended review process.

This runbook documents the recommended GitHub settings. It does not change repository settings by itself.

## Apply in GitHub

Repository: `jaffrialina110-droid/neurolens`

1. Open **Settings → Branches → Add branch ruleset** (or **Branch protection rules → Add rule**, depending on the GitHub UI).
2. Target only the branch name `neurolens-staging-preview`. Do not apply this runbook to `main`.
3. Enable **Require a pull request before merging**.
4. Require at least one approval if another trusted reviewer is available. If the repository has only one maintainer, do not create a fake approval requirement; use owner review and the passing CI checks until a second reviewer is available.
5. Enable **Require status checks to pass before merging** and select the check(s) reported by the `NeuroLens Phase 1 checks` workflow after a successful run on the branch. Select the exact check names shown in GitHub's status-check picker; do not guess names.
6. Enable **Require branches to be up to date before merging** if available.
7. Block force pushes and branch deletion.
8. Do not enable bypass permissions for routine changes. Keep any emergency bypass restricted to the repository owner and document its use.
9. Save the ruleset and reopen the branch settings to verify it is active for `neurolens-staging-preview`.

## Verification

After applying the settings:

- Re-fetch the branch metadata and confirm protection is enabled.
- Open a test pull request targeting `neurolens-staging-preview` and confirm GitHub requires the selected CI check(s).
- Confirm the branch cannot be force-pushed or deleted by ordinary contributors.
- Close the test pull request without merging if it was created only for verification.

## Safety boundary

- This procedure applies only to `neurolens-staging-preview`.
- Do not change `main`, production deployment settings, production secrets, or production data.
- Branch protection is a repository setting and cannot be truthfully marked complete merely because this document exists.
- Until GitHub confirms the ruleset is active, report branch protection as **Blocked / owner setup required**.
