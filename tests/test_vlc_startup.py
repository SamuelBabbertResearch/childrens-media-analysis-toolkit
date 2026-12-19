"""Exercise cold VLC discovery rather than an already initialized player."""
import builtins
import os
from types import SimpleNamespace

import pytest

from ui import player


def test_availability_prepares_bundle_before_first_import(monkeypatch, tmp_path):
    runtime = tmp_path / "_internal" / "vlc"
    (runtime / "plugins").mkdir(parents=True)
    (runtime / "libvlc.dll").write_bytes(b"test")
    monkeypatch.setattr(player.sys, "_MEIPASS", str(runtime.parent), raising=False)
    monkeypatch.setattr(player.sys, "platform", "test")
    monkeypatch.setattr(player, "_instance", None)
    monkeypatch.setattr(player, "_log_sink", None)
    monkeypatch.setattr(player, "_dll_directory", None)
    # The discovery helper writes these variables directly. Track even
    # originally absent keys so the fake DLL cannot leak into later tests.
    for name in ("PYTHON_VLC_LIB_PATH", "PYTHON_VLC_MODULE_PATH", "VLC_PLUGIN_PATH"):
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name, raising=False)
    original_import = builtins.__import__
    imports = []
    fake_instance = object()

    def cold_import(name, *args, **kwargs):
        if name == "vlc":
            # This assertion fails on the released availability entry point.
            assert os.environ.get("PYTHON_VLC_LIB_PATH") == str(runtime / "libvlc.dll")
            assert os.environ.get("PYTHON_VLC_MODULE_PATH") == str(runtime)
            assert os.environ.get("VLC_PLUGIN_PATH") == str(runtime / "plugins")
            imports.append(name)
            return SimpleNamespace(Instance=lambda *args: fake_instance)
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", cold_import)
    assert player.available() == (True, "")
    assert imports
    assert player._instance is fake_instance


@pytest.mark.parametrize("failure", [ImportError("missing binding"), OSError("missing DLL")])
def test_unavailable_vlc_is_reported_without_crashing(monkeypatch, failure):
    monkeypatch.setattr(player, "_instance", None)

    def fail():
        raise failure

    monkeypatch.setattr(player, "_import_vlc", fail)
    ok, reason = player.available()
    assert not ok
    assert reason
    assert player._libvlc() is None


@pytest.mark.parametrize("immediate_play", [False, True])
def test_seek_after_end_waits_for_video_output(qapp, monkeypatch, immediate_play):
    from unittest.mock import Mock

    state = SimpleNamespace(Ended=1, Stopped=2, Error=3, Playing=4, Paused=5)
    engine = Mock()
    backend = engine.media_player_new.return_value
    backend.get_state.return_value = state.Ended
    backend.play.return_value = 0
    backend.is_playing.return_value = False
    backend.has_vout.return_value = 0
    backend.is_seekable.return_value = True
    monkeypatch.setattr(player, "_import_vlc", lambda: SimpleNamespace(State=state))
    monkeypatch.setattr(player, "_libvlc", lambda: engine)
    view = player.VideoPlayer()
    try:
        view.seek(67.62)
        view.seek(83.13)
        if immediate_play:
            view.toggle()
        backend.stop.assert_called_once()
        backend.play.assert_called_once()
        backend.get_state.return_value = state.Playing
        view._finish_start()
        backend.set_time.assert_not_called()
        backend.has_vout.return_value = 1
        view._finish_start()
        if not immediate_play:
            backend.set_pause.assert_called_once_with(1)
            backend.get_state.return_value = state.Paused
            view._finish_start()
            backend.get_time.return_value = 83130
            marks = []
            view.stamp(marks.append)
            assert marks == [83.13]
            view.toggle()
            assert backend.play.call_count == 2
        backend.set_time.assert_called_once_with(83130)
        assert view._pending_seek is None
        backend.get_state.return_value = state.Ended
        view.toggle()
        assert view._pending_seek == 0 and view._resume
    finally:
        view.close()


def test_mixed_steps_ignore_stale_decode_and_use_picture_timestamp(qapp, monkeypatch, tmp_path):
    from concurrent.futures import Future
    from unittest.mock import Mock

    engine = Mock()
    backend = engine.media_player_new.return_value
    backend.is_playing.return_value = False
    backend.get_time.return_value = 90200
    backend.get_length.return_value = 90770
    backend.get_fps.return_value = 30
    monkeypatch.setattr(player, "_import_vlc", lambda: Mock())
    monkeypatch.setattr(player, "_libvlc", lambda: engine)
    view = player.VideoPlayer()
    first, latest = Future(), Future()
    submit = Mock(side_effect=[first, latest, None])
    monkeypatch.setattr(view._decoder, "submit", submit)
    monkeypatch.setattr(player.QMessageBox, "information", Mock())
    try:
        view._path = tmp_path / "example.mp4"
        view._duration = 90.77
        view.nudge(1)
        view._preview()
        assert submit.call_args.args[-1] == 90.77
        view.nudge(-1)
        for _ in range(10):
            view.step_frame(1)
            view.nudge(-1)
            view.step_frame(-1)
            view.nudge(1)
        view.step_frame(-1)
        marks = []
        view.stamp(marks.append)
        assert not marks
        first.set_result((90.7, player.QImage()))
        view._preview()
        assert view._shown is None
        assert submit.call_args.args[-1] == pytest.approx(90.2 - 1/30)
        latest.set_result((2705/30, player.QImage()))
        view._preview()
        view.stamp(marks.append)
        assert marks == [90.167]
        assert view._screens.currentWidget() is view._still
        backend.set_time.assert_not_called()
        view.toggle()
        backend.set_time.assert_called_once_with(90167)
        backend.play.assert_called_once()
        assert view._screens.currentWidget() is view.surface
    finally:
        view.close()
