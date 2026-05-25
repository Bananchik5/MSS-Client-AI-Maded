"""Record and play voice messages (WAV)."""
from __future__ import annotations

import tempfile
import threading
import wave
from pathlib import Path

_recording = False
_stop_flag = threading.Event()
_thread: threading.Thread | None = None
_output_path: Path | None = None


def is_recording() -> bool:
    return _recording


def start_record(max_seconds: int = 120, samplerate: int = 16000) -> tuple[bool, str]:
    global _recording, _thread, _output_path, _stop_flag
    if _recording:
        return False, "Уже идёт запись"
    try:
        import sounddevice as sd
        import numpy as np
    except ImportError:
        return False, "Установите: pip install sounddevice numpy"

    _stop_flag.clear()
    fd, path = tempfile.mkstemp(suffix=".wav", prefix="mss_voice_")
    import os

    os.close(fd)
    _output_path = Path(path)
    max_seconds = max(5, min(int(max_seconds), 300))

    def run() -> None:
        global _recording
        _recording = True
        frames: list = []
        block = int(samplerate * 0.1)

        def callback(indata, _frames_count, _time, status) -> None:
            if _stop_flag.is_set():
                raise sd.CallbackStop()
            frames.append(indata.copy())

        try:
            with sd.InputStream(samplerate=samplerate, channels=1, dtype="float32", callback=callback):
                sd.sleep(max_seconds * 1000)
        except sd.CallbackStop:
            pass
        except Exception:
            _recording = False
            return
        if not frames:
            _recording = False
            return
        audio = np.concatenate(frames, axis=0)
        with wave.open(str(_output_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(samplerate)
            samples = (audio.flatten() * 32767).astype("int16")
            wf.writeframes(samples.tobytes())
        _recording = False

    _thread = threading.Thread(target=run, daemon=True)
    _thread.start()
    _recording = True
    return True, str(_output_path)


def stop_record() -> str:
    global _recording, _output_path, _thread
    _stop_flag.set()
    if _thread and _thread.is_alive():
        _thread.join(timeout=8)
    _recording = False
    path = str(_output_path) if _output_path else ""
    if path and Path(path).is_file() and Path(path).stat().st_size > 44:
        return path
    return ""


def play_wav(path: str) -> None:
    from core.audio_player import play_audio

    play_audio(path)
