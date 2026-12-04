# CMAT — Stack

Facts that matter to maintaining the project. **Do not substitute a dependency
without asking** — several were chosen for a reason recorded in
`DECISIONS.md`.

---

## Runtime

| | |
|---|---|
| Language | **Python 3.11+** (developed and tested on 3.13) |
| Platform | **Windows** — this is a Windows desktop application, not cross-platform-first |
| Distribution | PyInstaller one-folder bundle (`build/`, `dist/`), published two ways: `CMAT-Setup-v<X>.exe` (per-user installer, `cmat-setup.iss` + `build_installer.py`) and `CMAT-v<X>-windows.zip` (the same bundle, no installer). FFmpeg is **bundled inside** `_internal/`, not shipped separately |

Windows is a product constraint, not an accident: file dialogs, keyboard
conventions, window management, DPI and accessibility all follow the platform.
Nothing may trade a Windows behaviour for a visual effect.

## Analysis

| Purpose | Choice | Notes |
|---|---|---|
| Cut / scene detection | **PySceneDetect** | `ContentDetector` / `AdaptiveDetector` |
| Cut detection (optional) | **TransNetV2** | finds ~5–7% more transitions — see the corpus warning below |
| Frame analysis | **OpenCV** + **NumPy** | one shared frame pass for colour, motion, flashing |
| Audio | **FFmpeg** | bundled as `_internal/ffmpeg.exe`; `build.spec` fails the build if it was not staged. `analyzer/ffmpeg_path.py` falls back to PATH only when the bundle has none — the silent case the assertion closes |
| Aggregation / export | **pandas** | |
| Speech (optional) | **faster-whisper** | only runs when no caption file is found |
| Language metrics | **spaCy**, **wordfreq** | **English only** |

**Detectors are not interchangeable within one corpus.** A half-migrated index
makes pacing incomparable across shows — migrate all or none.

## Interface

| Purpose | Choice | Notes |
|---|---|---|
| GUI (Windows executable) | **PySide6** (Qt 6) | `cmat_qt.py` and `ui/`, packaged by `build.spec` |
| GUI (classic source front-end) | **Tkinter** | `gui*.py`, maintained alongside the Qt front-end |
| Charts | **matplotlib** | `FigureCanvasQTAgg`; imported lazily — it costs ~1s to load |
| Video playback | **python-vlc** + **VLC** | hand coding only; 64-bit VLC required to match the interpreter |
| YouTube metadata | **yt-dlp** (subprocess) | sampler only; optional, listing only — never downloads a video |

**No web frameworks.**

### Why VLC and not QMediaPlayer

Coding means naming the moment something happens. On Windows `QMediaPlayer`
goes through Media Foundation, where a seek lands on the nearest keyframe
rather than the frame asked for — a coder would record the wrong timestamp
with no way to tell. libvlc decodes and steps frames itself.

VLC is a real external dependency. `ui/player.available()` reports its absence
and the Human coding tab disables itself with the reason, rather than opening
a black rectangle.

### yt-dlp is shelled out to, not imported

`analyzer/youtube_fetch.py` calls the `yt-dlp` executable as a subprocess
(`--flat-playlist --print`) rather than depending on the `yt-dlp` Python
package — the same reasoning as calling `ffprobe`/`ffmpeg` as executables
elsewhere in this project rather than binding to their libraries. It only
lists a channel or playlist's videos (title, upload date, duration, channel,
playlist); it never downloads one. `available()` reports the executable's
absence the same way `ui/player.available()` does for VLC, so a missing
install disables the Fetch button with a reason rather than failing mid-run.

## Qt facts that are not guessable

Recorded because each cost real time. Fuller notes in `LEARNINGS.md` and
`ui/DESIGN.md` §0.4.

- **Qt Style Sheets are not CSS.** Different selector language; no flexbox or
  grid, no `box-shadow`, `text-shadow`, `inset`, `line-height`, or structural
  pseudo-classes. Widget chrome must be translated, never pasted.
- **QSS selectors do not match up an inheritance chain.** A rule for
  `QTreeWidget` does not apply to a `QTreeView`.
- **Stylesheet `px` are device-independent** and scale with the display's
  device-pixel ratio. This reverses the Tk rule, where a pixel was physical —
  which is why `FONT_PT` still exists and is marked Tk-only.
- **`QTextDocument` overrides `h1`–`h6` sizes** with its own font-size
  adjustment, which survives the stylesheet. Use classed paragraphs.
- **A bare `QWidget` ignores a stylesheet background** unless
  `WA_StyledBackground` is set. `QFrame` does not need it.
- **`transparent` is not a valid gradient stop** — Qt substitutes white.
- Qt 6 is per-monitor DPI aware by default. **Do not add `ctypes` DPI calls.**

## Layout of dependencies

`requirements.txt` is the source of truth for versions. Optional dependencies
are registered in `analyzer/optional_tools.py` so a missing one degrades to a
clear message rather than a traceback.
