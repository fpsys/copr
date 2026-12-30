---
name: copr-recipe-offline-testing
description: Test COPR recipes offline before fixing, pushing, or dispatching CI — temp-copy updater dry-runs under /tmp/opencode, workflow-script simulation in a throwaway git repo with a local bare remote and stubbed copr-cli, and distrobox/mock builds at COPR-builder fidelity. Use whenever changing update.py, a .spec file, or check-upstream.yml, and before claiming any fix is verified.
---

# COPR Recipe Offline Testing

Test locally **before** fixing, pushing, or dispatching CI whenever it is
feasible. Work only in disposable copies under `/tmp/opencode/` (shared
between host and distrobox — verified) and in throwaway git repos / distroboxes.
Never experiment in the real working tree, never push a simulation anywhere
but a local bare remote, and never run the real `copr-cli` locally.

Always report the **fidelity level actually reached** (below). Levels 0–2
prove logic, not packages. Only L3b or L4 prove a COPR build works.

## Fidelity ladder

| Level | Where | Proves | Does not prove |
|-------|-------|--------|----------------|
| L0 | Host, static checks | Syntax of Python/YAML/bash | Behavior |
| L1 | Host, updater dry-run in temp copy | Spec generation against the real upstream archive | CI wiring, package build |
| L2 | Host, workflow sim in temp git repo | `check-upstream.yml` logic incl. force/commit/push decisions | Package build |
| L3a | distrobox Fedora, `rpmbuild -bb` | Compile + `%files`/`%check`, roughly | Clean-chroot deps (box leakage) |
| L3b | distrobox Fedora, `mock --rebuild` per live COPR chroot | Same mock + chroots COPR uses | COPR service itself |
| L4 | Real `workflow_dispatch` (maintainer pushes first) | End-to-end CI + COPR | — (final proof, slowest) |

Choose the lowest level that covers the change. Spec/`update.py` changes that
affect generated package content need L3a minimum; "COPR build passes" needs L3b or L4.

## Setup

```bash
git status --porcelain   # record pre-existing dirty files; never touch them
WORK=/tmp/opencode/<pkg>-offline-test
mkdir -p "$WORK" && cp -r recipes/<pkg> "$WORK"/
```

Keep one stable `$WORK` path per test subject — it stays visible inside distrobox.

## L0 — Static checks (host)

```bash
python3 -m py_compile recipes/kiri/update.py
python3 - <<'PY'
import subprocess, yaml
doc = yaml.safe_load(open(".github/workflows/check-upstream.yml"))
for s in doc["jobs"]["update-and-build"]["steps"]:
    if "run" in s:
        subprocess.run(["bash", "-n"], input=s["run"], text=True, check=True)
print("YAML + bash -n OK")
PY
git diff --check
```

## L1 — Updater dry-run in a temp copy

Run the updater **only in the copy**, then diff against the repo spec:

```bash
python3 "$WORK/<pkg>/update.py"  # public GitLab upstream: no token needed
git diff --no-index recipes/<pkg>/<pkg>.spec "$WORK/<pkg>/<pkg>.spec" || true
```

Assert explicitly — a clean exit is not enough:

- `Version:`, `Source0:`, checksum line, and `%autosetup -n` moved together.
- Regenerated `%check`/`%files` did not silently drop manually maintained
  lines (this caught `kcm_kiri.so` vanishing from `%check`; compare line sets
  before/after and explain every dropped line).
- New/changed `BuildRequires:` match what `find_package(COMPONENTS …)` needs.
- Archive members the spec deliberately excludes (e.g. kiri's `kiri-update`,
  systemd units) are still excluded; new shippables are a human decision.

Also regression-test forced regeneration (the same-version blind spot: a
detector fix cannot land via CI if `update.py` early-returns "already up to
date"): in a temp copy with the version unchanged, delete one detected line
(e.g. a `BuildRequires:`), confirm a plain run leaves it missing, then run
with `--force` (and once with `FORCE_UPDATE=true`) and confirm it is restored.
On an already-correct spec, `--force` must produce a zero diff — if it
doesn't, the generator and the committed spec have drifted; fix the
generator's static lists, not the spec by hand.

For token handling, unit-test `fetch_json()` with a stubbed
`urllib.request.urlopen` that captures request headers: assert no auth
header anonymously and `PRIVATE-TOKEN: …` from `GITLAB_TOKEN` when set.
Never print, log, or commit the token itself.

## L2 — Workflow simulation in a throwaway git repo

Extract the `run:` blocks **verbatim** from the YAML (no hand-copied logic),
substitute `${{ github.event.inputs.force }}`, and execute with `bash -e`:

- Temp git repo containing `recipes/<pkg>/` with a **stub** `update.py`
  (bump variant and no-change variant), committed locally.
- Local bare remote: `git init --bare "$WORK/origin.git"` — point `origin`
  there for the commit step. Never the real GitHub remote.
- Stub `copr-cli` on `PATH`: an executable that logs `"$@"` to a file and
  exits 0. Assert `--commit` equals the sha actually pushed to the bare
  remote, plus correct `--subdir`/`--spec`/chroots. For the chroot lookup,
  either stub `curl` with canned COPR project JSON or accept the real
  read-only API call; make the choice explicit in your report.
- `GITHUB_OUTPUT` pointed at a temp file.

Run the full matrix and assert `GITHUB_OUTPUT` + bare-remote state:

| force | updater | Expect |
|-------|---------|--------|
| false | bumps spec | `changed=true`, bot commit pushed, COPR called with new sha |
| false | no change | `changed=false`, no commit, no COPR call |
| true | bumps spec | `changed=true`, bot commit pushed, COPR called with new sha |
| true | no change | `changed=true`, **no commit**, COPR called with unchanged HEAD |

Worked example (kiri force-fix): this matrix is what proved `force` had to
run the updater instead of skipping it — a copied-logic test would not have.

## L3 — distrobox builds at COPR fidelity

### Get the chroots live (never hardcode)

COPR project chroots change over time. Query them the same way the workflow does:

```bash
curl -fsSL "https://copr.fedorainfracloud.org/api_3/project?ownername=<owner>&projectname=<project>" \
  | jq -r '(.output.project // .output // . | .chroot_repos // .chroots // {}) | keys[]'
```

### Create/reuse the box

This repository builds COPRs for multiple packages, so it uses **one shared
distrobox named `test-copr`** for all recipes — do not create per-package boxes.
Reuse `test-copr` if present (`distrobox list`); create it if absent. Never
`--replace` or delete other pre-existing user boxes (e.g. `fedora`):

```bash
distrobox create --pull -i quay.io/fpsys/malachite:fedora -n test-copr   # --pull takes no value on distrobox 1.8.x; confirm namespace via `distrobox list` (fptbb/* is unauthorized)
distrobox enter test-copr -- bash -lc 'cat /etc/fedora-release; command -v dnf mock rpmbuild spectool || true'
```

Do not assume tools exist: a fresh `test-copr` box ships `dnf` only.
Install build tooling **once** (it then persists in the shared box for every recipe):

```bash
distrobox enter test-copr -- bash -lc 'sudo dnf -y install mock rpm-build rpmdevtools dnf-plugins-core'
```

Verify `$WORK` is visible inside the box before trusting paths
(`/tmp/opencode` is shared in this setup).

### Build the SRPM from the temp copy

Build it from a **git** temp copy (e.g. the L2 repo, with the tested spec
committed) so `%autorelease` sees the same history shape as CI. If `-bs`
fails on `%autorelease`, fix the git context — do not hand-edit `Release:`
in the tested copy, that silently lowers fidelity.

```bash
TOP="$WORK/rpmbuild"; mkdir -p "$TOP"/{SOURCES,SPECS,SRPMS}
cp <temp-recipe>/<pkg>.spec "$TOP/SPECS/"
distrobox enter test-copr -- bash -lc "
  spectool -g -R --define '_topdir $TOP' '$TOP/SPECS/<pkg>.spec' &&
  rpmbuild -bs --define '_topdir $TOP' '$TOP/SPECS/<pkg>.spec'"
```

### L3b (preferred): mock rebuild per chroot

Same tool COPR's builders run, same chroot definitions, clean root:

```bash
for chroot in <each live chroot>; do
  distrobox enter test-copr -- bash -lc "
    sudo mock -r $chroot --rebuild '$TOP'/SRPMS/<pkg>-*.src.rpm \
      --resultdir '$WORK/mock/$chroot'"
done
```

Read `mock/<chroot>/root.log` on failure and match it against the failure
table in `copr-recipe-maintenance` (`Installed (but unpackaged)`, missing
`-devel`, `%changelog` header, …). If mock-in-distrobox fails on
namespace/privilege errors, record that verbatim and fall back to L3a —
do not silently downgrade the claim.

### L3a (fallback): rpmbuild inside the box

```bash
distrobox enter test-copr -- bash -lc "
  dnf builddep -y '$TOP/SPECS/<pkg>.spec' &&
  rpmbuild -bb --define '_topdir $TOP' '$TOP/SPECS/<pkg>.spec'"
```

Only ever `dnf builddep` **from the spec**: any `-devel` package pre-installed
in the shared box but missing from `BuildRequires:` leaks in and masks exactly
the missing-dependency failures COPR would hit. Because `test-copr` is shared
and accumulates packages across recipes, treat L3a results there as
lower-fidelity unless the box was freshly created for the test — L3b mock
rebuilds are unaffected (clean chroot every time).

## Reporting and cleanup

Report, in this shape:

```text
Fidelity reached: L2 (workflow sim) + L3b mock fedora-45-x86_64
Temp workdir: /tmp/opencode/<pkg>-offline-test
Scenarios: force×bump matrix 4/4; mock builds: fedora-45 OK, rawhide …
Not verified: real COPR dispatch (L4 after maintainer push)
```

Clean up only what you created: `rm -rf "$WORK"`. Keep the shared `test-copr`
box for the next recipe; remove it (`distrobox rm test-copr`) only if corrupted
or the user asks.

## Guardrails

- Never run `update.py` in the repo tree for a dry test — temp copy only
  (in-repo runs belong to the real bump, reviewed as a diff).
- Never real `copr-cli buildscm`, never push simulations to real remotes.
- Tokens via env vars only; never printed, logged, or copied into `$WORK`.
- `sources/` stays gitignored-local; temp copies under `/tmp/opencode` are
  scratch — never committed.
- If a level cannot be reached (no distrobox, mock privileges, no network),
  say which level stopped you and why. An honest L1 is better than a claimed L3b.
