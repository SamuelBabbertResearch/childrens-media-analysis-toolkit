# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec for Children's Media Analysis Toolkit (CMAT).

Build with:
    python -m spacy download en_core_web_sm
    python -m nltk.downloader -d .analysis/nltk_data cmudict
    python -m PyInstaller build.spec -y

or, for a release, let build_installer.py drive all three and then package the
result with cmat-setup.iss:
    .venv/Scripts/python.exe build_installer.py

The three staging inputs below -- ffmpeg.exe, .analysis/nltk_data, and a 64-bit
VLC install -- are asserted rather than assumed, because a missing one either
warns and continues (FFmpeg, NLTK) or produces a bundle whose frozen behaviour
differs from the release notes' promise. See docs/project/RELEASE_1.3.0.md for
the toolchain this file is qualified against.

Output:
    dist/CMAT/CMAT.exe          — launch the app
    dist/CMAT/config.json       — user-editable weights (copied next to exe
                                  by the release build command)
    dist/CMAT/_internal/        — bundled Python + libraries

Requirements in dist/CMAT/:
    - ffmpeg.exe must be in the project root before building (already present)
    - 64-bit VLC must be installed for the build; its runtime and license are
      bundled so end users do not need to install VLC
    - Whisper model files are downloaded at first run to the user HuggingFace cache
      (~/.cache/huggingface/hub/); they are NOT bundled (would add ~1 GB)
"""

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules
import os, glob, shutil

# COLLECT normally deletes the output tree. A build path may also be the user's
# portable installation, so even direct PyInstaller builds require a fresh path.
if os.path.exists(os.path.join(DISTPATH, 'CMAT')):
    raise FileExistsError('CMAT output already exists; choose a fresh --distpath')

# ── Collect complex packages that PyInstaller can't auto-detect ───────────────

# spaCy + English model (vocab complexity analysis)
spacy_datas,    spacy_bins,    spacy_hidden    = collect_all('spacy')
en_datas,       en_bins,       en_hidden       = collect_all('en_core_web_sm')

# ctranslate2 (Whisper inference engine — has native DLLs)
ct2_datas,      ct2_bins,      ct2_hidden      = collect_all('ctranslate2')

# faster-whisper (includes silero VAD onnx model)
fw_datas,       fw_bins,       fw_hidden       = collect_all('faster_whisper')

# thinc / blis / preshed / cymem (spaCy low-level deps)
thinc_datas,    thinc_bins,    thinc_hidden    = collect_all('thinc')
blis_datas,     blis_bins,     blis_hidden     = collect_all('blis')

# wordfreq English frequency data
import wordfreq as _wf
_wf_data_dir = os.path.join(os.path.dirname(_wf.__file__), 'data')
wordfreq_datas = [
    (os.path.join(_wf_data_dir, 'large_en.msgpack.gz'), 'wordfreq/data'),
]

# textstat uses NLTK's CMU pronunciation corpus for English syllable counts.
# Bundle it so readability analysis works on an offline research workstation.
#
# Assert it rather than trusting it. `.analysis/` is gitignored and the corpus
# only exists if `python -m nltk.downloader -d .analysis/nltk_data cmudict` was
# run first, so on a clean checkout this datas entry silently collects nothing.
# PyInstaller warns and continues; the frozen app then fails inside
# analyzer/vocab_complexity.py:473-479 and reports a readability row as
# status="failed" — which reads like a data problem, not a packaging one.
nltk_corpus_dir = '.analysis/nltk_data'
if not glob.glob(os.path.join(nltk_corpus_dir, '**', 'cmudict*'), recursive=True):
    raise FileNotFoundError(
        'NLTK CMUdict not staged at %s. Run:  '
        'python -m nltk.downloader -d .analysis/nltk_data cmudict' % nltk_corpus_dir)
nltk_corpus_datas = [(nltk_corpus_dir, 'nltk_data')]

# textstat's Spache/Dale-Chall formulas also require its packaged word lists.
# Hidden imports collect Python modules, not these resources.
textstat_datas = collect_data_files('textstat')

# Bundle the native VLC runtime used by the frame-accurate Human Coding player.
# CMAT_VLC_DIR supports non-default build machines while keeping the usual
# Windows install location automatic.
_vlc_candidates = [
    os.environ.get('CMAT_VLC_DIR'),
    os.path.join(os.environ.get('ProgramFiles', ''), 'VideoLAN', 'VLC'),
    os.path.join(os.environ.get('ProgramFiles(x86)', ''), 'VideoLAN', 'VLC'),
]
_vlc_dir = next((p for p in _vlc_candidates if p and os.path.isfile(os.path.join(p, 'libvlc.dll'))), None)
if _vlc_dir is None:
    raise FileNotFoundError('64-bit VLC is required to build CMAT (or set CMAT_VLC_DIR)')

# FFmpeg gets the same hard failure VLC already has, for the same reason and
# with a worse outcome if it is missing. ffmpeg.exe is gitignored
# (.gitignore:18-20), so a clean checkout has none; PyInstaller treats a missing
# binaries entry as a warning, the build "succeeds", and at runtime
# analyzer/ffmpeg_path.py:26-34 falls back to a bare "ffmpeg.exe" searched on
# PATH — which a research workstation will not have. docs/project/
# RELEASE_1.3.2.md promises "No separate Python, FFmpeg or VLC installation is
# needed"; this is the only place that promise can be enforced.
_ffmpeg_local = os.path.join(os.path.dirname(os.path.abspath(SPEC)), 'ffmpeg.exe')
if not os.path.isfile(_ffmpeg_local):
    raise FileNotFoundError(
        'ffmpeg.exe must be in the project root before building '
        '(%s). It is gitignored, so it is absent from a clean checkout. '
        'Copy any 64-bit FFmpeg build there; the release notes assume it.'
        % _ffmpeg_local)

# Program icon. build_installer.py generates icon.ico from the palette in
# ui/tokens.py into the project root. Absent it, the build still works and the
# executable carries no icon — which is what every CMAT release did until the
# installer existed, so a source-only build must not fail on a missing file.
_icon = os.path.join(os.path.dirname(os.path.abspath(SPEC)), 'icon.ico')
if os.environ.get('CMAT_NO_ICON') == '1' or not os.path.isfile(_icon):
    _icon = None
vlc_bins = [
    (os.path.join(_vlc_dir, 'libvlc.dll'), 'vlc'),
    (os.path.join(_vlc_dir, 'libvlccore.dll'), 'vlc'),
]
vlc_datas = [
    (os.path.join(_vlc_dir, 'plugins'), 'vlc/plugins'),
    (os.path.join(_vlc_dir, 'hrtfs'), 'vlc/hrtfs'),
    (os.path.join(_vlc_dir, 'COPYING.txt'), 'vlc'),
    (os.path.join(_vlc_dir, 'README.txt'), 'vlc'),
]

block_cipher = None

a = Analysis(
    ['cmat_qt.py'],
    pathex=[],
    binaries=[
        ('ffmpeg.exe', '.'),    # bundled ffmpeg — no PATH dependency for users
        *spacy_bins,
        *en_bins,
        *ct2_bins,
        *fw_bins,
        *thinc_bins,
        *blis_bins,
        *vlc_bins,
    ],
    datas=[
        # In a one-folder build destination '.' resolves to _internal, NOT to
        # the directory holding CMAT.exe. So this copy is a fallback only, and
        # analyzer/config_loader.py:43-51 -- which prefers an exe-adjacent
        # config.json and otherwise returns sys._MEIPASS -- will pick the
        # _internal branch unless something puts a copy beside the exe. The
        # release procedure used to rely on a manual Copy-Item for that; for
        # installed builds build_installer.py places it and the installer owns
        # it from there. See installer_check.py, which asserts the outcome.
        ('config.json', '.'),
        ('ui/reference', 'ui/reference'),  # report/pipeline reference stylesheets
        *spacy_datas,
        *en_datas,
        *ct2_datas,
        *fw_datas,
        *thinc_datas,
        *blis_datas,
        *wordfreq_datas,
        *nltk_corpus_datas,
        *textstat_datas,
        *vlc_datas,
    ],
    hiddenimports=[
        # matplotlib
        'matplotlib.backends.backend_qtagg',
        'matplotlib.backends.backend_agg',
        # PIL
        'PIL.Image',
        # pandas / numpy
        'pandas',
        'pandas._libs.tslibs.np_datetime',
        'pandas._libs.tslibs.nattype',
        'numpy',
        # OpenCV
        'cv2',
        # PySceneDetect
        'scenedetect',
        'scenedetect.detectors',
        'scenedetect.detectors.content_detector',
        # reportlab (PDF export)
        'reportlab',
        'reportlab.lib',
        'reportlab.lib.pagesizes',
        'reportlab.lib.styles',
        'reportlab.lib.units',
        'reportlab.lib.colors',
        'reportlab.platypus',
        'reportlab.pdfgen',
        'reportlab.pdfgen.canvas',
        # python-vlc wrapper for the bundled native VLC coding-player runtime
        'vlc',
        # wordfreq
        'wordfreq',
        'wordfreq.tokens',
        'msgpack',
        # textstat (readability metrics)
        'textstat',
        'textstat.textstat',
        # lexical-diversity
        'lexical_diversity',
        'lexical_diversity.lex_div',
        # spaCy collected
        *spacy_hidden,
        *en_hidden,
        # ctranslate2 + faster-whisper
        *ct2_hidden,
        *fw_hidden,
        # thinc / blis
        *thinc_hidden,
        *blis_hidden,
        # spaCy deps
        'cymem',
        'preshed',
        'murmurhash',
        'wasabi',
        'srsly',
        'catalogue',
        'typer',
        'confection',
        'langcodes',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter.test',
        'test',
        # Exclude CUDA / GPU — app runs on CPU
        'torch',
        'torchvision',
        'tensorflow',
        # Large unused language data from wordfreq
        'wordfreq.language_info',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='CMAT',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,       # no console window
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=_icon,          # None when icon.ico was not generated; see above
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='CMAT',
)

# This is required for direct PyInstaller builds as well as installer builds.
for config_name in ('config.json', 'config.factory.json'):
    shutil.copy2(os.path.join(os.path.dirname(os.path.abspath(SPEC)), 'config.json'),
                 os.path.join(DISTPATH, 'CMAT', config_name))
