"""Opt-in checks inside the shipped executable; uses only synthetic scratch data.

Run ``CMAT.exe --check-package report.json`` to qualify a Windows package.
Normal startup never imports or runs this module.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import traceback


def run(report_path: str) -> int:
    report_file = Path(report_path).resolve()
    report_file.parent.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="cmat-package-check-"))
    report = {"passed": False, "frozen": bool(getattr(sys, "frozen", False)),
              "scratch": str(scratch), "checks": {}}
    checks = report["checks"]
    try:
        from analyzer.version import CMAT_VERSION, EXPORT_SCHEMA
        report.update(version=CMAT_VERSION, export_schema=EXPORT_SCHEMA)
        # Exercise the normal cold availability entry point before any window
        # or other check can initialize VLC and mask native discovery errors.
        if "vlc" in sys.modules:
            raise RuntimeError("VLC was imported before the cold-start check")
        from ui.player import _import_vlc, _libvlc, available
        ok, detail = available()
        if not ok:
            raise RuntimeError(f"Bundled VLC unavailable on cold start: {detail}")
        vlc = _import_vlc()
        loaded_library = Path(vlc.dll._name).resolve()
        if report["frozen"]:
            expected_library = Path(sys._MEIPASS) / "vlc" / "libvlc.dll"
            if loaded_library != expected_library.resolve():
                raise RuntimeError(f"VLC loaded outside bundle: {loaded_library}")
        checks["vlc_cold_start"] = {"library": str(loaded_library)}
        from analyzer.ffmpeg_path import ffmpeg_exe
        ffmpeg = ffmpeg_exe()
        checks["ffmpeg"] = str(ffmpeg)
        video = scratch / "synthetic.mp4"
        subprocess.run([
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=24",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=8000",
            "-t", "3.25", "-c:v", "mpeg4", "-c:a", "aac", str(video),
        ], check=True, capture_output=True, timeout=60,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        from analyzer.engine import analyze_episode
        result = analyze_episode(video)
        if result.status != "ok" or not result.metrics.audio.available:
            raise RuntimeError(f"Synthetic analysis failed: {result.error}")
        if result.duration_sec < 3 or result.metrics.audio.rms_mean <= 0:
            raise RuntimeError("Synthetic duration/audio measurements are invalid")
        (scratch / "analysis.json").write_text(
            json.dumps(result.to_dict(), indent=2), encoding="utf-8")
        checks["analysis"] = {"duration_sec": result.duration_sec,
                              "audio_rms_mean": result.metrics.audio.rms_mean}

        from analyzer.vocab_complexity import _process, compute_readability
        text = ("The little bear walked through the forest with a friend. "
                "They found a small tree and watched the birds sing. ") * 3
        cleaned, tokens = _process(text)
        readability = compute_readability(cleaned)
        if not tokens or readability["flesch_reading_ease"] is None:
            raise RuntimeError("Bundled language resources did not produce results")
        checks["language"] = {"content_tokens": len(tokens), **readability}
        import faster_whisper
        checks["whisper_import"] = faster_whisper.__version__

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtWidgets import QApplication
        from PySide6.QtGui import QFontDatabase
        from ui import theme
        app = QApplication.instance() or QApplication(["CMAT package check"])
        fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        for name in ("segoeui.ttf", "segoeuib.ttf", "consola.ttf"):
            QFontDatabase.addApplicationFont(str(fonts / name))
        theme.apply(app)
        from ui import main_window
        old_pref = main_window.get_pref
        main_window.get_pref = lambda *args, **kwargs: False
        try:
            window = main_window.MainWindow()
        finally:
            main_window.get_pref = old_pref
        window.show()
        app.processEvents()
        # Exercise the startup modal's close path, which rendering a main
        # window alone cannot qualify. Never save personal prefs in a check.
        from ui import welcome
        old_set_pref = welcome.set_pref
        dismissed = []

        def close_welcome():
            popup = app.activeModalWidget()
            dismissed.append(isinstance(popup, welcome.WelcomeDialog))
            if popup is not None:
                popup.close()

        welcome.set_pref = lambda *args, **kwargs: None
        try:
            QTimer.singleShot(0, close_welcome)
            window.show_welcome()
        finally:
            welcome.set_pref = old_set_pref
        if dismissed != [True] or app.activeModalWidget() is not None:
            raise RuntimeError("Startup dialog did not release its parent")
        flags = window.windowFlags()
        if (flags & Qt.FramelessWindowHint
                or not flags & Qt.WindowMaximizeButtonHint):
            raise RuntimeError("Native main-window caption controls are missing")
        window.showMaximized()
        app.processEvents()
        if not window.isMaximized():
            raise RuntimeError("Main window did not maximize after popup close")
        window.showNormal()
        app.processEvents()
        if window.isMaximized() or not window.isEnabled():
            raise RuntimeError("Main window did not restore after popup close")
        checks["window_controls_after_welcome"] = True
        # Exercise the flat-folder cache → Library → SQLite → Index path in
        # the actual package, without measuring again or using personal data.
        from analyzer.cache import cache_path, save_cache
        from analyzer.db import get_db, query_episodes
        save_cache(scratch, ".", video.stem, result.to_dict())
        cache_file = cache_path(scratch, ".", video.stem)
        cache_bytes = cache_file.read_bytes()
        window.set_root(scratch)
        window._on_analysis_finished()
        head = window._model.item(0)
        conn = get_db(scratch)
        try:
            indexed = query_episodes(conn)
        finally:
            conn.close()
        if (window._model.rowCount() != 1 or head.rowCount() != 1
                or window._show_dir_for(head) != scratch
                or head.child(0, 1).text() != "Analyzed"
                or window._index._table.topLevelItemCount() != 1
                or len(indexed) != 1
                or indexed[0]["cuts_per_min"] != result.metrics.scene_pacing.cuts_per_min
                or cache_file.read_bytes() != cache_bytes):
            raise RuntimeError("Direct-root cached results did not reach Library/Index intact")
        checks["root_video_library_and_index"] = True
        from ui import handcoding
        from analyzer.validation import parse_manual_csv
        from analyzer.event_coding import parse_event_csv
        old_validation_dir = handcoding.get_validation_dir
        handcoding.get_validation_dir = lambda: scratch / "coding"
        try:
            tab = window._handcoding
            window._tabs.setCurrentWidget(tab)
            for label, view, parser, key, expected in [
                ("Hand Code Cuts", tab.cuts, parse_manual_csv, "type", "hard_cut"),
                ("Hand Code Fantastical Events", tab.code, parse_event_csv,
                 "event_type", "physical"),
            ]:
                tab._views._buttons[label].click()
                view._load_episode(video)
                # Pin the clock for deterministic serialization; the separate
                # VLC playback check below establishes actual decoding.
                stamp = view._player.stamp
                view._player.stamp = lambda callback: callback(1.25)
                try:
                    view._btn_mark.click()
                    view._btn_save.click()
                finally:
                    view._player.stamp = stamp
                records = parser(view._sheet)
                if (tab._stack.currentWidget() is not view or len(records) != 1
                        or records[0][key] != expected
                        or records[0]["timestamp_sec"] != 1.25
                        or not tab.validate._btn_detect.isHidden()):
                    raise RuntimeError(f"Coding choice failed: {label}")
                app.processEvents()
                window.grab().save(str(scratch / (key + "-coding.png")))
                view._player.close()
            view = tab.cuts
            tab._views._buttons["Hand Code Cuts"].click()
            view._load_episode(video)
            view._type.setCurrentIndex(view._type.findData("fade_in"))
            original_stamp = view._player.stamp
            try:
                view._player.stamp = lambda callback: callback(0.2)
                view._btn_start.click()
                view._player.stamp = lambda callback: callback(0.8)
                view._btn_end.click()
            finally:
                view._player.stamp = original_stamp
            view._table.setCurrentItem(view._table.topLevelItem(0))
            from PySide6.QtCore import QTimer
            from PySide6.QtWidgets import QDoubleSpinBox, QPushButton
            def edit_range():
                dialog = app.activeModalWidget()
                dialog.findChild(QDoubleSpinBox, "start_sec").setValue(0.4)
                dialog.findChild(QDoubleSpinBox, "end_sec").setValue(1.0)
                dialog.grab().save(str(scratch / "edit-transition.png"))
                next(b for b in dialog.findChildren(QPushButton) if b.text() == "Apply").click()
            QTimer.singleShot(300, edit_range)
            view._btn_edit_time.click()
            view._save_sheet()
            rows = parse_manual_csv(view._sheet)
            if rows[0]["start_sec"] != 0.4 or rows[0]["end_sec"] != 1.0 or rows[0]["timestamp_sec"] != 0.7:
                raise RuntimeError("Range edit did not survive saved CSV")
            if rows[1]["type"] != "hard_cut" or "start_sec" in rows[1]:
                raise RuntimeError("Hard cut acquired an interval")
            view._read_sheet(view._sheet)
            window.grab().save(str(scratch / "transition-ranges.png"))
            checks["transition_ranges_edit_and_csv"] = True
            transport = view._player
            # The offscreen Qt surface has no native VLC output. Pin the
            # starting position and nominal rate from the synthetic source.
            transport._player.stop()
            transport._pending_seek = 1.0
            transport._fps = 24
            transport._tick.stop()
            from PySide6.QtWidgets import QMessageBox
            failures = []
            warning = QMessageBox.warning
            QMessageBox.warning = lambda parent, title, detail: failures.append(detail)
            for _ in range(5):
                transport.nudge(1)
                transport.step_frame(-1)
                transport.nudge(-1)
                transport.step_frame(1)
            transport.step_frame(1)
            deadline = time.monotonic() + 10
            try:
                while not failures and transport._shown is None and time.monotonic() < deadline:
                    app.processEvents()
                    time.sleep(0.01)
            finally:
                QMessageBox.warning = warning
            if failures:
                raise RuntimeError(failures[0])
            if transport._shown is None or transport._still.image.isNull():
                raise RuntimeError("No paused preview after reopening the video")
            stamps = []
            transport.stamp(stamps.append)
            if stamps != [1.042]:
                raise RuntimeError(f"Wrong frame after rapid stepping: {stamps}")
            checks["rapid_step_stamp"] = stamps[0]
            view._player.close()
            checks["direct_coding_choices_and_sheets"] = True
        finally:
            handcoding.get_validation_dir = old_validation_dir
        window._tabs.setCurrentWidget(window._library_page)
        window.grab().save(str(scratch / "main-window.png"))
        constructs = window._constructs
        window._tabs.setCurrentWidget(constructs)
        app.processEvents()
        constructs._btn_zoom_reset.click()
        constructs._btn_zoom_in.click()
        if constructs._zoom_label.text() != "115%":
            raise RuntimeError("Constructs zoom-in control did not update the view")
        constructs._btn_zoom_reset.click()
        if constructs._zoom_label.text() != "100%":
            raise RuntimeError("Constructs reset did not restore 100%")
        window.grab().save(str(scratch / "constructs.png"))
        checks["constructs_zoom"] = True
        window.hide()
        checks["main_window"] = True
        from ui.chart import ChartDialog, SpeechChartDialog
        from ui.clip_finder import ClipFinderDialog
        for name, dialog in [
            ("chart", ChartDialog("Synthetic package check", [result], result.config)),
            ("timed-text", SpeechChartDialog([
                {"file": "synthetic", "wpm": 90, "density": 0.5}])),
            ("clip-finder", ClipFinderDialog(source_dir=scratch)),
        ]:
            dialog.show()
            app.processEvents()
            dialog.grab().save(str(scratch / f"{name}.png"))
            dialog.close()
            checks[name] = True

        instance = _libvlc()
        media = instance.media_new(str(video))
        media.add_option(":vout=dummy")
        media.add_option(":aout=dummy")
        player = instance.media_player_new()
        player.set_media(media)
        try:
            player.play()
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline and player.get_time() <= 0:
                app.processEvents()
                time.sleep(0.05)
            if player.get_time() <= 0 or player.get_length() < 3000:
                raise RuntimeError("VLC did not decode the synthetic video")
            checks["vlc_playback"] = {"length_ms": player.get_length(),
                                       "position_ms": player.get_time()}
        finally:
            player.stop()
            player.release()
            media.release()
        report["passed"] = True
    except Exception:
        report["error"] = traceback.format_exc()
    report_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0 if report["passed"] else 1
