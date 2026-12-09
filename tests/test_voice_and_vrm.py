from backend.providers.tts import voice_synth
from backend.providers.tts.voice_synth import VoiceProfile, VoiceSynthesizer
from backend.providers.vrm.vrm_controller import VRMController


def test_voice_synthesizer_skips_placeholder_reference(tmp_path):
    profile = VoiceProfile(
        ref_audio_path="REPLACE_WITH_ABSOLUTE_PATH_TO/character_files/voice_reference.wav",
        prompt_text="sample",
    )
    synth = VoiceSynthesizer(endpoint="http://127.0.0.1:9880/tts", profile=profile)

    assert synth.is_configured() is False
    assert synth.synthesize("Hello", tmp_path / "out.wav") is None


def test_voice_synthesizer_writes_wav_on_success(monkeypatch, tmp_path):
    class FakeResponse:
        content = b"RIFFfakewavbytes"

        def raise_for_status(self):
            return None

    captured = {}

    def fake_post(url, json, timeout):
        captured["url"] = url
        captured["json"] = json
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(voice_synth.requests, "post", fake_post)

    profile = VoiceProfile(
        text_lang="en",
        prompt_lang="en",
        ref_audio_path="/abs/voice_reference.wav",
        prompt_text="reference transcript",
    )
    synth = VoiceSynthesizer(endpoint="http://127.0.0.1:9880/tts", profile=profile, timeout=12.0)

    out_file = tmp_path / "reply.wav"
    result = synth.synthesize("Right here, right now.", out_file)

    assert result == str(out_file)
    assert out_file.read_bytes() == b"RIFFfakewavbytes"
    assert captured["url"] == "http://127.0.0.1:9880/tts"
    assert captured["json"]["ref_audio_path"] == "/abs/voice_reference.wav"
    assert captured["timeout"] == 12.0


def test_vrm_controller_maps_expressions():
    controller = VRMController()

    assert controller.update_vrm_state("How delightful, darling.")["expression"] == "joy"
    assert controller.update_vrm_state("Enough of that, bad boy.")["expression"] == "angry"
    assert controller.update_vrm_state("My my, what an unexpected turn.")["expression"] == "surprised"
    assert controller.update_vrm_state("How unfortunate.")["expression"] == "sorrow"
    assert controller.update_vrm_state("Proceed as planned.")["expression"] == "neutral"
