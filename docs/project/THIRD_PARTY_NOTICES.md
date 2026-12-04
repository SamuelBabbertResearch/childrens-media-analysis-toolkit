# Third-party components bundled with CMAT

CMAT's own code is MIT licensed — see `LICENSE` beside this file in the
installed folder, and `analyzer/version.py` for which build produced a result.
CMAT also ships binary components written by other people. They are listed here
with the licence each one arrives under, because a researcher who redistributes
CMAT inside a lab, or who publishes a method section naming this software,
needs the same facts this page states, and GitHub's "Source code" archive does
not contain them.

This is a notice, not legal advice, and it is only complete for the build it was
shipped with. `BUILD_INFO.json` in the same folder records the exact versions.

## Copyleft components, bundled as binaries

**FFmpeg**, bundled as `_internal\ffmpeg.exe`. This build reports
`--enable-gpl --enable-version3` and is therefore GPL v2 or later, exercised
under the v3 option. Version: see `BUILD_INFO.json`.
CMAT runs it as a separate process with arguments, and reads the frames and
audio it writes; the toolkit's own code does not link against it. Source for the
build bundled here is obtainable from the FFmpeg distribution point named in
`build_installer.py`, and from https://ffmpeg.org/ in the form the GPL requires.

**VLC runtime**, bundled as `_internal\vlc\` — `libvlc.dll`, `libvlccore.dll`,
the plugins directory, and upstream's own `COPYING.txt` and `README.txt`, which
travel with them. VLC 3.0.x is GPL v2 (the bundled `COPYING.txt` is that text).
It is bundled so that the frame-accurate Human Coding player works without
asking a researcher to install a media player, which is also why a build without
64-bit VLC present is refused rather than warned about.

**Qt, through PySide6**, bundled inside `_internal\`. PySide6 is available under
LGPL v3, GPL v2, GPL v3, or a commercial licence; CMAT uses it under **LGPL v3**.
The Qt source and the licence terms are at https://www.qt.io and
https://pypi.org/project/PySide6/. Replacing the Qt libraries in an installation
with a different build is possible, which is the point of the LGPL for a
scientific application: the numbers you publish should not depend on a library
you cannot swap out or inspect.

## Permissively licensed Python libraries

Imported from source at build time and frozen into `_internal\`. Each is present
in the bundle with its own metadata; versions are in `BUILD_INFO.json`.

| Component | Licence |
|---|---|
| NumPy | BSD |
| pandas | BSD-3 |
| OpenCV (`opencv-python`) | Apache-2.0 |
| Matplotlib | PSF-style licence agreement |
| ReportLab | BSD |
| Pillow | MIT-CMU (HPND) |
| PySceneDetect | BSD-3 |
| NLTK | Apache-2.0 |
| spaCy, and the `en_core_web_sm` model | MIT |
| ctranslate2, faster-whisper | MIT |
| textstat | MIT |
| wordfreq | Apache-2.0 |
| lexical-diversity | MIT |
| python-vlc (the ctypes wrapper, not VLC itself) | LGPL-2.1+ |

## Data that travels inside the bundle

**CMUdict**, the Carnegie Mellon Pronouncing Dictionary, is bundled under
`_internal\nltk_data\` so syllable counts work offline. It is free for use with
a BSD-style licence statement from its own distribution
(https://www.cs.cmu.edu/~speech/cmudict.html). `build.spec` refuses to build if
it has not been staged.

**`en_core_web_sm`** vocabulary and tagger data, MIT licensed, collected into
the bundle by `build.spec` so that part-of-speech based vocabulary measures do
not need an internet connection.

**Whisper model weights are NOT bundled.** Speech transcription downloads them
to the Hugging Face cache in the user profile on first use, which means a
workstation with no internet connection can measure everything else and will
report transcription as unavailable rather than pretending otherwise. The
weights carry the licence of the upstream model, not CMAT's.

## Psycholinguistic norms

CMAT's age-of-acquisition and concreteness norms are read from `data/norms` when
that folder exists. It is not part of this repository and is not bundled, so the
frozen application reports those two measures as not installed. They are not
fabricated to fill a column.
