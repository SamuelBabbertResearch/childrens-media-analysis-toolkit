"""Opt-in checks that a CMAT installation is laid out the way the app expects.

Run ``CMAT.exe --check-install report.json`` after installing, from the installed
location. ``release_check.py`` qualifies a *package* — that the bundle analyzes
video, renders, and plays through its own VLC. It cannot see the one thing an
installer can get wrong invisibly, which is WHERE things sit relative to the
executable. This module checks that, and nothing else.

WHY THE LAYOUT IS WORTH A CHECK OF ITS OWN
------------------------------------------
``analyzer/config_loader.py:43-51`` decides the application's base directory by
asking whether ``config.json`` exists next to the exe. If it does, the base is
the exe directory; if not, it is ``sys._MEIPASS`` — ``_internal``. That single
boolean is where ``user_prefs.json``, ``validation/`` hand-coding CSVs, and the
``recipes/``/``constructs/``/``pipelines/`` fallbacks all land. A build that
ships ``config.json`` only inside ``_internal`` therefore works, plays video,
renders every screen, passes ``--check-package`` entirely — and writes the
researcher's work somewhere they will not look for it.

WHAT IS NOT PROVEN HERE
-----------------------
Not that measurement is correct, not that any screen renders, not that VLC
decodes, and not that the app is pleasant to use. Those are
``--check-package``'s job, run against the same artifact. This says only that
the installed tree is writable where CMAT needs to write, self-contained where
CMAT claims to be self-contained, and registered where Windows should find it.
Nor is this a clean-machine result: like every CMAT package check it runs
wherever it is invoked, and the release notes have to say so.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

# Inno writes its uninstall entry under the AppId from cmat-setup.iss. Kept here
# as a literal with the same warning the .iss carries: this GUID is permanent,
# and if it ever changes, both places change together or upgrades stop finding
# the previous install.
APP_ID = "E93B06D0-4BA4-4532-A503-8D10BB256314"
UNINSTALL_KEY = (
    r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{%s}_is1" % APP_ID)


def _sha256(path: Path) -> str:
    """Streaming digest, so a 100 MB ffmpeg does not become 100 MB of RAM."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _writable_probe(dir_path: Path) -> str:
    """Write, read back, delete. Returns the digest it reproduced.

    os.access(dir, W_OK) is not used anywhere in this codebase and would not
    tell the truth here: it consults the ACL for the calling token and answers
    "yes" for directories Windows will virtualise instead of writing.
    """
    payload = ("install-check %s" % os.getpid()).encode("utf-8")
    with tempfile.NamedTemporaryFile(prefix="cmat-install-probe-", suffix=".tmp",
                                     dir=dir_path, delete=False) as handle:
        probe = Path(handle.name)
        handle.write(payload)
    try:
        if probe.read_bytes() != payload:
            raise RuntimeError("Write probe did not read back: %s" % probe)
        return _sha256(probe)
    finally:
        probe.unlink(missing_ok=True)


def _registry_install() -> dict[str, str]:
    """The Programs-and-Features entry for this install, read not inferred."""
    import winreg

    found: dict[str, str] = {}
    for hive, view in (
        (winreg.HKEY_CURRENT_USER, winreg.KEY_WOW64_64KEY),
        (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY),
    ):
        try:
            with winreg.OpenKey(hive, UNINSTALL_KEY, 0,
                                winreg.KEY_READ | view) as key:
                for name in ("DisplayName", "DisplayVersion", "InstallLocation",
                             "UninstallString", "Publisher"):
                    try:
                        found[name] = str(winreg.QueryValueEx(key, name)[0])
                    except OSError:
                        pass
            if found:
                found["hive"] = "HKCU" if hive == winreg.HKEY_CURRENT_USER else "HKLM"
                return found
        except OSError:
            continue
    return found


def run(report_path: str) -> int:
    report_file = Path(report_path).resolve()
    report_file.parent.mkdir(parents=True, exist_ok=True)
    frozen = bool(getattr(sys, "frozen", False))
    exe_dir = Path(sys.executable).parent if frozen else Path.cwd()
    bundle = Path(getattr(sys, "_MEIPASS", exe_dir))
    report: dict[str, object] = {
        "passed": False, "frozen": frozen, "exe_dir": str(exe_dir),
        "bundle": str(bundle), "checks": {},
    }
    checks = report["checks"]
    try:
        if not frozen:
            raise RuntimeError("--check-install must run from an installed CMAT.exe; "
                               "source checks must not write into research data.")
        from analyzer.version import (CMAT_VERSION, EXPORT_SCHEMA,
                                      _NOT_A_CHECKOUT, software_provenance)
        report.update(version=CMAT_VERSION, export_schema=EXPORT_SCHEMA)

        # 1. The branch that decides where everything user-written goes.
        from analyzer.config_loader import _base_dir, load_config
        base = _base_dir()
        if frozen and base.resolve() != exe_dir.resolve():
            raise RuntimeError(
                "_base_dir() resolved to %s, not the exe directory %s. "
                "config.json is not beside CMAT.exe, so prefs, hand coding and "
                "saved recipes will land in _internal." % (base, exe_dir))
        checks["base_dir"] = {
            "resolved": str(base),
            "is_exe_dir": base.resolve() == exe_dir.resolve(),
        }

        # 2. Both config copies, and that the shipped one actually loads as a
        #    configuration rather than merely existing.
        config_path = base / "config.json"
        factory_path = base / "config.factory.json"
        if not factory_path.is_file():
            raise RuntimeError("Missing factory configuration: %s" % factory_path)
        build_info = json.loads((base / "BUILD_INFO.json").read_text(encoding="utf-8"))
        if build_info.get("cmat_version") != CMAT_VERSION:
            raise RuntimeError("Build metadata does not match the application version")
        if build_info.get("executable_sha256") != _sha256(Path(sys.executable)):
            raise RuntimeError("Executable does not match BUILD_INFO.json")
        cfg = load_config(config_path)
        if not isinstance(cfg, dict) or "measurements" not in cfg:
            raise RuntimeError("Installed config.json did not normalize: %s" % config_path)
        checks["config"] = {
            "config_json": str(config_path),
            "sha256": _sha256(config_path),
            "factory_sha256": (_sha256(factory_path)
                               if factory_path.exists() else "absent"),
            "matches_factory": (factory_path.exists()
                                and _sha256(config_path) == _sha256(factory_path)),
            "measurements_keys": len(cfg["measurements"]),
        }

        # 3. A real round trip through analyzer/prefs.py. release_check.py
        #    deliberately stubs set_pref out (it must not write personal state),
        #    so until now nothing ever proved a preference survives. The prior
        #    file is restored byte-for-byte either way.
        from analyzer import prefs as prefs_module
        prefs_file = prefs_module.prefs_path()
        before = prefs_file.read_bytes() if prefs_file.exists() else None
        marker = str(base / ("install-check-%s" % os.urandom(8).hex()))
        try:
            prefs_module.set_pref("last_root_folder", marker)
            if prefs_module.get_pref("last_root_folder") != marker:
                raise RuntimeError("Preference did not read back after set_pref")
        finally:
            if before is None:
                prefs_file.unlink(missing_ok=True)
            else:
                prefs_file.write_bytes(before)
        checks["prefs_round_trip"] = {
            "path": str(prefs_file),
            "restored": (prefs_file.read_bytes() == before
                         if before is not None else not prefs_file.exists()),
            "writable": True,   # a failed write raises; prefs.py would swallow it
        }
        # set_pref's silence is the reason this check exists at all.
        if not prefs_file.parent.exists():
            raise RuntimeError("Preference directory vanished: %s" % prefs_file.parent)

        # 4. FFmpeg must come from the bundle. A PATH hit is the silent build
        #    defect build.spec now refuses, and an installed app that measures
        #    with whoever's ffmpeg is on PATH is not reproducible.
        from analyzer.ffmpeg_path import ffmpeg_exe
        ffmpeg = Path(ffmpeg_exe()).resolve()
        inside = ffmpeg.is_relative_to(bundle.resolve())
        if not inside:
            raise RuntimeError(
                "FFmpeg resolved outside the bundle: %s (bundle is %s). "
                "The app is falling back to a PATH ffmpeg." % (ffmpeg, bundle))
        checks["ffmpeg"] = {"path": str(ffmpeg), "size": ffmpeg.stat().st_size}

        # 5. Hand coding has to have somewhere to go. validation/ is created
        #    under the base directory, not under the library root, so it is
        #    the install's responsibility.
        from analyzer.validation import get_validation_dir
        vdir = get_validation_dir()
        vdir.mkdir(parents=True, exist_ok=True)
        checks["validation_dir"] = {"path": str(vdir), "probe": _writable_probe(vdir)}

        # 6. Offline language resources. CMUDict is the one the build asserted,
        #    and nltk.data.find is the same lookup textstat performs.
        from analyzer.vocab_complexity import _process, compute_readability
        cleaned, tokens = _process(
            "The little bear walked through the forest with a friend. " * 3)
        readability = compute_readability(cleaned)
        import nltk
        cmudict = nltk.data.find("corpora/cmudict")
        if not Path(str(cmudict)).resolve().is_relative_to(bundle.resolve()):
            raise RuntimeError("CMUdict resolved outside the bundle: %s" % cmudict)
        checks["cmudict"] = str(cmudict)
        if not tokens or readability["flesch_reading_ease"] is None:
            raise RuntimeError("Bundled language resources produced nothing")
        checks["language"] = {"content_tokens": len(tokens),
                              "flesch_reading_ease": readability["flesch_reading_ease"]}

        # 7. VLC still loaded from inside the bundle at the installed path.
        from ui.player import _import_vlc, available
        ok, detail = available()
        if not ok:
            raise RuntimeError("Bundled VLC is unavailable: %s" % detail)
        loaded = Path(_import_vlc().dll._name).resolve()
        expected = bundle / "vlc" / "libvlc.dll"
        if frozen and loaded != expected.resolve():
            raise RuntimeError("VLC loaded outside bundle: %s" % loaded)
        checks["vlc_bundled"] = str(loaded)

        # 8. Windows can find it: the uninstall entry Inno wrote, read back.
        reg = _registry_install()
        if frozen:
            if not reg:
                raise RuntimeError(
                    "No uninstall entry for AppId %s. This build is not "
                    "registered as an installed program." % APP_ID)
            loc = reg.get("InstallLocation", "")
            if not loc or Path(loc).resolve() != exe_dir.resolve():
                raise RuntimeError(
                    "Uninstall entry points at %s but this exe is at %s"
                    % (loc, exe_dir))
            expected_version = build_info.get("build_label", CMAT_VERSION)
            if reg.get("DisplayVersion") != expected_version:
                raise RuntimeError(
                    "Installed DisplayVersion %r does not match CMAT_VERSION %r"
                    % (reg.get("DisplayVersion"), expected_version))
        checks["registry"] = reg or {"note": "not checked: running from source"}

        # 9. Provenance must not lie about a frozen build. analyzer/version.py
        #    runs git with cwd inside the tree; an install that happens to sit in
        #    a checkout would otherwise stamp a commit that did not build it.
        prov = software_provenance()
        if frozen and prov["git_commit"] != _NOT_A_CHECKOUT:
            raise RuntimeError(
                "Frozen build reported git_commit %r; exports would credit a "
                "commit that did not produce them." % prov["git_commit"])
        checks["provenance"] = prov

        report["passed"] = True
    except Exception:
        report["error"] = traceback.format_exc()
    report_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0 if report["passed"] else 1
