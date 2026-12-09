from pathlib import Path


AUDIO_MIME_SUFFIXES = {
    "audio/webm": ".webm",
    "audio/ogg": ".ogg",
    "audio/mp4": ".mp4",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/mpeg": ".mp3",
}


def audio_file_suffix(content_type, filename):
    media_type = (content_type or "").split(";", 1)[0].strip().lower()
    if media_type in AUDIO_MIME_SUFFIXES:
        return AUDIO_MIME_SUFFIXES[media_type]

    suffix = Path(filename or "").suffix.lower()
    if media_type in {"", "application/octet-stream"} and suffix in AUDIO_MIME_SUFFIXES.values():
        return suffix
    return None
