"""Original animated typography, procedural illustrations and local sound design."""

import io
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import wave
from array import array
from functools import lru_cache
from math import cos, pi, sin
from pathlib import Path

from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image, ImageColor, ImageDraw, ImageFont

FPS = 24
RATE = 22050
STYLES = {
    "aurora": ("#0c0b23", "#382070", "#ffffff", "#a8fff1", "#8665ff"),
    "paper": ("#fff5df", "#ffdca6", "#292036", "#bb3518", "#fb9051"),
    "tide": ("#02262c", "#075654", "#f5fff3", "#dcff67", "#10cda3"),
}


@lru_cache(maxsize=90)
def font(size, weight=800):
    f = ImageFont.truetype(str(Path(__file__).with_name("Manrope.ttf")), size)
    f.set_variation_by_axes([weight])
    return f


def mix(a, b, u):
    return tuple(round(x + (y - x) * u) for x, y in zip(a, b))


def layout(text, height):
    for size in range(80, 19, -2):
        f = font(size)
        rows = [""]
        for word in text.split():
            trial = (rows[-1] + " " + word).strip()
            if f.getlength(word) > 595:
                break
            if f.getlength(trial) > 595:
                rows.append(word)
            else:
                rows[-1] = trial
        else:
            if len(rows) * size * 1.23 < height * 0.365:
                return rows, size
    raise ValueError("Shorten your headline")


def background(h, palette, brand):
    base, halo, ink, accent, _ = palette
    img = Image.new("RGB", (72, h // 10))
    for y in range(img.height):
        for x in range(72):
            img.putpixel(
                (x, y),
                mix(base, halo, max(0, 1 - math.hypot(x - 44, y - h * 0.033) / 53)),
            )
    img = img.resize((720, h), Image.Resampling.BICUBIC)
    d = ImageDraw.Draw(img)
    top = 85 if h == 1280 else 48
    for x in range(60, 668, 30):
        for y in range(top + 65, int(h * 0.53), 30):
            d.point((x, y), mix(base, ink, 0.38))
    for j in range(3):
        d.rounded_rectangle(
            (60 + 10 * j, top - 6 * j, 66 + 10 * j, top + 14), 3, fill=accent
        )
    label = brand.strip()
    while font(24).getlength(label) > 445:
        label = label[:-2] + "…"
    d.text((103, top), label, anchor="lm", font=font(24), fill=ink)
    return img


def art(draw, mode, phase, h, palette):
    base, halo, ink, a, b = palette
    center = h * 0.326
    radius = min(218, h * 0.186)
    for j in range(86):
        u = j / 85
        t = u * 2 * pi + phase
        col = mix(b, a, 0.5 + 0.5 * cos(t - 1.9))
        if mode == 0:
            # Tilted cross sections of a twisted torus
            x = 360 + radius * 0.87 * cos(t)
            y = center + radius * 0.52 * sin(t) - 0.36 * (x - 360)
            angle = t * 2 + phase
            w = radius * (0.38 + 0.16 * sin(t * 3 - phase))
            points = [
                (
                    x + w * cos(k) * cos(angle) - radius * 0.39 * sin(k) * sin(angle),
                    y + w * cos(k) * sin(angle) + radius * 0.39 * sin(k) * cos(angle),
                )
                for k in (i * pi / 20 for i in range(41))
            ]
            draw.polygon(points, fill=mix(halo, b, 0.35), outline=col, width=3)
        elif mode == 1:
            r = radius * (1.02 - 0.85 * u)
            angle = u * 1.7 + phase * 0.6
            points = [
                (
                    360 + r * cos(angle + i * pi / 2) + radius * (u - 0.5) * 0.66,
                    center + r * sin(angle + i * pi / 2),
                )
                for i in range(4)
            ]
            draw.polygon(points, fill=mix(base, b, 0.3 * u), outline=col, width=2)
        else:
            r = radius * (0.93 + 0.18 * sin(t * 5 + phase))
            draw.line(
                (
                    360 + radius * 0.31 * cos(t + 0.5),
                    center + radius * 0.31 * sin(t + 0.5),
                    360 + r * cos(t),
                    center + r * sin(t),
                ),
                fill=col,
                width=6,
            )
    x = 360 + 1.18 * radius * cos(phase + 2.6)
    y = center + 0.76 * radius * sin(phase + 2.6)
    draw.polygon(
        [
            (
                x + cos(i * pi / 4) * (22 if i % 2 == 0 else 5),
                y + sin(i * pi / 4) * (22 if i % 2 == 0 else 5),
            )
            for i in range(8)
        ],
        fill=ink,
    )


def scene(brand, text, index, total, h, style):
    palette = [ImageColor.getrgb(v) for v in STYLES[style]]
    base, halo, ink, accent, _ = palette
    img = background(h, palette, brand)
    rows, size = layout(text, h)
    d = ImageDraw.Draw(img)
    d.text(
        (660, 85 if h == 1280 else 48),
        f"{index + 1:02} / {total:02}" if total > 1 else "↗",
        font=font(22),
        fill=ink,
        anchor="rm",
    )
    layers = []
    for i, row in enumerate(rows):
        layer = Image.new("RGBA", (615, int(size * 1.5)))
        ImageDraw.Draw(layer).text(
            (1, 3),
            row,
            font=font(size),
            anchor="lt",
            fill=accent if i == len(rows) - 1 else ink,
        )
        layers.append(layer)

    def frame(progress):
        out = img.copy()
        draw = ImageDraw.Draw(out)
        art(draw, (index + list(STYLES).index(style)) % 3, progress * 1.45, h, palette)
        for i, layer in enumerate(layers):
            delay = i * 0.12 / len(rows)
            lift = round(42 * (1 - min(1, max(0, (progress - delay) / 0.15))) ** 3)
            out.paste(layer, (60, int(h * 0.55 + size * 1.21 * i) + lift), layer)
        y = int(h * 0.925)
        draw.rounded_rectangle((60, y, 660, y + 5), 2, fill=mix(ink, base, 0.2))
        draw.rounded_rectangle(
            (60, y, 60 + 600 * (index + progress) / total, y + 5), 2, fill=accent
        )
        if index and progress < 0.07:
            draw.rectangle((0, 0, 720 * (1 - progress / 0.07) ** 3, h), fill=accent)
        return out

    return frame


def soundtrack(tmp, lines, voice, effects, recording):
    clips = [b""] * len(lines)
    if voice == "custom":
        if not recording or recording.size > 3400000:
            raise ValueError("Upload a short WAV")
        try:
            with wave.open(io.BytesIO(recording.read()), "rb") as audio:
                if audio.getparams()[:3] != (1, 2, RATE):
                    raise ValueError("Unsupported PCM format")
                pcm = audio.readframes(RATE * 45 + 1)
        except (wave.Error, EOFError) as error:
            raise ValueError("Invalid WAV") from error
        if not len(lines) * RATE * 3 <= len(pcm) <= 90 * RATE:
            raise ValueError("Recording length")
        step = len(pcm) // (2 * len(lines)) * 2
        clips = [pcm[i * step : (i + 1) * step] for i in range(len(lines))]
    elif voice != "off":
        if voice not in ("en-us", "en-gb"):
            raise ValueError("Unknown voice")
        subprocess.run(
            [sys.executable, str(Path(__file__).with_name("speech.py").resolve())],
            cwd=tmp,
            env={
                **os.environ,
                "PYTHONPATH": os.pathsep.join(
                    os.path.abspath(p) for p in sys.path if p
                ),
            },
            input=json.dumps([voice, lines]).encode(),
            check=True,
            timeout=15,
        )
        clips = [(tmp / f"{i}.pcm").read_bytes() for i in range(len(lines))]
    frames: list[int] = []
    track = array("h")
    rng = random.Random(7)
    for i, clip in enumerate(clips):
        start = len(track)
        if voice == "custom":
            track.extend(array("h", clip))
        else:
            track.extend([0] * (RATE // 4))
            track.extend(array("h", clip))
        count = math.ceil(len(track) * FPS / RATE) - sum(frames)
        if voice != "custom":
            count = max(4 * FPS, count + 10)
        frames.append(count)
        if sum(frames) > 60 * FPS:
            raise ValueError("Shorten narration")
        if voice != "custom":
            track.extend([0] * (round(sum(frames) * RATE / FPS) - len(track)))
        if effects:
            noise = 0.0
            for j in range(int(0.44 * RATE)):
                t = j / RATE
                noise = 0.84 * noise + 0.16 * rng.uniform(-1, 1)
                whoosh = 10000 * noise * sin(pi * t / 0.44) ** 2
                impact = 3900 * sin(2 * pi * (118 * t - 94 * t * t)) * math.exp(-13 * t)
                track[start + j] = max(
                    -32768, min(32767, int(track[start + j] + whoosh + impact))
                )
    (tmp / "mix.raw").write_bytes(track.tobytes())
    return frames


def render(
    brand,
    script,
    video,
    style="aurora",
    voice="en-us",
    effects=True,
    shape="portrait",
    recording=None,
):
    lines = [s.strip() for s in script.splitlines() if s.strip()]
    if (
        not lines
        or len(lines) > 6
        or any(len(s) > 200 for s in lines)
        or style not in STYLES
    ):
        raise ValueError("Use 1–6 short scenes")
    if not video:
        h = {"portrait": 900, "square": 720, "story": 1280}[
            shape if shape in ("portrait", "square", "story") else "portrait"
        ]
        img = scene(brand, script, 0, 1, h, style)(1)
        buf = io.BytesIO()
        img.resize((1080, h * 3 // 2), Image.Resampling.LANCZOS).save(
            buf, "JPEG", quality=94
        )
        return buf.getvalue()
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        frames = soundtrack(tmp, lines, voice, effects, recording)
        target = tmp / "reel.mp4"
        cap = int(23500 * FPS / sum(frames))
        cmd = [
            get_ffmpeg_exe(),
            "-loglevel",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            "720x1280",
            "-r",
            str(FPS),
            "-i",
            "-",
            "-f",
            "s16le",
            "-ar",
            str(RATE),
            "-ac",
            "1",
            "-i",
            str(tmp / "mix.raw"),
            "-c:a",
            "aac",
            "-b:a",
            "64k",
            "-c:v",
            "libx264",
            "-threads",
            "2",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "21",
            "-maxrate",
            f"{cap - 70}k",
            "-bufsize",
            f"{cap}k",
            "-movflags",
            "+faststart",
            str(target),
        ]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            assert proc.stdin
            try:
                for i, count in enumerate(frames):
                    draw = scene(brand, lines[i], i, len(lines), 1280, style)
                    for j in range(count):
                        proc.stdin.write(draw(j / (count - 1)).tobytes())
                proc.stdin.close()
                if proc.wait(timeout=25):
                    raise ValueError("Encoding failed")
            finally:
                if proc.poll() is None:
                    proc.kill()
        return target.read_bytes()
