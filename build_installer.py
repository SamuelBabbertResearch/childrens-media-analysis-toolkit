"""Build the CMAT Windows installer: bundle, stage, verify, package, hash.

One command, from the repository root, in a venv holding requirements.txt:

    .venv/Scripts/python.exe build_installer.py

It runs build.spec, places config.json where analyzer/config_loader.py needs it,
writes BUILD_INFO.json into the bundle, compiles cmat-setup.iss, and records the
SHA-256 of every resulting asset. It does not upload, tag, or publish anything;
docs/project/RELEASE_1.3.0.md describes that part, and it stays a human
decision.

Qualification is a separate step: run verify_release.ps1 against the resulting
bundle and setup. A successful build is not a release qualification. This build
machine has refused unsigned executable launches; no security setting is changed
by the build or verification scripts.

STAGING
-------
Build output goes to dist/release_v<VERSION>/ and build/release_v<VERSION>/,
which is the convention in docs/project/RELEASE_1.3.0.md and is gitignored.
PyInstaller's COLLECT clears its output directory before writing, so this script
refuses to touch any directory that already holds a Study Runner deployment --
the failure recorded in docs/project/LEARNINGS.md, where a successful rebuild
would have deleted participant responses with no error and no prompt.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from analyzer.version import CMAT_VERSION, EXPORT_SCHEMA   # noqa: E402

ISCC_CANDIDATES = [
    os.environ.get("CMAT_ISCC"),
    r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    r"C:\Program Files\Inno Setup 6\ISCC.exe",
]

# Components whose licence travels with the bundle, and whose version changes
# what a number means. Recorded in BUILD_INFO.json rather than in prose.
# Licence as each component actually arrives, not as prose remembered it. The
# bundled VLC's own COPYING.txt is GPL v2 -- LGPLv3 describes python-vlc, the
# ctypes wrapper, and it is easy to confuse the two. Each entry states a
# licence; docs/project/THIRD_PARTY_NOTICES.md states the source route.
BUNDLED_COMPONENTS = {
    "ffmpeg": "GPL v2 or later, --enable-gpl --enable-version3 (bundled as _internal/ffmpeg.exe)",
    "vlc-runtime": "GPL v2 (bundled under _internal/vlc with upstream COPYING.txt)",
    "python-vlc": "LGPL-2.1+ (the ctypes wrapper module)",
    "qt": "LGPL v3, as PySide6 (bundled inside _internal)",
    "spacy-model-en_core_web_sm": "MIT",
    "cmudict": "CMU free-for-use licence (bundled under _internal/nltk_data)",
}

IRREPLACEABLE_MARKERS = ("participant_data", "study", "CMAT Study Runner.exe",
                        "user_prefs.json", "validation", "recipes", "constructs",
                        "pipelines", ".analysis", "Shows")


class BuildError(RuntimeError):
    """A build step that must not be continued past."""


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _git(*args: str) -> str:
    """git in the source tree, or a stated absence. Never a silent empty string."""
    try:
        out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                             text=True, timeout=15,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        return "unavailable"
    if out.returncode != 0:
        return "unavailable"
    return out.stdout.strip()


def guard_target(target: Path) -> None:
    """Refuse to stage where a person's work already lives."""
    if any((target / m).exists() for m in IRREPLACEABLE_MARKERS):
        raise BuildError(
            "Refusing to build into %s: it holds application or research data. "
            "PyInstaller's COLLECT clears its output "
            "directory as a normal part of a successful build." % target)


def validate_bundle(bundle: Path) -> None:
    guard_target(bundle)
    for needed in ("CMAT.exe", "_internal/vlc/libvlc.dll",
                   "_internal/ffmpeg.exe", "_internal/nltk_data/corpora/cmudict"):
        if not (bundle / needed).exists():
            raise BuildError("Required bundle input missing: %s" % (bundle / needed))


def check_prerequisites(venv_python: Path) -> None:
    """Every input build.spec asserts, checked before a 20-minute build fails."""
    problems = []
    if not (ROOT / "ffmpeg.exe").is_file():
        problems.append(
            "ffmpeg.exe is missing from the project root (it is gitignored, so "
            "a clean checkout never has it). Copy a 64-bit FFmpeg build there.")
    nltk_root = ROOT / ".analysis" / "nltk_data"
    if not list(nltk_root.glob("**/cmudict*")):
        problems.append(
            "%s has no CMUdict. Run:  %s -m nltk.downloader -d "
            ".analysis/nltk_data cmudict" % (nltk_root, venv_python))
    if not (ROOT / "cmat-setup.iss").is_file():
        problems.append("cmat-setup.iss is missing.")
    if not (ROOT / "LICENSE").is_file():
        problems.append("LICENSE is missing; the installer ships it.")
    vlc = next((p for p in (
        os.environ.get("CMAT_VLC_DIR"),
        os.path.join(os.environ.get("ProgramFiles", ""), "VideoLAN", "VLC"),
        os.path.join(os.environ.get("ProgramFiles(x86)", ""), "VideoLAN", "VLC"),
    ) if p and Path(p, "libvlc.dll").is_file()), None)
    if vlc is None:
        problems.append("64-bit VLC is not installed, or set CMAT_VLC_DIR.")
    if problems:
        raise BuildError("Prerequisites not met:\n  - " + "\n  - ".join(problems))


def build_bundle(venv_python: Path, version_dir: str, dry: bool) -> Path:
    dist = ROOT / "dist" / version_dir
    work = ROOT / "build" / version_dir / "pyinstaller"
    guard_target(dist / "CMAT")
    if (dist / "CMAT").exists():
        raise BuildError("Build output already exists; use a new --suffix. "
                         "Existing bundles are never cleared or overwritten.")
    cmd = [str(venv_python), "-m", "PyInstaller", "build.spec", "--noconfirm",
           "--distpath", str(dist), "--workpath", str(work)]
    if dry:
        print("DRY: " + " ".join(cmd))
        return dist / "CMAT"
    print("$ " + " ".join(cmd))
    proc = subprocess.run(cmd, cwd=ROOT)
    if proc.returncode != 0:
        raise BuildError("PyInstaller failed (exit %d)" % proc.returncode)
    bundle = dist / "CMAT"
    # Verify against the artefact, not the exit code.
    validate_bundle(bundle)
    return bundle


def stage_config(bundle: Path) -> Path:
    """Put config.json beside CMAT.exe, which is what selects _base_dir()'s branch.

    build.spec's datas entry lands it in _internal (destination '.' resolves
    there in a one-folder build). Without this copy the app runs fine and writes
    user_prefs.json, hand coding CSVs and saved recipes into _internal. This
    used to be a Copy-Item in release prose; it is in the build now.
    """
    src = ROOT / "config.json"
    dst = bundle / "config.json"
    shutil.copy2(src, dst)
    if dst.read_bytes() != src.read_bytes():
        raise BuildError("config.json copy did not verify at %s" % dst)
    shutil.copy2(src, bundle / "config.factory.json")
    return dst


def write_build_info(bundle: Path, version: str, build_label: str = "") -> Path:
    """BUILD_INFO.json: referenced by RELEASE_1.3.0.md and CONTRIBUTING.md, and
    never actually produced by anything until now."""
    from PyInstaller import __version__ as pyi_version
    # Distribution metadata, not module __version__ attributes. textstat's is a
    # tuple and renders as "(0, 7, 13)"; wordfreq has no such attribute at all.
    # Neither would tell a reader which release built their figures, and the
    # whole purpose of this file is that a number is traceable.
    from importlib.metadata import PackageNotFoundError, version as pkg_version
    libs: dict[str, str] = {}
    for name in ("PySide6", "numpy", "opencv-python", "scenedetect", "spacy",
                 "en-core-web-sm", "faster-whisper", "ctranslate2", "textstat",
                 "wordfreq", "nltk", "pandas", "matplotlib", "reportlab",
                 "Pillow", "python-vlc"):
        try:
            libs[name] = pkg_version(name)
        except PackageNotFoundError:
            libs[name] = "not installed"
        except Exception as exc:                       # noqa: BLE001
            libs[name] = "metadata unreadable: %s" % type(exc).__name__
    payload = {
        "cmat_version": version,
        "build_label": build_label or version,
        "export_schema": EXPORT_SCHEMA,
        "built_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_commit": _git("rev-parse", "HEAD"),
        "source_commit_dirty": bool(_git("status", "--porcelain",
                                         "--untracked-files=no")),
        "source_branch": _git("rev-parse", "--abbrev-ref", "HEAD"),
        "build_python": sys.version.split()[0],
        "pyinstaller": pyi_version,
        "libraries": libs,
        "measurement_libraries": {
            name: libs.get(name, "not installed")
            for name in ("numpy", "opencv-python", "scenedetect")
        },
        "bundled_components": BUNDLED_COMPONENTS,
        "source_files_sha256": source_hashes(),
        "executable_sha256": digest(bundle / "CMAT.exe"),
        "config_sha256": digest(bundle / "config.json"),
        "layout_note": (
            "config.json is installed beside CMAT.exe (and copied as "
            "config.factory.json). analyzer/config_loader.py chooses its base "
            "directory by that file's presence; installer_check.py asserts it."),
        "not_proven": [
            "not run on a clean machine",
            "not code signed",
            "transcription model weights download at first use",
        ],
    }
    out = bundle / "BUILD_INFO.json"
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return out


def source_hashes() -> dict[str, str]:
    """Identify the actual local runtime/build inputs, including untracked code.

    Deliberately enumerate application sources, not research or private files.
    A dirty commit alone cannot identify which code built an executable.
    """
    paths = list(ROOT.glob("*.py"))
    for folder in ("analyzer", "ui"):
        paths.extend((ROOT / folder).rglob("*.py"))
    paths.extend((ROOT / "ui" / "reference").glob("*.css"))
    paths.extend(ROOT / name for name in
                 ("config.json", "requirements.txt", "build.spec", "cmat-setup.iss",
                  "verify_release.ps1"))
    return {p.relative_to(ROOT).as_posix(): digest(p) for p in sorted(paths)}


def archive_bundle(bundle: Path, destination: Path) -> Path:
    validate_bundle(bundle)
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=6) as archive:
        for path in sorted(bundle.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(bundle.parent))
    with zipfile.ZipFile(destination) as archive:
        bad = archive.testzip()
        if bad:
            raise BuildError("ZIP failed integrity check: %s" % bad)
    return destination


def compile_installer(bundle: Path, out_dir: Path, version: str,
                      icon: Path | None, dry: bool) -> Path | None:
    iscc = next((Path(p) for p in ISCC_CANDIDATES if p and Path(p).is_file()), None)
    if iscc is None:
        raise BuildError(
            "Inno Setup 6 compiler not found. Install it, or set CMAT_ISCC to "
            "the path of ISCC.exe.")
    setup = out_dir / ("CMAT-Setup-v%s.exe" % version)
    cmd = [str(iscc), "/DRepoRoot=%s" % ROOT, "/DVersion=%s" % version,
           "/DNumericVersion=%s" % CMAT_VERSION,
           "/DSourceDir=%s" % bundle, "/DOutputDir=%s" % out_dir,
           "/DNoticesFile=%s" % (ROOT / "docs" / "project" / "THIRD_PARTY_NOTICES.md")]
    if icon is not None:
        cmd.append("/DIconFile=%s" % icon)
    cmd.append(str(ROOT / "cmat-setup.iss"))
    if dry:
        print("DRY: " + " ".join(cmd))
        return setup
    print("$ " + " ".join(cmd))
    proc = subprocess.run(cmd, cwd=ROOT)
    if proc.returncode != 0 or not setup.exists():
        raise BuildError("ISCC failed (exit %s)" % proc.returncode)
    return setup


def _write_ico(path: Path, frames: list[tuple[int, "object"]]) -> None:
    """Write a real multi-frame .ico, one independent artwork per size.

    Pillow cannot do this. `Image.save(..., format="ICO", sizes=[...])` takes
    ONE image and downscales it to every requested size, so the 16 px frame
    turns out to be a 256 px word squashed to the width of a list item — which
    is exactly where a Start Menu entry is drawn. Drawing each size separately
    is the whole point, so the container is written here: ICONDIR, one
    ICONDIRENTRY per frame, then each frame as an uncompressed 32-bit BGRA DIB
    with a blank AND mask. BMP-encoded entries are used rather than embedded PNG
    so that older shell views and Inno's resource compiler read every size.
    """
    import struct

    dirs, blobs = [], []
    offset = 6 + 16 * len(frames)
    for size, img in frames:
        rgba = img.convert("RGBA")
        pixels = bytearray()
        for y in range(size - 1, -1, -1):                      # bottom-up
            for x in range(size):
                r, g, b, a = rgba.getpixel((x, y))
                pixels += bytes((b, g, r, a))                  # BGRA
        mask_row = (size + 31) // 32 * 4                       # 1bpp, padded
        and_mask = b"\x00" * mask_row * size
        dib = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0,
                          len(pixels) + len(and_mask), 0, 0, 0, 0)
        blob = dib + bytes(pixels) + and_mask
        dirs.append(struct.pack("<BBBBHHII",
                                0 if size >= 256 else size,
                                0 if size >= 256 else size,
                                0, 0, 1, 32, len(blob), offset))
        blobs.append(blob)
        offset += len(blob)
    path.write_bytes(struct.pack("<HHH", 0, 1, len(frames))
                     + b"".join(dirs) + b"".join(blobs))


def make_icon(out_dir: Path, accent: str | None) -> Path:
    """A generated program mark: the app's one accent, and its initials.

    Not a brand. There was no icon asset in the repository before the installer
    -- build.spec carried icon=None -- and a Start Menu entry with the default
    PyInstaller glyph reads as unfinished, so this produces the minimum
    defensible mark from the palette CMAT already uses (ui/tokens.py). Anything
    better is a design decision, not a packaging one.

    Sizes are drawn independently because they are not the same problem: four
    letters are readable at 48 px and are noise at 16, where an initial is.
    """
    from PIL import Image, ImageDraw, ImageFont
    from ui.tokens import COLORS

    accent = accent or COLORS["accent"]
    foreground = COLORS["text_on_accent"]
    font_paths = [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / name
                  for name in ("segoeui.ttf", "segoeuib.ttf", "arialbd.ttf")]
    frames: list[tuple[int, Image.Image]] = []
    for size in (16, 24, 32, 48, 64, 128, 256):
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle((0, 0, size - 1, size - 1),
                               radius=max(2, size // 6), fill=accent)
        text = "CMAT" if size >= 48 else "C"
        scale = 0.26 if size >= 48 else 0.66
        font = None
        for path in font_paths:
            if path.is_file():
                try:
                    font = ImageFont.truetype(str(path), max(6, int(size * scale)))
                except OSError:
                    font = None
                if font is not None:
                    break
        if font is None:
            font = ImageFont.load_default()
        # anchor="mm" centres on the em box; computing the offset from textbbox
        # sits the caps too high, because the bbox carries the descender space.
        draw.text((size / 2, size / 2), text, fill=foreground, font=font,
                  anchor="mm")
        frames.append((size, img))
    icon = out_dir / "icon.ico"
    _write_ico(icon, frames)
    # build.spec reads icon.ico from the project root; the compiled copy lives
    # beside the installer sources so both the exe and setup use one artwork.
    shutil.copy2(icon, ROOT / "icon.ico")
    return icon


def write_checksums(assets: list[Path], out_dir: Path) -> Path:
    lines = ["%s  %s" % (digest(p), p.name) for p in assets if p.exists()]
    sums = out_dir / "SHA256SUMS.txt"
    sums.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return sums


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--version", default=CMAT_VERSION,
                        help="release string (default: analyzer.version)")
    parser.add_argument("--suffix", default="",
                        help="append to the installer filename, e.g. -rc1, when "
                             "this build must not be mistaken for the published "
                             "artifact of the same version")
    parser.add_argument("--python", default=sys.executable,
                        help="interpreter holding requirements.txt")
    parser.add_argument("--skip-pyinstaller", action="store_true",
                        help="package an existing bundle")
    parser.add_argument("--no-icon", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    if args.version != CMAT_VERSION:
        parser.error("--version must match analyzer.version (%s)" % CMAT_VERSION)
    if not re.fullmatch(r"(?:-[A-Za-z0-9][A-Za-z0-9._-]*)?", args.suffix):
        parser.error("--suffix must be a filename label such as -installer1")
    if Path(args.python).resolve() != Path(sys.executable).resolve():
        parser.error("Run this script with the build interpreter itself so metadata matches.")

    label = args.version + args.suffix
    version_dir = "release_v%s" % label
    out_dir = ROOT / "dist" / version_dir
    bundle = ROOT / "dist" / version_dir / "CMAT"
    venv_python = Path(args.python)

    if not args.dry_run and not args.skip_pyinstaller:
        check_prerequisites(venv_python)
    guard_target(bundle)
    if (out_dir / ("CMAT-Setup-v%s.exe" % label)).exists():
        raise BuildError("Installer already exists; choose a new --suffix.")
    if not any(p and Path(p).is_file() for p in ISCC_CANDIDATES):
        raise BuildError("Install Inno Setup 6 or set CMAT_ISCC before building.")
    print("CMAT installer build  version=%s  export_schema=%d"
          % (args.version, EXPORT_SCHEMA))

    icon = None
    if not args.no_icon:
        if args.dry_run:
            icon = out_dir / "icon.ico"
        else:
            (out_dir).mkdir(parents=True, exist_ok=True)
            icon = make_icon(out_dir, None)
            print("icon      %s" % icon)

    # PyInstaller must see the icon before compiling the executable.
    if args.no_icon:
        os.environ["CMAT_NO_ICON"] = "1"
    else:
        os.environ.pop("CMAT_NO_ICON", None)
    if not args.skip_pyinstaller:
        build_bundle(venv_python, version_dir, args.dry_run)
    elif not args.dry_run:
        validate_bundle(bundle)
        info = json.loads((bundle / "BUILD_INFO.json").read_text(encoding="utf-8"))
        if (info.get("cmat_version") != args.version
                or info.get("build_label") != label
                or info.get("executable_sha256") != digest(bundle / "CMAT.exe")):
            raise BuildError("Existing bundle provenance does not match; rebuild with a new suffix.")

    if not args.dry_run and not args.skip_pyinstaller:
        stage_config(bundle)
        for source in (ROOT / "LICENSE", ROOT / "README.md",
                       ROOT / "docs/project/THIRD_PARTY_NOTICES.md"):
            shutil.copy2(source, bundle / source.name)
        info = write_build_info(bundle, args.version, label)
        print("staged    %s" % (bundle / "config.json"))
        print("provenance %s" % info)

    setup = compile_installer(bundle, out_dir, args.version + args.suffix,
                              icon, args.dry_run)

    if not args.dry_run and setup is not None:
        archive = archive_bundle(bundle, out_dir / ("CMAT-v%s-windows.zip" % label))
        assets = [setup, archive]
        sums = write_checksums(assets, out_dir)
        print("checksums %s" % sums)
        for asset in assets:
            if asset.exists():
                print("          %s  %d bytes  sha256 %s"
                      % (asset.name, asset.stat().st_size, digest(asset)))

    print("\nNot yet qualified. Run verify_release.ps1 in a disposable Windows account:")
    print('  powershell -File verify_release.ps1 -Version "%s" -BundleDir "%s" '
          '-Setup "%s" -InstallDir "%s" -OutDir "%s"'
          % (label, bundle, setup,
             Path(os.environ.get("TEMP", "C:\\Temp")) / ("cmat-verify-" + label),
             ROOT / "build" / version_dir / "qualification"))
    print("The install target must not exist; the report directory must be empty.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
