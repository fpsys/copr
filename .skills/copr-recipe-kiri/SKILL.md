---
name: copr-recipe-kiri
description: Kiri-specific COPR recipe knowledge: version, checksums, BuildRequires, file layout, known build fixes
---

# Kiri Recipe — Specific Knowledge

This skill contains kiri-specific details for maintaining the COPR package. For general recipe creation/maintenance, see `copr-recipe-template` and `copr-recipe-maintenance`.

## Current Packaged Version

- **Version:** 1.3
- **Upstream:** https://github.com/SeniorMatt/kiri
- **Source0:** https://github.com/SeniorMatt/kiri/releases/download/v1.3/kiri_1_3.tar.gz
- **SHA-256:** 9f9214e60873b9bd29643751923b8b21cecd3bca4aced6d5b1c88d629edfd129
- **Archive root:** `kiri_1_3`

## BuildRequires (Fedora 45)

```spec
BuildRequires:  cmake
BuildRequires:  gcc-c++
BuildRequires:  extra-cmake-modules
BuildRequires:  kwin-devel >= 6.7.0
BuildRequires:  kdecoration-devel
BuildRequires:  kf6-kconfig-devel
BuildRequires:  kf6-kcoreaddons-devel
BuildRequires:  kf6-kcmutils-devel
BuildRequires:  kf6-kconfigwidgets-devel
BuildRequires:  kf6-kglobalaccel-devel
BuildRequires:  kf6-kxmlgui-devel
BuildRequires:  libepoxy-devel
BuildRequires:  libdrm-devel
BuildRequires:  qt6-qtbase-devel
BuildRequires:  qt6-qtdeclarative-devel
BuildRequires:  qt6-qttools-devel
```

`kf6-kglobalaccel-devel` and `kf6-kxmlgui-devel` are required because `effect-cpp/config/CMakeLists.txt` calls `find_package(KF6 REQUIRED COMPONENTS KCMUtils ConfigWidgets GlobalAccel XmlGui)`. Missing these causes CMake `feature_summary(... FATAL_ON_MISSING_REQUIRED_PACKAGES)` to fail.

## Packaged Files

- `kiri-mode` — `%{_bindir}/kiri-mode`
- `niri2kiri` — `%{_bindir}/niri2kiri` (from `niri2kiri.py`)
- `kiri-mode.1`, `niri2kiri.1` — `%{_mandir}/man1/`
- KWin script — `%{_datadir}/kwin/scripts/kiri/` (from `package/`)
- Shaders — `%{_datadir}/kwin/shaders/` (4 files)
- LICENSE — `%{_licensedir}/%{name}/LICENSE`
- Effect plugins (6):
  - `kiri_decorations.so`
  - `kiri_desktop_switch.so`
  - `kiri_mirror.so` (new in v1.3)
  - `kiri_motion.so`
  - `kiri_overview.so`
  - `kiri_swipe.so`
- KCM module — `%{_libdir}/qt6/plugins/kwin/effects/configs/kcm_kiri.so`

## What Is NOT Packaged

- `kiri-update` binary and its systemd units/timer — removed per user request
- `kiri-update-kwin.service`, `kiri-update-login.service`, `kiri-update.service`, `kiri-update.timer`

## Known Build Issues & Fixes

| Issue | Cause | Fix |
|-------|-------|-----|
| `Installed (but unpackaged) file(s) found: kcm_kiri.so` | KCM module installed but not in `%files` | Added to `%files` and `%check` |
| `FeatureSummary: REQUIRED package(s) are missing: KF6` | `find_package(KF6 COMPONENTS ...)` in `config/` subdirectory resets `KF6_FOUND` when components missing | Added `kf6-kglobalaccel-devel` and `kf6-kxmlgui-devel` BuildRequires |
| `File must begin with "/": *` | `%{_unitdir}` macro not defined in Copr mock buildroot | Removed all systemd unit references entirely |
| `error: File must begin with "/": %{_unitdir}/kiri-update.service` | Same as above | Removed `kiri-update.service` and related units |
| `Bad exit status (%check)` on `test -s …/configs/kcm_kiri.so` (1.4, COPR 11459912 + local mock) | 1.4 `config/CMakeLists.txt` also requires KF6 I18n; without `kf6-ki18n-devel` it warns "skipping Kiri's settings page" and never builds the KCM. Upstream finds it via a `foreach(_mod … I18n) find_package(KF6${_mod})` loop the updater originally missed | Added `kf6-ki18n-devel` BuildRequires + `KF6I18n` map entry; `update.py` now expands foreach/find_package loops |

## CI Force Build

`check-upstream.yml` supports a `workflow_dispatch` `force` boolean input. When `force=true`:
- `update.py` still runs first (authenticated via `GITHUB_TOKEN`; anonymous runner-IP calls hit the shared 60 req/hr rate limit and 403), so a forced run picks up and commits new upstream releases
- Recipes are built regardless of whether the spec changed
- If no spec diff exists, no empty commit is created; the step logs this and the COPR build submits from current HEAD
- A separate `force_update` input forces `update.py` regeneration for the *current* version (`--force` locally): needed when a detector fix (e.g. missing `kf6-ki18n-devel` for 1.4) must be regenerated into the spec without an upstream version change

## Git Workflow

- `origin/main` is managed by the CI bot (`github-actions[bot]`). Do not fast-forward or merge bot commits manually.
- Local commits should be squashed/clean before pushing. Leave the push to the maintainer.
- `sources/` is gitignored — downloaded archives are working material only.

## Verification

```bash
python3 -m py_compile recipes/kiri/update.py
python3 recipes/kiri/update.py  # should say "Kiri is already up to date (1.3)."
git diff recipes/kiri/kiri.spec
```

## Related Skills

- `.skills/copr-recipe-template/` — template for creating/updating any recipe
- `.skills/copr-recipe-maintenance/` — general maintenance, CI force-build, diagnostics
