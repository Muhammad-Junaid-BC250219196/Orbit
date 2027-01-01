"""Run the offline speech engine in an isolated process (global callback state)."""

import ctypes as c
import json
import sys
from pathlib import Path

import espeakng_loader as engine


def narrate():
    voice, lines = json.load(sys.stdin)
    lib = engine.load_library()
    rate = lib.espeak_Initialize(
        2, 0, str(Path(engine.get_data_path()).parent).encode(), 0
    )
    if rate != 22050 or lib.espeak_SetVoiceByName(voice.encode()):
        raise ValueError("Speech voice unavailable")
    lib.espeak_SetParameter(1, 158, 0)
    parts: list[bytes] = []

    @c.CFUNCTYPE(c.c_int, c.c_void_p, c.c_int, c.c_void_p)
    def receive(samples, count, events):
        if samples and count:
            parts.append(c.string_at(samples, count * 2))
        return 0

    lib.espeak_SetSynthCallback(receive)
    for i, text in enumerate(lines):
        raw = text.encode() + b"\x00"
        parts.clear()
        if (
            lib.espeak_Synth(raw, c.c_size_t(len(raw)), 0, 1, 0, 1, None, None)
            or not parts
        ):
            raise ValueError("Speech failed")
        Path(f"{i}.pcm").write_bytes(b"".join(parts))


if __name__ == "__main__":
    narrate()
