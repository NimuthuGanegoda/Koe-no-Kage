# Voice Reference Assets

Place your custom voice reference WAV clip here for GPT-SoVITS synthesis—for example:

```text
character_files/voice_reference.wav
```

Then update `tts_config` in [configs/character_config.yaml](../configs/character_config.yaml):

```yaml
tts_config:
  text_lang: en
  prompt_lang: en
  ref_audio_path: "/absolute/path/to/Koe-no-Kage/character_files/voice_reference.wav"
  prompt_text: "Exact transcript of your 3-10 second reference clip."
```

Tips for crisp synthesis:
- Keep the reference clip between 3 and 10 seconds with minimal background noise and no long silences.
- Match `prompt_text` word-for-word to what is spoken in the clip.
- If `ref_audio_path` is left as a placeholder or GPT-SoVITS is offline, Koe-no-Kage degrades gracefully to text-only replies.
