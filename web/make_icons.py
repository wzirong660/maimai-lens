#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate the PWA icons (dark rounded rhythm-game badge + 舞)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
OUT = HERE / "icons"

CJK_FONT = "/System/Library/Fonts/Hiragino Sans GB.ttc"  # index 2 = W6
LATIN_FONT = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"


def make_icon(size: int = 512) -> Image.Image:
    scale = 4
    s = size * scale
    yy, xx = np.mgrid[0:s, 0:s].astype(np.float32)
    base = np.array([11.0, 13.0, 19.0], dtype=np.float32)
    pink = np.array([255.0, 79.0, 139.0], dtype=np.float32)
    blue = np.array([103.0, 201.0, 255.0], dtype=np.float32)
    amber = np.array([255.0, 176.0, 92.0], dtype=np.float32)

    def glow(cx: float, cy: float, radius: float, strength: float) -> np.ndarray:
        d = np.sqrt((xx - cx * s) ** 2 + (yy - cy * s) ** 2) / (radius * s)
        return np.clip(1.0 - d, 0.0, 1.0) ** 2 * strength

    arr = np.zeros((s, s, 3), dtype=np.float32) + base
    g1 = glow(0.18, 0.12, 0.62, 0.42)[..., None]
    g2 = glow(0.88, 0.82, 0.58, 0.30)[..., None]
    g3 = glow(0.55, 1.02, 0.46, 0.14)[..., None]
    arr = arr * (1.0 - g1) + pink * g1
    arr = arr * (1.0 - g2) + blue * g2
    arr = arr * (1.0 - g3) + amber * g3
    # Gentle top-to-bottom darkening keeps the badge grounded.
    vignette = 1.0 - 0.20 * (yy / s) ** 2
    arr *= vignette[..., None]
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")

    draw = ImageDraw.Draw(img)
    cx = cy = s * 0.47

    # Rhythm-game rings.
    ring_r = s * 0.315
    draw.ellipse(
        [cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r],
        outline=(255, 79, 139),
        width=max(2, int(s * 0.022)),
    )
    inner_r = s * 0.255
    draw.ellipse(
        [cx - inner_r, cy - inner_r, cx + inner_r, cy + inner_r],
        outline=(255, 255, 255, 255),
        width=max(1, int(s * 0.006)),
    )
    outer_r = s * 0.365
    draw.arc(
        [cx - outer_r, cy - outer_r, cx + outer_r, cy + outer_r],
        start=205,
        end=335,
        fill=(103, 201, 255),
        width=max(2, int(s * 0.014)),
    )
    # Small orbiting dots.
    for angle, color, dot in ((38, (255, 198, 109), 0.019), (152, (103, 201, 255), 0.014),
                              (270, (255, 134, 171), 0.016)):
        import math

        dx = math.cos(math.radians(angle)) * outer_r
        dy = math.sin(math.radians(angle)) * outer_r
        r = s * dot
        draw.ellipse([cx + dx - r, cy + dy - r, cx + dx + r, cy + dy + r], fill=color)

    # The 舞 glyph: a soft dark-pink drop shadow, then warm white.
    font = ImageFont.truetype(CJK_FONT, int(s * 0.45), index=2)
    draw.text((cx + s * 0.012, cy + s * 0.016), "舞", font=font,
              fill=(126, 22, 62), anchor="mm")
    draw.text((cx, cy), "舞", font=font, fill=(248, 243, 255), anchor="mm")

    # Wordmark under the badge.
    latin = ImageFont.truetype(LATIN_FONT, int(s * 0.058))
    word = "maimai"
    draw.text((s * 0.5, s * 0.855), word, font=latin,
              fill=(255, 134, 171), anchor="mm")

    out = img.resize((size, size), Image.LANCZOS)
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    master = make_icon(512)
    master.save(OUT / "icon-512.png", optimize=True)
    for name, size in (
        ("icon-192.png", 192),
        ("apple-touch-icon.png", 180),
        ("favicon-32.png", 32),
    ):
        master.resize((size, size), Image.LANCZOS).save(OUT / name, optimize=True)
        print("wrote", OUT / name)


if __name__ == "__main__":
    main()
