"""In-app WAV/audio playback (no browser)."""
from __future__ import annotations

import threading
import time
import wave
from pathlib import Path

from core.media_voice import wav_duration_seconds

_lock = threading.Lock()
_player_thread: threading.Thread | None = None
_stop_flag = threading.Event()
_playing_path = ""


def is_playing() -> bool:
    return bool(_playing_path) and (_player_thread is not None and _player_thread.is_alive())


def playback_duration(path: str) -> float:
    return wav_duration_seconds(path)


def stop_playback() -> None:
    global _playing_path
    _stop_flag.set()
    _playing_path = ""
    try:
        import sounddevice as sd

        sd.stop()
    except Exception:
        pass
    if __import__("sys").platform == "win32":
        try:
            import winsound

            winsound.PlaySound(None, winsound.SND_PURGE)
        except Exception:
            pass


def play_audio(path: str, on_done=None) -> tuple[bool, str]:
    """Play file in a background thread. on_done(ok: bool, error: str)."""
    global _player_thread, _playing_path
    path = str(path or "").strip()
    if not path or not Path(path).is_file():
        return False, "Файл не найден"

    stop_playback()
    _stop_flag.clear()

    def run() -> None:
        global _playing_path
        ok, err = False, ""
        try:
            _playing_path = path
            ok, err = _play_file(path)
        finally:
            _playing_path = ""
            if on_done:
                try:
                    on_done(ok, err)
                except TypeError:
                    try:
                        on_done()
                    except Exception:
                        pass
                except Exception:
                    pass

    with _lock:
        _player_thread = threading.Thread(target=run, daemon=True)
        _player_thread.start()
    return True, ""


def _play_file(path: str) -> tuple[bool, str]:
    err = "Установите: pip install sounddevice numpy"
    if _play_with_sounddevice(path):
        return True, ""
    ok, werr = _play_with_winsound(path)
    if ok:
        return True, ""
    err = werr or err
    if _play_with_system_default(path):
        return True, ""
    return False, err or "Не удалось воспроизвести аудио"


def _play_with_sounddevice(path: str) -> bool:
    try:
        import numpy as np
        import sounddevice as sd
    except ImportError:
        return False
    try:
        with wave.open(path, "rb") as wf:
            channels = wf.getnchannels()
            rate = wf.getframerate()
            sampwidth = wf.getsampwidth()
            frames = wf.readframes(wf.getnframes())
        if not frames or rate <= 0:
            return False
        if sampwidth == 1:
            data = np.frombuffer(frames, dtype=np.uint8).astype(np.float32)
            data = (data - 128.0) / 128.0
        elif sampwidth == 2:
            data = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
        elif sampwidth == 4:
            data = np.frombuffer(frames, dtype=np.int32).astype(np.float32) / 2147483648.0
        else:
            return False
        if channels > 1:
            data = data.reshape(-1, channels)
        sd.play(data, rate, blocking=False)
        deadline = time.time() + (len(data) / rate) + 2.0
        while time.time() < deadline:
            if _stop_flag.is_set():
                sd.stop()
                return True
            stream = sd.get_stream()
            if stream is None or not stream.active:
                break
            time.sleep(0.05)
        sd.stop()
        return not _stop_flag.is_set()
    except Exception:
        try:
            sd.stop()
        except Exception:
            pass
        return False


def _play_with_winsound(path: str) -> tuple[bool, str]:
    import sys

    if sys.platform != "win32":
        return False, ""
    if not path.lower().endswith(".wav"):
        return False, "Только WAV на Windows без sounddevice"
    try:
        import winsound

        duration = wav_duration_seconds(path)
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
        deadline = time.time() + max(duration, 0.5) + 0.25
        while time.time() < deadline:
            if _stop_flag.is_set():
                winsound.PlaySound(None, winsound.SND_PURGE)
                return True, ""
            time.sleep(0.05)
        return True, ""
    except Exception as exc:
        return False, str(exc)


def _play_with_system_default(path: str) -> bool:
    import sys

    try:
        if sys.platform == "win32":
            os_start = __import__("os").startfile
            os_start(path)
            duration = wav_duration_seconds(path)
            deadline = time.time() + max(duration, 1.0) + 0.5
            while time.time() < deadline:
                if _stop_flag.is_set():
                    return True
                time.sleep(0.1)
            return True
    except Exception:
        return False
    return False
