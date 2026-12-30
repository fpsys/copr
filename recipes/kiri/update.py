#!/usr/bin/env python3
"""Update kiri.spec from the latest stable Kiri GitLab release.

Pass --force (or set FORCE_UPDATE=true, as CI's force_update input does)
to regenerate BuildRequires/%check/%files even when the packaged version
already matches upstream — needed after fixing a detector in this script.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import sys
import tarfile
import urllib.parse
import urllib.request
from pathlib import Path

REPOSITORY = "SeniorMatthew/kiri"
# GitLab project path must be URL-encoded (%2F) for the API v4 endpoints.
PROJECT_ID = urllib.parse.quote(REPOSITORY, safe="")
RELEASES_URL = (
    f"https://gitlab.com/api/v4/projects/{PROJECT_ID}/releases"
    "?order_by=released_at&sort=desc&per_page=20"
)
SPEC = Path(__file__).resolve().parent / "kiri.spec"

# ---------------------------------------------------------------------------
# Static packaging entries (always present regardless of upstream changes)
# ---------------------------------------------------------------------------

STATIC_CHECK_TESTS = [
    "test -s %{buildroot}%{_datadir}/kwin/scripts/kiri/metadata.json",
    "test -x %{buildroot}%{_bindir}/kiri-mode",
    "test -x %{buildroot}%{_bindir}/niri2kiri",
    # Manually added to the spec after a missing-kcm_kiri.so build failure;
    # without it here, %check regeneration silently dropped the test.
    "test -s %{buildroot}%{_libdir}/qt6/plugins/kwin/effects/configs/kcm_kiri.so",
]

STATIC_FILES = [
    "%{_bindir}/kiri-mode",
    "%{_bindir}/niri2kiri",
    "%{_datadir}/applications/kiri-mode.desktop",
    "%{_datadir}/kwin/scripts/kiri/",
    "%{_datadir}/kwin/shaders/kiri_corners_core.frag",
    "%{_datadir}/kwin/shaders/kiri_ring_core.frag",
    "%{_datadir}/kwin/shaders/kiri_ring_core.vert",
    "%{_datadir}/kwin/shaders/kiri_shadow_core.frag",
    "%{_mandir}/man1/kiri-mode.1*",
    "%{_mandir}/man1/niri2kiri.1*",
    "%{_licensedir}/%{name}/LICENSE",
    "%{_libdir}/qt6/plugins/kwin/effects/configs/kcm_kiri.so",
]

# Mapping from CMake find_package component to Fedora -devel package name,
# used when the default prefix-based mapping is incorrect.
COMPONENT_PACKAGE_MAP = {
    # Qt6 components → Fedora -devel packages
    "Qt6Core": "qt6-qtbase-devel",
    "Qt6Gui": "qt6-qtbase-devel",
    "Qt6Widgets": "qt6-qtbase-devel",
    "Qt6DBus": "qt6-qttools-devel",
    "Qt6Quick": "qt6-qtdeclarative-devel",
    "Qt6Qml": "qt6-qtdeclarative-devel",
    "Qt6UiTools": "qt6-qttools-devel",
    # KWin
    "KWin": "kwin-devel",
    # KF6 components → Fedora -devel packages
    "KF6Config": "kf6-kconfig-devel",
    "KF6ConfigWidgets": "kf6-kconfigwidgets-devel",
    "KF6CoreAddons": "kf6-kcoreaddons-devel",
    "KF6KCMUtils": "kf6-kcmutils-devel",
    "KF6GlobalAccel": "kf6-kglobalaccel-devel",
    "KF6I18n": "kf6-ki18n-devel",
    "KF6XmlGui": "kf6-kxmlgui-devel",
}

# BuildRequires that are always needed regardless of CMake contents.
BASE_BUILD_REQUIRES = [
    "cmake",
    "gcc-c++",
    "extra-cmake-modules",
]


def force_regenerate() -> bool:
    """Regenerate spec sections even when the version already matches.

    Without this, fixing a detector in this script (e.g. a missing
    BuildRequires mapping) could never fix the *current* packaged
    version: the already-up-to-date early return in main() runs before
    any regeneration. Enabled via --force or FORCE_UPDATE (CI's
    force_update workflow input).
    """
    unknown = set(sys.argv[1:]) - {"--force"}
    if unknown:
        raise RuntimeError(f"Unknown arguments: {sorted(unknown)!r} (expected only --force)")
    if "--force" in sys.argv[1:]:
        return True
    return os.environ.get("FORCE_UPDATE", "").strip().lower() in ("1", "true", "yes")


def fetch_json(url: str):
    headers = {
        "Accept": "application/json",
        "User-Agent": "kiri-copr-release-check",
    }
    # The upstream project is public, so anonymous API calls work for the
    # daily check. GITLAB_TOKEN is optional: set it (read_api scope) only
    # if anonymous rate limits ever bite; never required.
    token = os.environ.get("GITLAB_TOKEN")
    if token:
        headers["PRIVATE-TOKEN"] = token
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def latest_release(releases: object) -> dict:
    """Pick the newest non-upcoming release from a GitLab releases list."""
    if not isinstance(releases, list) or not releases:
        raise RuntimeError("GitLab releases endpoint returned no releases")
    stable = [r for r in releases if isinstance(r, dict) and not r.get("upcoming_release")]
    if not stable:
        raise RuntimeError("GitLab releases endpoint returned no stable release")
    # Do not trust list order alone: sort by released_at (ISO-8601, lexical
    # order matches chronological order for GitLab's UTC timestamps).
    stable.sort(key=lambda r: str(r.get("released_at") or ""), reverse=True)
    return stable[0]


def download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "kiri-copr-release-check"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def replace_once(pattern: str, replacement: str, content: str, description: str) -> str:
    updated, count = re.subn(pattern, replacement, content, count=1, flags=re.MULTILINE)
    if count != 1:
        raise RuntimeError(f"Could not update {description}: expected exactly one match")
    return updated


def parse_plugins(tar: tarfile.TarFile, root: str) -> list[str]:
    """Scan effect-cpp/*/CMakeLists.txt for kcoreaddons_add_plugin(<name> ...)."""
    plugins: list[str] = []
    pattern = re.compile(r"kcoreaddons_add_plugin\(([A-Za-z_][A-Za-z0-9_]*)")
    for member in tar.getmembers():
        name = member.name
        if not name.startswith(f"{root}/effect-cpp/"):
            continue
        if not name.endswith("CMakeLists.txt"):
            continue
        f = tar.extractfile(member)
        if f is None:
            continue
        text = f.read().decode("utf-8", errors="replace")
        for match in pattern.finditer(text):
            plugins.append(match.group(1))
    return sorted(set(plugins))


def plugin_so_files(plugins: list[str]) -> list[str]:
    """Convert plugin names to effect .so file paths for %files."""
    return [
        f"%{{_libdir}}/qt6/plugins/kwin/effects/plugins/{p}.so" for p in plugins
    ]


def plugin_check_tests(plugins: list[str]) -> list[str]:
    """Convert plugin names to %check test lines."""
    return [
        f"test -s %{{buildroot}}%{{_libdir}}/qt6/plugins/kwin/effects/plugins/{p}.so"
        for p in plugins
    ]


def parse_build_requires(tar: tarfile.TarFile, root: str) -> list[str]:
    """Scan CMakeLists.txt for find_package(...) and derive -devel packages."""
    packages: set[str] = set()
    for member in tar.getmembers():
        name = member.name
        if not name.startswith(f"{root}/effect-cpp/"):
            continue
        if not name.endswith("CMakeLists.txt"):
            continue
        f = tar.extractfile(member)
        if f is None:
            continue
        text = f.read().decode("utf-8", errors="replace")
        # Upstream's config/CMakeLists.txt finds KF6 modules in a loop:
        #   foreach(_mod KCMUtils ... I18n) find_package(KF6${_mod} QUIET)
        # Expand that pattern so every module maps to its -devel package
        # (missing KF6I18n in 1.4 silently skipped building kcm_kiri.so).
        for foreach_match in re.finditer(
            r"foreach\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)\s+([^)]*)\)", text
        ):
            var = foreach_match.group(1)
            items = foreach_match.group(2).split()
            for pkg_match in re.finditer(
                r"find_package\s*\(\s*([A-Za-z0-9_]*)\$\{" + re.escape(var) + r"\}",
                text,
            ):
                prefix = pkg_match.group(1)
                for item in items:
                    mapped = COMPONENT_PACKAGE_MAP.get(f"{prefix}{item}")
                    if mapped:
                        packages.add(mapped)
        # find_package(...) calls do not contain nested parens in practice.
        for match in re.finditer(r"find_package\s*\(([^)]*)\)", text):
            args = match.group(1).split()
            if not args:
                continue
            pkg_name = args[0]
            if "COMPONENTS" in args:
                comp_idx = args.index("COMPONENTS")
                components = args[comp_idx + 1 :]
                for comp in components:
                    mapped = component_to_package(pkg_name, comp)
                    if mapped:
                        packages.add(mapped)
            else:
                mapped = component_to_package(pkg_name, None)
                if mapped:
                    packages.add(mapped)
    return sorted(packages)


def component_to_package(cmake_pkg: str, component: str | None) -> str | None:
    """Map a CMake find_package component to a Fedora -devel package name."""
    if component is not None:
        full = f"{cmake_pkg}{component}"
        return COMPONENT_PACKAGE_MAP.get(full)
    else:
        # Simple find_package(<pkg>) with no COMPONENTS list.
        if cmake_pkg == "epoxy":
            return "libepoxy-devel"
        return None


def add_build_requires(content: str, new_packages: list[str]) -> str:
    """Add missing -devel BuildRequires after the existing BuildRequires block."""
    existing: set[str] = set()
    for line in content.splitlines():
        m = re.match(r"^BuildRequires:\s+(\S+)", line)
        if m:
            pkg = m.group(1)
            pkg_base = re.split(r"[<>=]", pkg)[0].strip()
            existing.add(pkg_base)

    lines = content.splitlines()
    insert_idx = None
    for i, line in enumerate(lines):
        if re.match(r"^BuildRequires:\s", line):
            insert_idx = i

    if insert_idx is None:
        raise RuntimeError("No BuildRequires block found in spec")

    to_add: list[str] = []
    for pkg in new_packages:
        pkg_base = re.split(r"[<>=]", pkg)[0].strip()
        if pkg_base not in existing:
            to_add.append(pkg)
            existing.add(pkg_base)

    if to_add:
        new_lines = [f"BuildRequires:  {pkg}" for pkg in to_add]
        lines = lines[: insert_idx + 1] + new_lines + lines[insert_idx + 1:]
        content = "\n".join(lines)
        if not content.endswith("\n"):
            content += "\n"

    return content


def regenerate_check_section(content: str, plugin_tests: list[str]) -> str:
    """Regenerate the %check section with static + plugin tests."""
    all_tests = STATIC_CHECK_TESTS + plugin_tests
    check_body = "\n".join(all_tests)
    new_section = (
        "%check\n# Ensure the complete native plugin set and KWin script were staged.\n"
        + check_body
        + "\n"
    )

    pattern = re.compile(r"%check.*?\n(?=%files)", re.DOTALL)
    content, count = pattern.subn(new_section + "\n", content, count=1)
    if count != 1:
        raise RuntimeError("Could not regenerate %check section: expected exactly one match")
    return content


def regenerate_files_section(content: str, plugin_files: list[str]) -> str:
    """Regenerate the %files section with static + plugin files."""
    all_files = STATIC_FILES + plugin_files
    files_body = "\n".join(all_files)
    new_section = "%files\n" + files_body + "\n"

    pattern = re.compile(r"%files.*?\n(?=%changelog)", re.DOTALL)
    content, count = pattern.subn(new_section + "\n", content, count=1)
    if count != 1:
        raise RuntimeError("Could not regenerate %files section: expected exactly one match")
    return content


def main() -> int:
    release = latest_release(fetch_json(RELEASES_URL))
    tag = release.get("tag_name", "")
    version = tag.removeprefix("v")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", version):
        raise RuntimeError(f"Unsupported release tag: {tag!r}")

    content = SPEC.read_text(encoding="utf-8")
    current_match = re.search(r"^Version:\s*(\S+)\s*$", content, re.MULTILINE)
    if not current_match:
        raise RuntimeError("Version field not found in kiri.spec")
    current_version = current_match.group(1)
    forced = force_regenerate()
    if version == current_version and not forced:
        print(f"Kiri is already up to date ({version}). Pass --force to regenerate the spec anyway.")
        return 0
    if version == current_version:
        print(f"Kiri {version} is current, but regeneration was forced: rebuilding spec sections.")

    # GitLab exposes release files under assets.links (name/url/
    # direct_asset_url/link_type). The tarball is the link_type=package
    # entry; do NOT use assets.sources (GitLab auto-archives with a
    # different layout). The .tar.gz.sha256 link is a checksum (other).
    links = (release.get("assets") or {}).get("links") or []
    tar_links = [link for link in links if str(link.get("name", "")).endswith(".tar.gz")]
    package_links = [link for link in tar_links if link.get("link_type") == "package"]
    assets = package_links or tar_links
    if len(assets) != 1:
        names = [asset.get("name") for asset in assets]
        raise RuntimeError(f"Expected exactly one .tar.gz release asset; found {names!r}")

    asset = assets[0]
    archive_url = asset.get("direct_asset_url") or asset.get("url")
    if not archive_url:
        raise RuntimeError("Release archive has no direct_asset_url or url")
    archive = download(archive_url)
    digest = hashlib.sha256(archive).hexdigest()

    # Fail closed unless the downloaded archive matches the checksum
    # published with the release (upstream does the same in kiri-update).
    sha_links = [
        link for link in links if str(link.get("name", "")).endswith(".tar.gz.sha256")
    ]
    if len(sha_links) != 1:
        names = [link.get("name") for link in sha_links]
        raise RuntimeError(f"Expected exactly one .tar.gz.sha256 link; found {names!r}")
    sha_url = sha_links[0].get("direct_asset_url") or sha_links[0].get("url")
    if not sha_url:
        raise RuntimeError("Checksum link has no direct_asset_url or url")
    fields = download(sha_url).decode("utf-8", errors="strict").split()
    if not fields or not re.fullmatch(r"[0-9a-f]{64}", fields[0]):
        raise RuntimeError("Published .sha256 file has no leading SHA-256 digest")
    if fields[0] != digest:
        raise RuntimeError(
            f"Archive SHA-256 {digest} does not match published checksum {fields[0]}"
        )

    # Validate and parse the archive.
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        members = tar.getmembers()
        roots = {member.name.split("/", 1)[0] for member in members if member.name}
        if len(roots) != 1:
            raise RuntimeError(f"Expected one top-level archive directory; found {sorted(roots)!r}")
        root = next(iter(roots))
        required = {
            f"{root}/effect-cpp/CMakeLists.txt",
            f"{root}/package/metadata.json",
            f"{root}/kiri-mode",
        }
        present = {member.name for member in members}
        missing = required - present
        if missing:
            raise RuntimeError(f"Release archive is missing required Kiri files: {sorted(missing)!r}")

        # Phase 2: detect effect plugins from CMake.
        plugins = parse_plugins(tar, root)
        plugin_files = plugin_so_files(plugins)
        plugin_tests = plugin_check_tests(plugins)

        # Phase 3: detect BuildRequires from CMake.
        cmake_build_requires = parse_build_requires(tar, root)

    # Update spec: Version, Source0, checksum, autosetup.
    content = replace_once(r"^Version:\s*\S+[ \t]*$", f"Version:        {version}", content, "Version")
    content = replace_once(r"^Source0:\s*\S+[ \t]*$", f"Source0:        {archive_url}", content, "Source0")
    # Source1 is the full-tree GitLab archive at the same tag, carried in
    # the SRPM for archival/recovery only (never unpacked by the build).
    full_archive_url = f"https://gitlab.com/{REPOSITORY}/-/archive/{tag}/kiri-{tag}.tar.gz"
    content = replace_once(
        r"^Source1:\s*\S+[ \t]*$", f"Source1:        {full_archive_url}", content, "Source1"
    )
    content = replace_once(
        r"^echo '[0-9a-f]{64}  %\{SOURCE0\}' \| sha256sum --check --status$",
        f"echo '{digest}  %{{SOURCE0}}' | sha256sum --check --status",
        content,
        "Source0 checksum",
    )
    content = replace_once(
        r"^%autosetup -n \S+[ \t]*$", f"%autosetup -n {root}", content, "autosetup directory"
    )

    # Phase 3: add missing BuildRequires detected from CMake.
    content = add_build_requires(content, cmake_build_requires)

    # Phase 2: regenerate %check and %files sections.
    content = regenerate_check_section(content, plugin_tests)
    content = regenerate_files_section(content, plugin_files)

    SPEC.write_text(content, encoding="utf-8")
    if version == current_version:
        print(f"Regenerated Kiri spec for {version} (forced; no version change)")
    else:
        print(f"Updated Kiri spec: {current_version} -> {version}")
    print(f"Release asset: {asset['name']}")
    print(f"SHA-256: {digest}")
    print(f"Archive root: {root}")
    print(f"Detected plugins: {plugins}")
    print(f"Detected BuildRequires: {cmake_build_requires}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:  # fail closed; never commit an unverified spec update
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
