#!/usr/bin/env python3
"""Render the UI design sample for TS3 Blacklist Bypass (mirrors the Tk layout).

Requires Pillow and matplotlib (for the DejaVu fonts):
    python3 design/make_mockup.py design/ui-mockup.png
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("ui-mockup.png")
S = 2  # supersampling factor

import matplotlib

FONT_DIR = Path(matplotlib.__file__).parent / "mpl-data" / "fonts" / "ttf"
REGULAR = str(FONT_DIR / "DejaVuSans.ttf")
BOLD = str(FONT_DIR / "DejaVuSans-Bold.ttf")
MONO = str(FONT_DIR / "DejaVuSansMono.ttf")

BG = "#0f172a"
CARD = "#1e293b"
BORDER = "#334155"
TEXT = "#f8fafc"
MUTED = "#94a3b8"
DIM = "#64748b"
ACCENT = "#14b8a6"
LOG_BG = "#0b1220"
LOG_TEXT = "#cbd5e1"
OK = "#34d399"
ACCENT_TEXT = "#5eead4"
DOT_GREY = "#475569"

CW, CH = 720, 690
WX, WY, WW, WH = 50, 42, 620, 600

_font_cache = {}


def font(kind, px):
    key = (kind, round(px * S))
    if key not in _font_cache:
        path = {"r": REGULAR, "b": BOLD, "m": MONO}[kind]
        _font_cache[key] = ImageFont.truetype(path, round(px * S))
    return _font_cache[key]


def P(v):
    return round(v * S)


def text(draw, xy, s, kind, px, fill, anchor="la"):
    draw.text((P(xy[0]), P(xy[1])), s, font=font(kind, px), fill=fill, anchor=anchor)


def rrect(draw, box, radius, fill=None, outline=None, width=1):
    draw.rounded_rectangle(
        [P(box[0]), P(box[1]), P(box[2]), P(box[3])],
        radius=P(radius),
        fill=fill,
        outline=outline,
        width=max(1, P(width)) if outline else 0,
    )


def dot(draw, cx, cy, r, fill):
    draw.ellipse([P(cx - r), P(cy - r), P(cx + r), P(cy + r)], fill=fill)


def make_background():
    top = (8, 13, 26)
    bottom = (16, 28, 50)
    img = Image.new("RGB", (P(CW), P(CH)), top)
    d = ImageDraw.Draw(img)
    for y in range(P(CH)):
        t = y / max(1, P(CH) - 1)
        color = tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        d.line([(0, y), (P(CW), y)], fill=color)
    return img.convert("RGBA")


def build():
    canvas = make_background()

    # Soft drop shadow under the window
    shadow = Image.new("L", (P(CW), P(CH)), 0)
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle(
        [P(WX), P(WY + 14), P(WX + WW), P(WY + WH + 14)], radius=P(22), fill=200
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(P(22)))
    canvas.paste((2, 6, 16), mask=shadow)

    win = Image.new("RGBA", (P(WW), P(WH)), (0, 0, 0, 0))
    d = ImageDraw.Draw(win)

    # Window body with rounded corners
    rrect(d, (0, 0, WW, WH), 16, fill=BG)
    # Title bar (rounded top corners, flat bottom)
    rrect(d, (0, 0, WW, 36), 16, fill="#0b1220")
    d.rectangle([P(0), P(16), P(WW), P(36)], fill="#0b1220")
    d.line([(P(0), P(36)), (P(WW), P(36))], fill="#1e293b", width=P(1))
    for i, color in enumerate(("#f87171", "#fbbf24", "#34d399")):
        dot(d, 22 + i * 20, 18, 6, color)
    text(d, (WW / 2, 18), "TS3 Blacklist Bypass", "r", 12, MUTED, anchor="mm")

    # Header
    rrect(d, (24, 56, 72, 104), 12, fill=ACCENT)
    bolt = [(29, 8), (14, 27), (22, 27), (18, 40), (34, 21), (26, 21)]
    d.polygon([(P(24 + x), P(56 + y)) for x, y in bolt], fill="#ffffff")
    text(d, (86, 70), "TS3 Blacklist Bypass", "b", 23, TEXT, anchor="lm")
    text(
        d,
        (86, 92),
        "Fix TeamSpeak 3 blacklist errors and clear its cache in one click.",
        "r",
        12,
        MUTED,
        anchor="lm",
    )

    # Status card
    rrect(d, (24, 122, 596, 215), 12, fill=CARD, outline=BORDER, width=1)
    dot(d, 40, 144, 5, OK)
    text(d, (64, 144), "Hosts entries", "b", 13.3, TEXT, anchor="lm")
    text(d, (580, 144), "Active", "b", 12, OK, anchor="rm")

    dot(d, 40, 170, 5, DOT_GREY)
    text(d, (64, 170), "TeamSpeak 3 cache", "b", 13.3, TEXT, anchor="lm")
    text(d, (580, 170), "Empty", "b", 12, MUTED, anchor="rm")
    text(d, (40, 197), "Cache folder: ~/.ts3client/cache", "r", 10.7, MUTED, anchor="lm")

    # Primary button
    rrect(d, (24, 233, 596, 285), 10, fill=ACCENT)
    text(d, (310, 259), "Enable Bypass", "b", 19, "#ffffff", anchor="mm")

    # Secondary button
    rrect(d, (24, 293, 596, 329), 8, fill=CARD, outline=BORDER, width=1)
    text(d, (310, 311), "Remove Bypass Entries", "r", 13.3, LOG_TEXT, anchor="mm")

    # Log panel
    rrect(d, (24, 345, 596, 560), 10, fill=LOG_BG, outline=BORDER, width=1)
    lines = [
        ("20:41:02  Ready. Press Enable Bypass to start.", LOG_TEXT),
        ("20:41:06  Requesting admin access...", LOG_TEXT),
        ("20:41:09  Backup saved: /etc/hosts.bak", MUTED),
        ("20:41:09  Added 2 bypass entries to /etc/hosts.", OK),
        ("20:41:09  Cache cleared: /home/user/.ts3client/cache (12 files).", OK),
        ("20:41:09  Done. Restart TeamSpeak 3 to connect.", ACCENT_TEXT),
    ]
    y = 364
    for line in lines:
        msg, color = line
        text(d, (40, y), msg, "m", 12, color, anchor="lm")
        y += 21

    # Footer
    text(d, (24, 577), "Version 1.0.0", "r", 10.7, DIM, anchor="lm")
    text(d, (596, 577), "The system asks for your admin password.", "r", 10.7, DIM, anchor="rm")

    # Outline on top so the border stays crisp
    rrect(d, (0, 0, WW - 1, WH - 1), 16, outline=BORDER, width=1)

    canvas.alpha_composite(win, (P(WX), P(WY)))

    cd = ImageDraw.Draw(canvas)
    text(
        cd,
        (CW / 2, WY + WH + 24),
        "TS3 Blacklist Bypass  ·  UI design sample  ·  620 × 600",
        "r",
        12,
        DIM,
        anchor="mm",
    )

    final = canvas.resize((CW, CH), Image.LANCZOS).convert("RGB")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    final.save(OUT, "PNG", optimize=True)
    print("saved", OUT, final.size)


if __name__ == "__main__":
    build()
