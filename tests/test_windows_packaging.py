"""Packaging regressions use disposable files, never installed/research data."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

import build_installer as builder
import installer_check


def bundle_at(path):
    for name in ("CMAT.exe", "_internal/vlc/libvlc.dll", "_internal/ffmpeg.exe",
                 "_internal/nltk_data/corpora/cmudict/cmudict"):
        file = path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"synthetic package input")
    return path


@pytest.mark.parametrize("marker", ["user_prefs.json", "validation", "pipelines",
                                    "participant_data", ".analysis"])
def test_build_refuses_user_data(tmp_path, marker):
    target = tmp_path / "CMAT"
    target.mkdir()
    (target / marker).write_bytes(b"irreplaceable")
    with pytest.raises(builder.BuildError, match="research data"):
        builder.guard_target(target)
    assert (target / marker).read_bytes() == b"irreplaceable"


def test_rebuild_never_clears_existing_bundle(tmp_path, monkeypatch):
    monkeypatch.setattr(builder, "ROOT", tmp_path)
    bundle = bundle_at(tmp_path / "dist/release_v1/CMAT")
    with pytest.raises(builder.BuildError, match="already exists"):
        builder.build_bundle(Path(sys.executable), "release_v1", False)
    assert (bundle / "CMAT.exe").read_bytes() == b"synthetic package input"


def test_zip_contains_actual_bundle_and_both_config_copies(tmp_path, monkeypatch):
    monkeypatch.setattr(builder, "ROOT", tmp_path)
    (tmp_path / "config.json").write_bytes(b'{"weights": [1, 2, 3]}')
    bundle = bundle_at(tmp_path / "dist/CMAT")
    builder.stage_config(bundle)
    archive = builder.archive_bundle(bundle, tmp_path / "CMAT.zip")
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert z.read("CMAT/config.json") == z.read("CMAT/config.factory.json")
        assert z.read("CMAT/CMAT.exe") == (bundle / "CMAT.exe").read_bytes()
        assert "CMAT/_internal/vlc/libvlc.dll" in z.namelist()


def test_zip_refuses_a_used_application_folder(tmp_path):
    bundle = bundle_at(tmp_path / "CMAT")
    (bundle / "user_prefs.json").write_text('{"private":true}')
    with pytest.raises(builder.BuildError):
        builder.archive_bundle(bundle, tmp_path / "release.zip")
    assert not (tmp_path / "release.zip").exists()


def test_build_identity_cannot_mislabel_code_or_escape_output(tmp_path):
    for arguments in (["--version", "9.9.9"], ["--suffix", "../../elsewhere"]):
        with pytest.raises(SystemExit) as exc:
            builder.main(arguments)
        assert exc.value.code == 2


def test_source_fingerprint_includes_new_code_not_private_files(tmp_path, monkeypatch):
    monkeypatch.setattr(builder, "ROOT", tmp_path)
    for name in ("new_module.py", "config.json", "requirements.txt", "build.spec",
                 "cmat-setup.iss", "verify_release.ps1", "FOR_PAPER.txt",
                 "user_prefs.json"):
        (tmp_path / name).write_text("input")
    hashes = builder.source_hashes()
    assert "new_module.py" in hashes
    assert "FOR_PAPER.txt" not in hashes
    assert "user_prefs.json" not in hashes
    (tmp_path / "new_module.py").write_text("changed")
    assert builder.source_hashes()["new_module.py"] != hashes["new_module.py"]


def test_write_probe_does_not_replace_a_preexisting_file(tmp_path):
    existing = tmp_path / "cmat-install-probe.tmp"
    existing.write_bytes(b"keep this")
    installer_check._writable_probe(tmp_path)
    assert existing.read_bytes() == b"keep this"
    assert list(tmp_path.iterdir()) == [existing]


def test_install_check_refuses_source_without_touching_data(tmp_path, monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    report = tmp_path / "report.json"
    assert installer_check.run(str(report)) == 1
    result = json.loads(report.read_text())
    assert not result["passed"]
    assert "must run from an installed" in result["error"]
    assert list(tmp_path.iterdir()) == [report]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows registry API")
def test_registry_lookup_uses_inno_braced_guid(monkeypatch):
    import winreg
    seen = []

    def open_key(hive, key, reserved, access):
        seen.append(key)
        raise FileNotFoundError(key)

    monkeypatch.setattr(winreg, "OpenKey", open_key)
    assert installer_check._registry_install() == {}
    assert seen == [r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
                    r"\{E93B06D0-4BA4-4532-A503-8D10BB256314}_is1"] * 2


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell verifier")
def test_verifier_refuses_existing_target_and_writes_failure(tmp_path):
    target = tmp_path / "existing app with spaces"
    target.mkdir()
    data = target / "handcoding.csv"
    data.write_bytes(b"researcher's work")
    reports = tmp_path / "reports with spaces"
    script = Path(__file__).resolve().parents[1] / "verify_release.ps1"
    proc = subprocess.run([
        "powershell.exe", "-NoProfile", "-File", str(script),
        "-Version", "1.3.2", "-BundleDir", str(tmp_path / "absent bundle"),
        "-Setup", str(tmp_path / "absent setup.exe"), "-InstallDir", str(target),
        "-OutDir", str(reports),
    ], capture_output=True, timeout=30)
    assert proc.returncode == 1, proc.stderr
    result = json.loads((reports / "verify-release-summary.json").read_text(encoding="utf-8-sig"))
    assert not result["all_passed"]
    assert not result["steps"]["fresh-install-target"]["passed"]
    assert data.read_bytes() == b"researcher's work"
