# copr — COPR recipe maintenance

This repository packages [Kiri](https://gitlab.com/SeniorMatthew/kiri) (scrollable tiling for KDE Plasma) for COPR. It is a single-recipe repo.

## Structure

```text
.github/workflows/check-upstream.yml   # Scheduled + manual upstream release checker
.skills/copr-recipe-maintenance/       # Agent skill for this repo
.skills/copr-recipe-offline-testing/   # Offline testing: temp copies, workflow sim, distrobox/mock
recipes/kiri/
  kiri.spec                            # RPM spec (%autorelease, %autochangelog)
  update.py                            # Upstream checker & spec updater (auto-generates %files/%check/BuildRequires)
sources/                               # gitignored; downloaded upstream archives for analysis only
```

## Key commands

- Check for an upstream release and update the spec:
  ```bash
  python3 recipes/kiri/update.py
  ```
  (Exits `0` with no changes when already up to date.)

- Syntax-check the updater:
  ```bash
  python3 -m py_compile recipes/kiri/update.py
  ```

- Force a CI update + rebuild (checks upstream first, builds even if already up to date):
  Use the `workflow_dispatch` `force` input on "Check upstream releases".
- Regenerate the spec for the *current* version after fixing `update.py` detectors
  (same-version runs otherwise early-return "already up to date" and never regenerate):
  dispatch with `force_update=true`, or locally `python3 recipes/kiri/update.py --force`.

## Testing locally first — agents are incentivized to do this

Agents are incentivized — expected — to test locally **before** fixing, pushing, or
dispatching CI, following `.skills/copr-recipe-offline-testing/SKILL.md`:

- Work in disposable copies under `/tmp/opencode/` (shared with distrobox) and throwaway
  git repos — never experiment in the repo tree, never run the real `copr-cli` locally.
- Climb the fidelity ladder as far as the change requires: static checks → updater dry-run
  in a temp copy → workflow-script simulation (stubbed updater/`copr-cli`, local bare remote)
  → distrobox `mock --rebuild` per **live** COPR chroot (L3b, same mock+chroots as COPR builders),
  in the one shared `test-copr` distrobox used for every package in this repo (no per-package boxes).
- State the fidelity level actually reached in the report; never claim "COPR-verified"
  below L3b/L4. If a level is unreachable, say which and why.
- CI dispatch (`force=true`) is the final proof, not the test method — the maintainer pushes,
  then the bot commits/builds.

## Rules

- Never modify `Release:` or `%changelog`/`%autochangelog` from `update.py`. Keep `%changelog` above `%autochangelog`.
- `update.py` fails closed: any error aborts with exit 1 and writes nothing.
- `sources/` is gitignored — do not commit downloaded archives.
- `origin/main` is managed by the CI bot; do not fast-forward/merge manually. Leave pushes to the maintainer.

## When a COPR build fails

1. Fetch the full builder log (not a truncated paste):
   ```bash
   curl -fsSL ".../builder-live.log.gz" | gunzip | tail -n 120
   ```
2. Inspect the upstream release `.tar.gz` members directly — do not guess file paths.
3. Match the failure:
   - `Installed (but unpackaged) file(s) found` → add to `%files`/`%check` (update.py auto-detects effect plugins from `effect-cpp/*/CMakeLists.txt`).
   - CMake `feature_summary` missing-package error → add missing `BuildRequires` (update.py auto-detects from `find_package(... COMPONENTS ...)`).
   - `File must begin with "/": *` → `%changelog` header missing above `%autochangelog`.

## Full guidance

See `.skills/copr-recipe-maintenance/SKILL.md` for the complete maintenance playbook, including the CMake-to-Fedora package mapping table and the git workflow.

## AI memory

This project uses the MCP ai-memory store (`ai-memory` server) to persist context across sessions. Use `memory_store` to save important findings (spec changes, build errors, upstream release notes) and `memory_search` / `memory_list` to retrieve them later. Store key facts such as:

- The current packaged upstream version (`1.7.1`, from GitLab `SeniorMatthew/kiri`) and its Source0/checksum
- Build fixes applied (e.g., missing `kcm_kiri.so` in `%files`, `kf6-kglobalaccel-devel`/`kf6-kxmlgui-devel` BuildRequires)
- CI `force` input behavior on `check-upstream.yml`
- Any pending issues or next steps before pushing to `origin/main`
