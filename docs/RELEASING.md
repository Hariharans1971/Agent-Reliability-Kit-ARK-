# Release checklist

Use this checklist before creating a public GitHub release or publishing the action to the GitHub Marketplace.

## Automated gate

1. Confirm the release is intended to be `v0.1.0` and package metadata in `pyproject.toml` reports `0.1.0`.
2. Review current open issues and the explicit limitations in `docs/ARCHITECTURE.md`.
3. Verify CI is green on the exact `main` commit being released: Ruff, Python 3.10/3.11/3.12 tests, CLI smoke tests, expected policy-rejection tests, composite-action smoke tests, and wheel build/install.
4. For v0.1.0, updating `docs/releases/v0.1.0.md` on `main` starts the alpha release workflow automatically. It re-runs verification, builds the source distribution and wheel, creates `SHA256SUMS`, and creates a **draft pre-release** with the assets attached. For a future version, update `pyproject.toml`, the matching release-notes file, and run **Actions → Release → Run workflow** on `main` with the matching version.
5. Open the generated `v0.1.0` draft release under Releases → Drafts (note: the earlier draft URL `untagged-3a4207a8b1f2855de01c` points to an older commit and should be replaced after merging new changes to `main`). Inspect the tag, release notes, wheel/source assets, and checksums; download and verify them before publishing.
6. In the draft release form, select **Publish this Action to the GitHub Marketplace**, choose the primary category, keep **This is a pre-release** selected, then publish only after GitHub's metadata checks show no warnings.
7. If the workflow fails, fix the failure and rerun it. Do not bypass its checks or manually tag a different commit.

## PyPI readiness notes

- Planned distribution name: `agent-reliability-kit` (currently unclaimed on PyPI as of `2026-12-31`; note that an unrelated package uses `agent-reliability-kit` on npm).
- Verify `LICENSE` is detected by GitHub as `MIT` (not `NOASSERTION`) before publishing.
- Verify the wheel contains `ark/py.typed`, has zero mandatory runtime dependencies, and installs cleanly in a fresh virtual environment.
- Prefer PyPI Trusted Publishing (OIDC) over long-lived API tokens when ready to publish.
- Do **not** publish to PyPI until owner explicitly approves the release commit.

## GitHub Marketplace publication

1. Open the generated `v0.1.0` draft on the repository Releases page.
2. Ensure the tag and release title/notes match `docs/releases/v0.1.0.md`, and inspect all three release assets.
3. Check **Publish this Action to the GitHub Marketplace** in the draft release form.
4. If the checkbox is disabled, accept the GitHub Marketplace Developer Agreement from the owner's account first.
5. Select an accurate primary category (Continuous integration) and a useful secondary category (Developer tools, if available).
6. Keep **This is a pre-release** selected for this alpha. Publish only after GitHub shows no metadata warnings. GitHub requires two-factor authentication for publication.

Marketplace publication, the developer agreement, repository About/topics, profile pins, social-preview setting, and creating the special profile README repository are account/UI tasks. The GitHub connector cannot perform those settings directly. See `LAUNCH_CHECKLIST.md` for the remaining profile settings.

## Artifact and security rules

- Publish source and wheel distributions plus `SHA256SUMS`; do not attach trace examples that contain customer data.
- Keep synthetic examples only. Never ship credentials, production prompts, or real customer traces.
- Verify the wheel installs in a clean Python 3.10+ environment and that `ark --help` works.
- Do not claim that passing policy checks proves agent correctness or safety.
