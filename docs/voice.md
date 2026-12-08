# Talking in vc

[Back to the README](../README.md)

With `VOICE_MODE: voice` she listens in the vcs and calls she's in and talks back (`typing` goes back to just the
keyboard sounds, `off` turns voice off completely):

```
someone talks -> discord audio (decrypted, per person) -> she waits for them to stop -> whisper turns it into text
-> her model writes a short spoken answer (same persona, memory, mood and guards as in chat)
-> kokoro tts says it -> your rvc model turns it into her voice -> played in the vc
```

She always answers when her name comes up or it's just her and one other person, usually when she just spoke, and
otherwise now and then (`VOICE_SPEAK_CHIME`). Ignored and blocked people aren't listened to. Her typing sounds pause
while she talks, and what was said out loud shows up in her notes when she types in that server's chat.

The audio models run in a separate process, `tools/voice_server.py`, in the python env of your
[Applio](https://github.com/IAHispano/Applio) install (it already has torch, rvc, faiss and transformers):

1. Set `applio`, `voice_model` (the `.safetensors` or applio `.pth`) and `voice_index` in `config/paths.yaml`.
   A `.safetensors` is converted to an applio checkpoint next to it on first start.
2. Install kokoro into Applio's env once: `<Applio>\env\python.exe -m pip install kokoro`
3. Start it and leave it running (the first start downloads kokoro and whisper, and warms up):

```
<Applio>\env\python.exe tools\voice_server.py
```

She hears with whisper large-v3-turbo (about 1.6 GB of vram, close to whisper's biggest model in accuracy and much
faster). `--stt-model openai/whisper-small` uses a smaller one on a small gpu. With each bit of speech she sends the
names of everyone in the call and her own names along as a hint, so whisper spells them right ("mitski", not "mitzi"),
and loops whisper makes up on noise ("you you you you", "thank you for watching", "subtitles by...") are cut or
dropped. Hearing and speaking have their own locks, so she can hear someone while she's still talking. A longer
answer is said a sentence or two at a time: the first one plays while the next is still being made, so she starts
talking sooner.

Useful flags: `--stt-language en` (stops whisper guessing the language), `--tts-device cpu` (kokoro is small),
`--pitch`, `--index-rate`, `--protect`,
`--f0`, `--no-rvc` (plain kokoro voice). `VOICE_SPEAK_VOICE`, `VOICE_SPEAK_PITCH` and `VOICE_SPEAK_SPEED` in
`mitski.yaml` pick the kokoro voice, the rvc pitch shift (0 for a female kokoro voice, about +12 for a male one) and
her speed. The log warns at startup if the voice server isn't answering.
