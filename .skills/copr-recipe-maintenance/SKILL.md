---
name: copr-recipe-maintenance
description: Use when a COPR build fails, an upstream release breaks update.py or the RPM spec, or when adding a new package recipe to this repository
---

# COPR Recipe Maintenance

## Repository Layout

```text
.github/workflows/check-upstream.yml   # Discovers recipes/*/, commits updates, submits COPR SCM builds
.skills/copr-recipe-maintenance/       # This maintenance skill
recipes/
  <name>/
    <name>.spec                        # RPM spec (uses %autorelease + %changelog / %autochangelog)
    update.py                          # Upstream release checker & spec updater
sources/                               # gitignored; downloaded upstream archives for analysis only
```

Each recipe is self-contained under `recipes/<name>/`. The workflow loops over `recipes/*/`, runs `update.py`, commits any changed `<name>.spec`, and runs `copr-cli buildscm --subdir "recipes/<name>" --spec "<name>.spec"`.

`update.py` is idempotent: it exits `0` with no changes when already on the latest upstream version. It also validates the downloaded archive *before* editing packaging metadata, and fails closed on any error.

## CI Force Build

`check-upstream.yml` supports a `workflow_dispatch` `force` boolean input (default `false`).

- `force=true`: still runs `update.py` first (so a forced run picks up and commits a new upstream release), then builds every recipe even if its spec did not change. Use this to force a rebuild when no version bump is needed.
- `force=false` (default): runs `update.py`; only recipes whose spec actually changed are built.
- `force_update=true`: passes `FORCE_UPDATE=true` to `update.py`, which bypasses its already-up-to-date early return and **regenerates** `BuildRequires:`/`%check`/`%files` for the current version. Use after fixing a detector in `update.py` (e.g. the 1.4 `kf6-ki18n-devel` miss): without it, a same-version spec is never regenerated, so detector fixes cannot be committed by CI without a version bump or a manual spec edit. Any resulting diff is committed/pushed by the bot like a version bump; `force_update` also builds even when regeneration changes nothing. Locally: `python3 update.py --force`.

When forcing with no spec diff, the commit step logs `No spec changes … building HEAD … without committing`, skips creating an empty commit, and submits the COPR SCM build from the current HEAD.

The workflow passes an optional `GITLAB_TOKEN` to `update.py`, which sends it as a `PRIVATE-TOKEN` header when set. Kiri's upstream is a public GitLab project, so anonymous calls are fine for the daily check (the old GitHub API needed `GITHUB_TOKEN` to avoid shared runner-IP 403s). Do not reintroduce skipping `update.py` to dodge the API — always run the updater first.

Before pushing any fix, test offline per `.skills/copr-recipe-offline-testing/SKILL.md` (temp-copy dry-runs, workflow simulation, distrobox/mock at COPR fidelity) and report the fidelity level reached.

## Non-Negotiable Spec & Updater Invariants

1. **Always keep `%changelog` above `%autochangelog`**:
   ```spec
   %changelog
   %autochangelog
   ```
   `%autochangelog` expands only to changelog entries, not the section header. Omitting `%changelog` leaves `rpmbuild` inside `%files` when `%autochangelog` expands, failing with `error: File must begin with "/": *`.

2. **Keep `Release: %autorelease`** and never let `update.py` modify `Release:` or `%changelog` / `%autochangelog`.

3. **Resolve spec path relative to `update.py`**:
   ```python
   SPEC = Path(__file__).resolve().parent / "<name>.spec"
   ```

4. **Use `[ \t]*$` (not `\s*$`)** in `re.MULTILINE` substitutions in `update.py` so blank lines between spec sections (`%autosetup` -> `%build`) are preserved.

## update.py Automation (Phases 1-3)

### Phase 1 — Ship everything upstream ships

When a new release adds files (new CLI tools, man pages, systemd units, effects), add them to the spec's `%install`, `%check`, and `%files`. For kiri v1.3 the source ships:

- `kiri-mode`, `kiri-update`, `niri2kiri.py` → `%{_bindir}/`
- `man/*.1` → `%{_mandir}/man1/`
- `systemd/*.service`, `*.timer` → `%{_unitdir}/`
- `package/` → `%{_datadir}/kwin/scripts/kiri/`
- `effect-cpp/shaders/*` → `%{_datadir}/kwin/shaders/`
- LICENSE → `%{_licensedir}/%{name}/LICENSE`

### Phase 2 — Auto-detect effect plugins from CMake

`update.py` scans `effect-cpp/*/CMakeLists.txt` for `kcoreaddons_add_plugin(<name> ...)` calls and regenerates `%check`/`%files` plugin entries automatically. This caught `kiri_mirror.so` in v1.3 without any manual edit. Plugin names already include their prefix (e.g. `kiri_mirror`), so emit `<name>.so` directly, not `kiri_<name>.so`.

### Phase 3 — Auto-detect BuildRequires from CMake

`update.py` parses `find_package(<PKG> COMPONENTS <comp> ...)` calls across `effect-cpp/*/CMakeLists.txt` and maps them to Fedora `-devel` packages via `COMPONENT_PACKAGE_MAP`. Known mappings:

| CMake package | Component | Fedora -devel package |
|---------------|-----------|----------------------|
| Qt6Core | — | qt6-qtbase-devel |
| Qt6Gui | — | qt6-qtbase-devel |
| Qt6Widgets | — | qt6-qtbase-devel |
| Qt6DBus | — | qt6-qttools-devel |
| Qt6Quick | — | qt6-qtdeclarative-devel |
| Qt6Qml | — | qt6-qtdeclarative-devel |
| Qt6UiTools | — | qt6-qttools-devel |
| KWin | — | kwin-devel |
| KF6 | Config | kf6-kconfig-devel |
| KF6 | ConfigWidgets | kf6-kconfigwidgets-devel |
| KF6 | CoreAddons | kf6-kcoreaddons-devel |
| KF6 | KCMUtils | kf6-kcmutils-devel |
| KF6 | GlobalAccel | kf6-kglobalaccel-devel |
| KF6 | I18n | kf6-ki18n-devel |
| KF6 | XmlGui | kf6-kxmlgui-devel |
| epoxy | — | libepoxy-devel |

Missing packages are appended to the `BuildRequires` block. Always verify against the actual COPR build log — Fedora package names can differ from Arch/NixOS hints in `install.sh`.

## Diagnosing a Broken COPR Build

1. **Fetch the full COPR build log** (user-pasted logs are often truncated before the actual error):
   ```bash
   curl -fsSL "https://download.copr.fedorainfracloud.org/results/<owner>/<project>/<chroot>/<build_id>-<pkg>/builder-live.log.gz" | gunzip | tail -n 120
   ```

2. **Inspect the upstream release archive** without guessing file paths:
   - List archive members and read `CMakeLists.txt` / `install.sh` directly from the GitHub release `.tar.gz`.
   - For `kiri`: check `effect-cpp/CMakeLists.txt` (KWin version gate), `effect-cpp/*/CMakeLists.txt` (effect plugins, `find_package` components), `package/metadata.json` (version), and `install.sh` (dependency hints).

3. **Match the failure to its cause**:
   - `Installed (but unpackaged) file(s) found` or `File not found`: update `%files` and `%check` — or let Phase 2 auto-detect plugins.
   - `Could not update ...` or `Release archive is missing required ...` in `update.py`: upstream changed archive root/asset naming or file layout; update `required` paths or regexes.
   - C++ compile / CMake failure on newer Fedora (e.g., KWin ABI bump): check `KWin_VERSION` handling in upstream `effect-cpp/CMakeLists.txt` and `BuildRequires` in `<name>.spec`. A `feature_summary(... FATAL_ON_MISSING_REQUIRED_PACKAGES)` failure means a `find_package(... COMPONENTS ...)` component is missing its `-devel` package — let Phase 3 auto-detect it.
   - `File must begin with "/": *`: `%changelog` header is missing above `%autochangelog`.

## Git Workflow

- `origin/main` is managed by the `check-upstream.yml` GitHub Actions bot. Do not fast-forward or merge bot commits manually unless reviewing them.
- Local commits should be squashed/clean before pushing. Leave the push to the maintainer.
- `sources/` is gitignored — downloaded archives are working material only, never committed.

## Adding a New Recipe

1. Create `recipes/<pkg>/<pkg>.spec` with `Release: %autorelease`, `%check`, and `%changelog\n%autochangelog`.
2. Create `recipes/<pkg>/update.py` (modeled on `recipes/kiri/update.py`) that:
   - Exits `0` with no changes when already on the latest upstream version.
   - Validates the downloaded archive before editing `<pkg>.spec`.
   - Updates only `Version:`, `Source0:`, checksum verification, `%autosetup -n ...`, `%check`, `%files`, and missing `BuildRequires`.
3. Verify `python3 -m py_compile recipes/<pkg>/update.py` and check `check-upstream.yml` discovers `recipes/<pkg>/`.
