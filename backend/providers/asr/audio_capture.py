"""Push-to-talk microphone capture for Koe-no-Kage terminal sessions."""

from __future__ import annotations

import os
import queue
from pathlib import Path

import numpy as np
import sounddevice as sd
import soundfile as sf


class PushToTalkRecorder:
    """Streams audio blocks while active so saved clips contain only spoken audio."""

    def __init__(self, samplerate: int = 16000, channels: int = 1, blocksize: int = 1024) -> None:
        self.samplerate = samplerate
        self.channels = channels
        self.blocksize = blocksize

    def record(self, output_file: str | os.PathLike[str] = "recording.wav") -> str | None:
        destination = Path(output_file)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            destination.unlink()

        frames_queue: queue.Queue[np.ndarray] = queue.Queue()

        def _callback(indata: np.ndarray, _frames: int, _time: object, _status: object) -> None:
            frames_queue.put(indata.copy())

        input("Press ENTER to begin recording...")
        print("Recording... Press ENTER to stop.")

        with sd.InputStream(
            samplerate=self.samplerate,
            channels=self.channels,
            blocksize=self.blocksize,
            dtype="float32",
            callback=_callback,
        ):
            input()

        chunks: list[np.ndarray] = []
        while not frames_queue.empty():
            chunks.append(frames_queue.get_nowait())

        if not chunks:
            return None

        audio_data = np.concatenate(chunks, axis=0)
        sf.write(str(destination), audio_data, self.samplerate)
        return str(destination)


def record_push_to_talk(
    output_file: str | os.PathLike[str] = "recording.wav",
    samplerate: int = 16000,
) -> str | None:
    """Record a single push-to-talk utterance and return its WAV path."""
    return PushToTalkRecorder(samplerate=samplerate).record(output_file)
