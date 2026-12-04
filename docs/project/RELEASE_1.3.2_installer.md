# CMAT Windows installer candidate — 2026-12-03

This is a local, unpublished candidate labelled **1.3.2-installer1**. It is not
the previously published v1.3.2 artifact. Application version 1.3.2 and export
schema 3 remain unchanged. The workspace includes uncommitted development;
`BUILD_INFO.json` identifies the base commit, dirty state, actual source-file
hashes, executable hash and resolved dependencies. No release tag was changed.

## What changed

- The builder generates the icon before PyInstaller, stages both config copies,
  creates a portable ZIP, checks ZIP CRCs and writes asset checksums. Direct
  spec builds also stage config. Both entry points refuse existing bundles.
- Setup installs per-user, preserves `config.json`, updates the factory reference
  and leaves researcher-created files after uninstall. Study Runner target checks
  also run for silent installation. Silent uninstall does not show a modal notice.
- Build labels can include a suffix while Windows executable version fields
  remain numeric. Repackaging verifies and retains existing build identity.
- The install diagnostic fixes the registry GUID, bundled NLTK initialization
  order, VLC module lookup and path containment. It requires a frozen app and
  uses unique temporary probes, preserving an existing preferences file.
- The verifier refuses existing CMAT registrations/shortcuts/targets, handles
  spaces, checks every process exit, checks file hashes through reinstall and
  uninstall, verifies factory refresh, and always records an attempted run's
  failure. It also checks shortcuts and runs package diagnostics after installing.
- The shared Library scanner no longer caches membership using directory
  timestamps, which can stay unchanged across Windows file additions/removals.
  Both interfaces and the sampler use that shared discovery path. Measurement
  formulas and previously stored results were not changed.

## Build and verification

Build command (fresh output only):

```powershell
.venv/Scripts/python.exe build_installer.py --suffix=-installer1
```

Artifacts belong under `dist/release_v1.3.2-installer1/`. The same directory's
`SHA256SUMS.txt` is the asset checksum record; `CMAT/BUILD_INFO.json` is the build
identity. The setup and ZIP are created from that same bundle.

Verification evidence is under the ignored `build/exe-completion/` directory.
The first full suite reproduced the known directory-cache defect: **832 passed,
13 skipped, one failed**. The corrected discovery and packaging focused run
passed **72 tests**. The installer script compiled against a disposable stub
tree; that proves compiler acceptance, not actual installation.

After the scanner fix, the full isolated suite passed **834 tests, 13 skipped**
(absent Little Bear media); the sole warning is a spaCy/Click deprecation.
`source-pytest-final.log` retains the complete result. The final source package
diagnostic passed in `source-package-final.json`: synthetic analysis, six
readability formulas, cold VLC loading/playback, welcome/window state, root
Library/Index persistence, both hand-coding paths, zoom and render checks.
The produced analysis JSON and both coding CSVs were read back. These are source
checks, not frozen-executable or installer checks.

## Final local artifacts and qualification attempt

Built on **F-PW0AKMZQ**, 2026-12-03. Inno Setup compiled the real installer;
the builder created and CRC-checked the ZIP. Independent inspection confirmed
all **4,272 archive files** match bundle filenames/sizes, the archived executable
matches its recorded build hash, and private preferences/research folders are
absent. Asset checksums were independently recomputed. Before attempting launch,
the executable hash and all **108 source-file fingerprints** matched, and static
inspection of its embedded archive confirmed the corrected scanner and install
diagnostic. The executable has an icon group.

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| `CMAT-Setup-v1.3.2-installer1.exe` | 327557082 | `87103a8d99244832a86c579c1300b150bef1ab9dcb7215e974888ce15d4a6120` |
| `CMAT-v1.3.2-installer1-windows.zip` | 485275899 | `79449e08e7d72d188ec4fe487852b60e22300adfa8cf6b824c3df544bac6e43c` |
| `CMAT/CMAT.exe` | 29630714 | `cd7ec13944773488963513fe0f231c0941516803b02c313811312d7cb487e9c0` |

The real verifier passed its fresh-target, existing-installation, input and
build-identity checks, then failed to start CMAT.exe with **Access is denied**.
It exited 1 and retained `all_passed: false` in
`build/exe-completion/candidate-qualification/verify-release-summary.json`.
**No installation occurred.** Setup execution, installed runtime, shortcuts,
upgrade preservation, uninstall preservation and ordinary desktop use remain
unverified for this candidate. Defender also denied direct executable reads
after the blocked launch; archive verification used the already-recorded hash.
The new policy event is in `candidate-launch-block.json` beside the other logs.

Audit reports: `embedded-code-audit.json`, `bundle-audit.json`,
`archive-audit.json`; build transcript: `build-installer1-final.log`.

## Execution blocked by workstation policy

The existing CMAT executable could not launch on this workstation. Defender's
Operational log recorded event **1121**, explicitly identifying an IT-managed
Exploit Guard rule **01443614-CD74-433A-B99E-2ECDC07BFC25**. Evidence is saved in
`build/exe-completion/windows-launch-block.json`. No protection was disabled or
policy changed. Compiler success and source diagnostics do not qualify a frozen
binary, and a blocked run must not be reported as a pass.

After IT permits the candidate, or on an authorized Windows test machine, use a
disposable account with no existing CMAT install or shortcuts:

```powershell
powershell -File verify_release.ps1 -Version 1.3.2-installer1 `
  -BundleDir dist\release_v1.3.2-installer1\CMAT `
  -Setup dist\release_v1.3.2-installer1\CMAT-Setup-v1.3.2-installer1.exe `
  -InstallDir "$env:TEMP\cmat-verify-installer1" `
  -OutDir build\release_v1.3.2-installer1\qualification
```

InstallDir must not exist, and OutDir must be empty. Failed reports are retained;
use a new directory for another attempt. Record the machine and summary JSON,
then verify ordinary desktop launch, welcome dismissal, native window controls
and audible playback separately. Clean-PC testing, signing and optional first-use
transcription downloads are not established by a source diagnostic.

The published version's dependency set differs from this candidate. Unchanged
formulas alone do not establish numeric equivalence across dependencies. Before
publication, compare the synthetic artifacts with the previous qualified build
and release from the exact reviewed source according to `CONTRIBUTING.md`.
