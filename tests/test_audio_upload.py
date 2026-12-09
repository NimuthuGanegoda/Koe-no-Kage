from backend.core.audio_upload import audio_file_suffix


def test_audio_file_suffix_matches_browser_recording_mime_type():
    assert audio_file_suffix("audio/webm;codecs=opus", "recording.wav") == ".webm"
    assert audio_file_suffix("audio/mp4", "recording.wav") == ".mp4"


def test_audio_file_suffix_supports_legacy_wav_uploads():
    assert audio_file_suffix("audio/wav", "recording.wav") == ".wav"
    assert audio_file_suffix("application/octet-stream", "recording.wav") == ".wav"


def test_audio_file_suffix_rejects_non_audio_uploads():
    assert audio_file_suffix("application/pdf", "recording.pdf") is None
