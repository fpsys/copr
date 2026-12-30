---
name: copr-recipe-template
description: Template for creating or updating any new COPR package recipe from an upstream source archive
---

# COPR Recipe Template

Use this skill when creating a brand-new recipe directory or updating an existing recipe to a new upstream version. It covers the complete lifecycle: spec creation, update.py scaffolding, local testing, and COPR submission.

## When to Use

- Adding a brand-new package to the repository (`recipes/<pkg>/` does not exist yet)
- Bumping an existing recipe to a newer upstream release
- Creating a recipe from a downloaded source archive in `sources/`

## Recipe Directory Structure

```text
recipes/<pkg>/
  <pkg>.spec                        # RPM spec file
  update.py                         # Upstream release checker & spec updater
```

## Step 1: Create the Spec File

Create `recipes/<pkg>/<pkg>.spec` with these mandatory sections:

```spec
Name:           <pkg>
Version:        <version>
Release:        %autorelease
Summary:        <one-line summary>

License:        <spdx license>
URL:            <upstream homepage>
Source0:        <download URL>
%global _vpath_srcdir <top-level dir in archive>

BuildRequires:  <build dependencies>

Requires:       <runtime dependencies>

%description
<multi-line description>

%prep
echo '<sha256>  %{SOURCE0}' | sha256sum --check --status
%autosetup -n <top-level dir>

%build
%cmake \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX=%{_prefix}
%cmake_build

%install
%cmake_install
# ... additional install steps ...

%check
# ... verification tests ...

%files
# ... installed files ...

%changelog
%autochangelog
```

### Invariants (non-negotiable)

1. **Keep `%changelog` above `%autochangelog`** — omitting `%changelog` causes `rpmbuild` to fail with `error: File must begin with "/": *`.
2. **Keep `Release: %autorelease`** — never modify it in `update.py`.
3. **Use `[ \t]*$` (not `\s*$`)** in `re.MULTILINE` regex substitutions to preserve blank lines between spec sections.
4. **Resolve paths relative to `update.py`**: `SPEC = Path(__file__).resolve().parent / "<pkg>.spec"`.

## Step 2: Create update.py

Model `update.py` on `recipes/kiri/update.py`. It must:

1. Fetch the latest release from the upstream GitHub API (`/repos/<owner>/<repo>/releases/latest`).
2. Parse the version from the tag (strip leading `v`).
3. Exit `0` with no changes if already up to date.
4. Download the `.tar.gz` asset and compute its SHA-256.
5. Validate the archive before editing the spec (check required files exist).
6. Update only: `Version:`, `Source0:`, checksum line, `%autosetup -n ...`.
7. Fail closed on any error (exit 1, write nothing).

### Skeleton

```python
#!/usr/bin/env python3
"""Update <pkg>.spec from the latest stable upstream GitHub release."""

from __future__ import annotations

import hashlib
import io
import json
import re
import sys
import tarfile
import urllib.request
from pathlib import Path

REPOSITORY = "<owner>/<repo>"
API_URL = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"
# GitLab upstreams differ: GET https://gitlab.com/api/v4/projects/<owner>%2F<repo>/releases
# and take the tarball from assets.links[] (link_type=package, direct_asset_url),
# not assets[]/browser_download_url. See recipes/kiri/update.py for a worked example.
SPEC = Path(__file__).resolve().parent / "<pkg>.spec"

# ... (fetch_json, download, replace_once helpers) ...

def main() -> int:
    release = fetch_json(API_URL)
    tag = release.get("tag_name", "")
    version = tag.removeprefix("v")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", version):
        raise RuntimeError(f"Unsupported release tag: {tag!r}")

    content = SPEC.read_text(encoding="utf-8")
    current_match = re.search(r"^Version:\s*(\S+)\s*$", content, re.MULTILINE)
    current_version = current_match.group(1)
    if version == current_version:
        print(f"<pkg> is already up to date ({version}).")
        return 0

    # ... download archive, compute digest, validate required files ...

    content = replace_once(r"^Version:\s*\S+[ \t]*$", f"Version:        {version}", content, "Version")
    content = replace_once(r"^Source0:\s*\S+[ \t]*$", f"Source0:        {archive_url}", content, "Source0")
    content = replace_once(
        r"^echo '[0-9a-f]{64}  %\{SOURCE0\}' \| sha256sum --check --status$",
        f"echo '{digest}  %{{SOURCE0}}' | sha256sum --check --status",
        content, "Source0 checksum",
    )
    content = replace_once(
        r"^%autosetup -n \S+[ \t]*$", f"%autosetup -n {root}", content, "autosetup directory",
    )

    SPEC.write_text(content, encoding="utf-8")
    print(f"Updated <pkg> spec: {current_version} -> {version}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
```

## Step 3: Test Locally

```bash
# Syntax-check the updater
python3 -m py_compile recipes/<pkg>/update.py

# Run the updater (should say "already up to date" if version matches)
python3 recipes/<pkg>/update.py

# Review the diff
git diff recipes/<pkg>/<pkg>.spec
```

## Step 4: Submit to COPR

The `.github/workflows/check-upstream.yml` workflow automatically:
1. Loops over `recipes/*/`
2. Runs each `update.py`
3. Commits changed specs
4. Submits `copr-cli buildscm --subdir "recipes/<pkg>" --spec "<pkg>.spec"`

For manual submission:

```bash
copr-cli buildscm \
  --clone-url "https://github.com/<owner>/<repo>.git" \
  --commit <sha> \
  --subdir "recipes/<pkg>" \
  --spec "<pkg>.spec" \
  --background \
  <chroots...> \
  <COPR_PROJECT>
```

Requires `COPR_CONFIG` secret and `COPR_PROJECT` variable set in GitHub.

## Step 5: Verify the Build

Fetch the full builder log (not truncated pastes):

```bash
curl -fsSL "https://download.copr.fedorainfracloud.org/results/<owner>/<project>/<chroot>/<build_id>-<pkg>/builder-live.log.gz" | gunzip | tail -n 120
```

Match failures to causes:
- `Installed (but unpackaged) file(s) found` → add missing files to `%files`/`%check`
- `File not found` → a listed `%files` entry was not produced by the build
- CMake `feature_summary` missing-package error → add missing `BuildRequires`
- `File must begin with "/": *` → `%changelog` header missing above `%autochangelog`

## Related Skills

- `.skills/copr-recipe-maintenance/` — general maintenance, diagnostics, and CI force-build
- `.skills/copr-recipe-kiri/` — kiri-specific details (version, checksums, known fixes)
