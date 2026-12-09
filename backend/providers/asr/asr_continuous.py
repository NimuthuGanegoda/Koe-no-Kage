"""Continuous voice-activity detection and wake-word listening for Koe-no-Kage."""

from __future__ import annotations

import os
import queue
from pathlib import Path

import numpy as np
import sounddevice as sd
import soundfile as sf


def listen_continuously(
    output_file: str | os.PathLike[str] = "recording.wav",
    samplerate: int = 16000,
    threshold: float = 0.015,
    silence_duration: float = 1.5,
    companion_name: str = "Miko",
    wake_word: str = "miko",
) -> str | None:
    """Listen continuously and save a clip once voice energy rises and settles."""
    print(f"\nListening for {companion_name}... (say '{wake_word}' to summon)")

    audio_queue: queue.Queue[np.ndarray] = queue.Queue()

    def _callback(indata: np.ndarray, _frames: int, _time: object, _status: object) -> None:
        audio_queue.put(indata.copy())

    recording: list[np.ndarray] = []
    is_recording = False
    silence_frames = 0
    blocksize = 1024
    silence_limit = int((samplerate / blocksize) * silence_duration)

    with sd.InputStream(
        samplerate=samplerate,
        channels=1,
        callback=_callback,
        blocksize=blocksize,
    ):
        while True:
            data = audio_queue.get()
            rms = float(np.sqrt(np.mean(data**2)))

            if not is_recording:
                if rms > threshold:
                    is_recording = True
                    recording.append(data)
                    print("Voice detected, recording...", end="\r")
            else:
                recording.append(data)
                if rms < threshold:
                    silence_frames += 1
                else:
                    silence_frames = 0

                if silence_frames > silence_limit:
                    break

    print("Processing utterance...          ")

    destination = Path(output_file)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        destination.unlink()

    if not recording:
        return None

    audio_data = np.concatenate(recording, axis=0)
    sf.write(str(destination), audio_data, samplerate)
    return str(destination)


def listen_for_wake_word(
    asr_provider,
    wake_word: str = "miko",
    output_file: str | os.PathLike[str] = "recording.wav",
    samplerate: int = 16000,
    threshold: float = 0.015,
    silence_duration: float = 1.0,
    companion_name: str = "Miko",
) -> tuple[bool, str | None]:
    """Listen in a loop until the configured wake word is transcribed."""
    target = wake_word.lower()
    while True:
        clip = listen_continuously(
            output_file=output_file,
            samplerate=samplerate,
            threshold=threshold,
            silence_duration=silence_duration,
            companion_name=companion_name,
            wake_word=wake_word,
        )
        if not clip:
            continue

        text = asr_provider.transcribe(clip)
        if not text:
            continue

        lowered = text.lower()
        if target in lowered:
            leftover = lowered.split(target, 1)[1].strip(" ,.:!?")
            return True, (leftover or None)
