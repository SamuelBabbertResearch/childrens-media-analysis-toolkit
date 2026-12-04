# Update history

## Packaging — Windows installer, 2026-12-03

Local installer development after v1.3.2 publication; not a published release.
Measurement code, export schema (3) and hand-coding CSV formats are unchanged.
Dependency versions differ from the published build and must be considered when
comparing results. The candidate is labelled `1.3.2-installer1`.

- `CMAT-Setup-v1.3.2-installer1.exe` is built to install for the signed-in user
  without asking for an administrator password, creates a Start Menu entry and an
  optional desktop shortcut, and appears in Apps & features with an uninstaller.
  The new candidate ZIP contains the same application as the new setup;
  the previously published v1.3.2 ZIP is unchanged.
- Installs to the per-user Programs folder because the application writes its own
  settings next to itself: preferences, `validation\` hand coding, and any recipe,
  construct or pipeline saved while no media library was open. Those writes need a
  writable folder, and one of them fails silently.
- A newer release no longer overwrites `config.json`. Your weights, ranges and
  presets survive an upgrade, and each release also installs the defaults it
  shipped with as `config.factory.json`, so a weight that changed is diffable.
- Uninstalling leaves those files in place and tells you the path.
- `config.json` is now placed beside the executable by the build itself rather
  than by a manual copy step, which decides where the files above are written.
- The build stops if FFmpeg or the CMU pronunciation dictionary was not staged,
  instead of shipping a bundle that measures with whatever is on PATH, or reporting
  readability as a failed episode.
- Two opt-in diagnostics ship inside the executable: `--check-package` (unchanged)
  and the new `--check-install`, which qualifies an installed layout.
  `verify_release.ps1` runs both, then an upgrade and an uninstall, on the machine
  that will use the build.
- The application no longer reports a git commit when running from an installed
  build. It previously could, if the install folder happened to sit inside a
  repository, and that commit did not build the executable.
- Packaging now generates the icon before compiling, preserves existing build
  outputs, creates and CRC-checks the ZIP, and records source/executable hashes.
  Verification refuses existing installations, checks content preservation and
  factory-default refresh, quotes paths with spaces and records failures.
- Library discovery now sees additions/removals even when Windows directory
  timestamps do not change. The shared scanner serves both desktop interfaces.

[Build, verify and what remains unproven](docs/project/RELEASE_1.3.2_installer.md)

## v1.3.2 — Direct hand coding and Windows workflow fixes, 2026-10-26

- Adds explicit Hand Code Cuts and Hand Code Fantastical Events choices with separate task controls and compatible CSV sheets.
- Routes each hand-coding pipeline stage to the correct mode; keeps detector comparison separate.
- Finds videos directly inside the library root and backfills Index from saved results on opening a root and after measurement.
- Uses native Windows title bars and window controls across main and dialog entry points.
- Restores compact styling, retains useful diagram zoom and title wrapping, and fits long path and workflow labels.
- Preserves bundled VLC loading and automated measurement formulas; export schema remains 3.

[Windows release and assets](https://github.com/SamuelBabbertResearch/childrens-media-analysis-toolkit/releases/tag/v1.3.2)
· [Build and verification notes](docs/project/RELEASE_1.3.2.md)

## v1.3.1 — Windows VLC startup fix and interface update, 2026-10-23

- Fixes Windows startup loading of bundled VLC: configure `_internal/vlc` before importing python-vlc from the availability probe or player constructor. No separate VLC installation is required.
- Checks cold VLC discovery and the actual loaded bundled DLL before other package diagnostics.
- Integrates Dr. Liu's commits `3f7903a` and `6221971`: larger text and controls,
  a refreshed shared theme, coordinated chart colors, and larger Constructs cards.
- Adds labelled Constructs zoom controls with a percentage display and reset.
- Wraps long Constructs titles and measurement units to keep them fully visible.
- Preserves the v1.3.0 chart layouts, unique episode labels, clip tools, and
  packaging resource fixes. Analysis calculations and export schema are unchanged.
- Extends the packaged diagnostic to exercise the Constructs zoom buttons.

[Windows release and assets](https://github.com/SamuelBabbertResearch/childrens-media-analysis-toolkit/releases/tag/v1.3.1)
· [Build and verification notes](docs/project/RELEASE_1.3.1.md)

## v1.3.0 — Windows release, 2026-09-18

- Packages the integrated September update described below as a 64-bit Windows
  application, including FFmpeg, VLC, the English model, and CMU dictionary.
- Fixes missing bundled `textstat` word lists required by Spache/Dale-Chall
  readability formulas.
- Adds an opt-in `--check-package report.json` diagnostic that exercises the
  installed bundle with synthetic media and writes a machine-readable report.
- Includes user-editable `config.json`, update notes, build identity, and a
  SHA-256 checksum for the downloadable ZIP.

[Windows release and assets](https://github.com/SamuelBabbertResearch/childrens-media-analysis-toolkit/releases/tag/v1.3.0)
· [Build and verification notes](docs/project/RELEASE_1.3.0.md)

## 2026-09-17 — integrated source update

This update combines Dr. Liu's September 16–17 changes with the local chart,
clip-tool, documentation, and public Index improvements. The application
source reports version **1.3.0** and export schema **3**. This is a source
update on `codex/integrate-liu-september-updates`, not a new Windows release.

### Measurements and reproducibility

- Separate hard-cut measures from broader transition measures when choosing
  detector methods.
- Tie validation claims to the exact detector configuration graded.
- Clean non-speech caption cues and merge overlapping timed-text intervals;
  report words per timed-text minute alongside timed-text density.
- Export source, requested, and effective frame-sampling rates and intervals.
- Retain the final partial audio window and identify audiovisual versus
  visual-only Formal-Feature Composite inputs.
- Use more precise measurement labels and exploratory language-output status;
  allow lexical norm tables to be independently optional.

### Performance and charts

- Defer heavy analysis imports, reuse result-cache reads and folder scans,
  combine frame-analysis passes, and remove redundant audio probing.
- Render chart bars in collections while keeping distinct numeric positions
  and unique episode labels, including duplicate titles.
- Keep horizontal FFC charts for sets above ten episodes and improve spacing
  for episode labels and validation notes.

### Clip tools, documentation, and public Index code

- Add a candidate feature map and a browser-based matched-pair hard-cut marker
  with timestamp coding and CSV export.
- Preserve adult-perception study documentation updates, research prompts,
  and the demonstration-figure script.
- Move ten project documents into `docs/project/`, retain both development
  histories, and align the agent rulebooks with the updated methods and paths.
- Preserve the September 7 public Index terminology, show-key consistency,
  build fixes, and withholding of composites that cannot be re-derived. This
  source push does not republish the separate Index website.

### Verification and limits

The integrated source passed **804 tests**, with **13 skipped** because the
isolated test copy lacked the required Little Bear media. Rendered Qt charts
and Clip Finder were visually checked with synthetic data. No packaged-release
or real-media playback qualification was performed for this integration.
The FFC remains an unvalidated researcher-configured index.

### Downloads

- [Download this integration branch as source ZIP](https://github.com/SamuelBabbertResearch/childrens-media-analysis-toolkit/archive/refs/heads/codex/integrate-liu-september-updates.zip).
  This follows the branch as it changes and requires the source installation
  described in the README.
- [Download the tested merge as a fixed source snapshot](https://github.com/SamuelBabbertResearch/childrens-media-analysis-toolkit/archive/fe041e3234b6dfb6726818260d7d95cf8f396dd0.zip).
  This identifies the tested code exactly; subsequent download documentation
  is not part of that snapshot.
- [Existing Windows package: v1.2.1](https://github.com/SamuelBabbertResearch/childrens-media-analysis-toolkit/releases/tag/v1.2.1).
  It does **not** contain these September 16–17 changes. The newer `v1.2.2`
  DOI-linkage release has no attached Windows package as of this update.

See the [integration record](docs/project/INTEGRATION_2026-09-17.md) for the
checkpoint, merge decisions, and detailed verification.
