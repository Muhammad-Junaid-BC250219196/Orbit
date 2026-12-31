"""Render silent vertical editorial cards from user-reviewed copy."""

import io
import subprocess
import tempfile
from pathlib import Path

from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image, ImageDraw, ImageFont


def card(brand, text, index, total):
    img = Image.new("RGB", (720, 1280), ["#181632", "#143537", "#35204b"][index % 3])
    d = ImageDraw.Draw(img)
    accent = ["#b6a5ff", "#72e6b5", "#ffac99"][index % 3]
    d.ellipse((300, -450, 950, 200), outline=accent, width=4)
    d.ellipse((345, -405, 905, 155), outline=accent, width=4)
    font = ImageFont.load_default
    d.text((65, 197), brand[:28], font=font(32), fill=accent)
    d.text((65, 290), f"{index + 1:02}   /   {total:02}", font=font(26), fill="white")
    for size in range(62, 21, -2):
        f = font(size)
        lines = [""]
        for word in text.split():
            if d.textlength(word, font=f) > 570:
                break
            candidate = (lines[-1] + " " + word).strip()
            if d.textlength(candidate, font=f) > 570:
                lines.append(word)
            else:
                lines[-1] = candidate
        else:
            if len(lines) * size * 1.3 < 600:
                break
    else:
        raise ValueError("Use shorter words or fewer lines.")
    d.multiline_text(
        (65, 410), "\n".join(lines), font=f, fill="#ffffff", spacing=size // 4
    )
    d.rectangle((65, 1060, 655, 1068), fill="#57536b")
    d.rectangle((65, 1060, 65 + 590 * (index + 1) // total, 1068), fill=accent)
    return img


def render(brand, script, video):
    lines = [s.strip() for s in script.splitlines() if s.strip()]
    if not lines or len(lines) > 6 or any(len(s) > 200 for s in lines):
        raise ValueError("Enter 1–6 scenes, up to 200 characters each.")
    if not video:
        buf = io.BytesIO()
        card(brand, script, 0, 1).save(buf, "JPEG", quality=92)
        return buf.getvalue()
    with tempfile.TemporaryDirectory() as tmp:
        for i, line in enumerate(lines):
            card(brand, line, i, len(lines)).save(Path(tmp) / f"{i}.png")
        target = Path(tmp) / "reel.mp4"
        subprocess.run(
            [
                get_ffmpeg_exe(),
                "-loglevel",
                "error",
                "-framerate",
                "1/4",
                "-i",
                tmp + "/%d.png",
                "-vf",
                "zoompan=z='1+0.0005*mod(on,96)':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=96:s=720x1280:fps=24,format=yuv420p",
                "-c:v",
                "libx264",
                "-threads",
                "2",
                "-preset",
                "veryfast",
                "-movflags",
                "+faststart",
                str(target),
            ],
            timeout=75,
            check=True,
        )
        return target.read_bytes()
