# copr — COPR recipe maintenance

This repository packages [Kiri](https://github.com/SeniorMatt/kiri) (scrollable tiling for KDE Plasma) for COPR. It is a single-recipe repo.

## Structure

```text
.github/workflows/check-upstream.yml   # Scheduled + manual upstream release checker
.skills/copr-recipe-maintenance/       # Agent skill for this repo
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

- The current packaged upstream version (`1.3`) and its Source0/checksum
- Build fixes applied (e.g., missing `kcm_kiri.so` in `%files`, `kf6-kglobalaccel-devel`/`kf6-kxmlgui-devel` BuildRequires)
- CI `force` input behavior on `check-upstream.yml`
- Any pending issues or next steps before pushing to `origin/main`
