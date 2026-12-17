#!/usr/bin/env python3
"""
Orion Ascend Media - Personalized Christmas Card Video Fulfillment Script

Composites a personalized gold-on-midnight keepsake closing card onto the
pre-rendered Jingle Bells Village 1080p60 master without touching Blender.

Security / text-safety design:
  - Customer text NEVER enters FFmpeg filter strings or shell commands.
  - All typography is rendered via Pillow into an RGBA PNG inside a private
    temporary directory, then composited by FFmpeg using fixed filter paths
    with shell=False.
  - Control characters, bidi overrides, and zero-width characters are stripped.
  - Heart symbols (red heart / black heart suit) are rendered as crisp vector
    glyphs so they never turn into missing-glyph tofu boxes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
import tempfile
import time
import unicodedata
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

DEFAULT_MASTER = Path(
    "/home/orion/work/day4-jingle-bells-village/jingle_bells_village_1080p60.mp4"
)
DEFAULT_FONT_DIR = Path("/home/orion/work/oam-christmas-card-experiment/fonts")

# Observatory Gold-on-Midnight palette (matches orionaimedia.com DESIGN.md)
COLOR_MIDNIGHT = (5, 10, 31)
COLOR_MIDNIGHT_ELEVATED = (9, 18, 43)
COLOR_GOLD = (232, 180, 92)
COLOR_GOLD_LIGHT = (253, 215, 139)
COLOR_GOLD_DEEP = (179, 132, 42)
COLOR_CREAM = (254, 242, 202)
COLOR_CREAM_MUTED = (210, 201, 175)
COLOR_HEART = (224, 96, 96)

VIDEO_W = 1080
VIDEO_H = 1920
VIDEO_FPS = 60

# Timing constants (seconds) tuned to Jingle Bells Village 34.0s master:
# Tree ignites at 30.25s; chime shimmer settles around 32.4s.
# Extended +2.0s hold (41.0s total) for unhurried closing dedication reading.
MASTER_CUT_SEC = 33.80
HOLD_EXTRA_SEC = 7.20
TOTAL_SEC = MASTER_CUT_SEC + HOLD_EXTRA_SEC  # 41.00s total
CARD_FADE_IN_START = 32.35
CARD_FADE_IN_DUR = 1.05
END_FADE_OUT_START = 39.90
END_FADE_OUT_DUR = 1.10

HEART_PATTERN = re.compile(r"(?:\u2764\ufe0f?|\u2665\ufe0f?|\U0001f496|\U0001f49b|\U0001f90d)")
BIDI_AND_ZW_PATTERN = re.compile(
    r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]"
)
LONG_DASH_PATTERN = re.compile(r"[\u2013\u2014\u2015]")


@dataclass(frozen=True)
class CardCopy:
    recipient: str
    sender: str
    message: str = ""
    greeting: str = "Merry Christmas,"
    season: str = "CHRISTMAS 2026"
    sender_heart: bool = False
    recipient_heart: bool = False
    message_heart: bool = False


@dataclass(frozen=True)
class CardLayout:
    season_font: ImageFont.FreeTypeFont
    greeting_font: ImageFont.FreeTypeFont
    greeting_lines: list[str]
    recipient_font: ImageFont.FreeTypeFont
    recipient_lines: list[str]
    msg_font: ImageFont.FreeTypeFont | None
    msg_lines: list[str]
    sender_font: ImageFont.FreeTypeFont
    sender_lines: list[str]
    footer_font: ImageFont.FreeTypeFont
    card_left: int
    card_right: int
    card_top: int
    card_bottom: int
    pad_top: int
    pad_bottom: int
    star_gap: int
    season_gap: int
    greeting_line_mult: float
    recipient_line_mult: float
    msg_line_mult: float
    sender_line_mult: float
    divider_top_gap: int
    divider_bottom_gap: int
    msg_bottom_gap: int


MAX_CARD_BOTTOM = 772
MIN_CARD_TOP = 56
MAX_CARD_HEIGHT = MAX_CARD_BOTTOM - MIN_CARD_TOP


def sanitize_text(
    raw: str | None,
    *,
    max_len: int,
    field_name: str,
    required: bool = False,
    detect_heart: bool = False,
) -> tuple[str, bool]:
    """Normalize and sanitize untrusted customer input safely for typography."""
    if raw is None:
        raw = ""
    if not isinstance(raw, str):
        raise ValueError(f"{field_name} must be a string")

    text = unicodedata.normalize("NFC", raw)
    has_heart = bool(HEART_PATTERN.search(text)) if detect_heart else False
    if detect_heart:
        text = HEART_PATTERN.sub(" ", text)

    # Strip control chars, bidi overrides, zero-width chars, and stray emoji not in Latin fonts
    text = BIDI_AND_ZW_PATTERN.sub("", text)
    text = LONG_DASH_PATTERN.sub("-", text)

    cleaned_chars: list[str] = []
    for ch in text:
        cat = unicodedata.category(ch)
        if cat.startswith("C"):
            cleaned_chars.append(" ")
            continue
        # Drop supplementary-plane symbols/emoji and BMP dingbats/pictographs unsupported by Latin serif fonts
        if ord(ch) > 0xFFFF:
            continue
        if cat == "So" and ch not in {"©", "®", "™", "°", "§", "•", "·"}:
            continue
        # Drop variation selectors
        if 0xFE00 <= ord(ch) <= 0xFE0F:
            continue
        cleaned_chars.append(ch)

    cleaned = re.sub(r"\s+", " ", "".join(cleaned_chars)).strip()

    if required and not cleaned:
        raise ValueError(f"{field_name} is required and cannot be empty")
    if len(cleaned) > max_len:
        raise ValueError(
            f"{field_name} exceeds maximum length of {max_len} characters (got {len(cleaned)})"
        )
    return cleaned, has_heart


def build_card_copy(
    *,
    recipient: str,
    sender: str,
    message: str = "",
    greeting: str = "Merry Christmas,",
    season: str = "Christmas 2026",
) -> CardCopy:
    clean_recipient, recipient_heart = sanitize_text(
        recipient, max_len=60, field_name="recipient", required=True, detect_heart=True
    )
    clean_sender, sender_heart = sanitize_text(
        sender, max_len=60, field_name="sender", required=True, detect_heart=True
    )
    clean_message, message_heart = sanitize_text(
        message, max_len=140, field_name="message", required=False, detect_heart=True
    )
    clean_greeting, _ = sanitize_text(
        greeting, max_len=40, field_name="greeting", required=True, detect_heart=False
    )
    clean_season, _ = sanitize_text(
        season, max_len=32, field_name="season", required=True, detect_heart=False
    )

    return CardCopy(
        recipient=clean_recipient,
        sender=clean_sender,
        message=clean_message,
        greeting=clean_greeting,
        season=clean_season.upper(),
        sender_heart=sender_heart,
        recipient_heart=recipient_heart,
        message_heart=message_heart,
    )


def load_font(path: Path, size: int, weight: int | None = None) -> ImageFont.FreeTypeFont:
    if not path.exists():
        raise FileNotFoundError(f"Required font file missing: {path}")
    font = ImageFont.truetype(str(path), size)
    if weight is not None:
        try:
            axes = font.get_variation_axes()
            if len(axes) == 1:
                font.set_variation_by_axes([weight])
            elif len(axes) == 2:
                # IBMPlexSans has [Weight, Width]
                font.set_variation_by_axes([weight, 100])
        except Exception:
            pass
    return font


def verify_font_glyphs(
    font: ImageFont.FreeTypeFont,
    text: str,
    *,
    field_name: str,
) -> None:
    """
    Fail closed if any non-whitespace character falls back to the font's missing-glyph
    (.notdef) shape (for example CJK or Arabic characters in a Latin serif font).
    """
    notdef_mask = bytes(font.getmask("\uffff"))
    unsupported: list[str] = []
    for ch in text:
        if ch.isspace():
            continue
        ch_mask = bytes(font.getmask(ch))
        if ch_mask == notdef_mask:
            if ch not in unsupported:
                unsupported.append(ch)
    if unsupported:
        sample = "".join(unsupported[:8])
        raise ValueError(
            f"{field_name} contains character(s) unsupported by the card font ({sample!r}); "
            "only English and Latin-alphabet characters are supported."
        )


def measure_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def split_oversized_word(
    draw: ImageDraw.ImageDraw,
    word: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
) -> list[str]:
    """Split a single word wider than max_width into bounded chunks without losing characters."""
    chunks: list[str] = []
    chunk = ""
    for ch in word:
        tw, _ = measure_text(draw, chunk + ch, font)
        if tw <= max_width or not chunk:
            chunk += ch
        else:
            chunks.append(chunk)
            chunk = ch
    if chunk:
        chunks.append(chunk)
    return chunks


def wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
) -> list[str]:
    """Wrap text so EVERY emitted line fits within max_width and ZERO characters are dropped."""
    words = text.split(" ")
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = word if not current else f"{current} {word}"
        w, _ = measure_text(draw, candidate, font)
        if w <= max_width:
            current = candidate
            continue

        if current:
            lines.append(current)
            current = ""

        word_w, _ = measure_text(draw, word, font)
        if word_w <= max_width:
            current = word
        else:
            chunks = split_oversized_word(draw, word, font, max_width)
            lines.extend(chunks[:-1])
            current = chunks[-1]

    if current:
        lines.append(current)
    return lines


def fit_lines(
    draw: ImageDraw.ImageDraw,
    text: str,
    font_path: Path,
    *,
    start_size: int,
    min_size: int,
    weight: int,
    max_width: int,
    max_lines: int,
    field_name: str = "text",
) -> tuple[ImageFont.FreeTypeFont, list[str]]:
    """
    Fit text cleanly inside max_width and max_lines without ever silently clipping or
    discarding characters. Tries down to min_size (and falls back to smaller readable sizes
    down to 22px for extreme edge cases like 60 consecutive wide capitals); raises explicit
    ValueError if text still cannot fit.
    """
    floor_size = min(min_size, 22)
    for size in range(start_size, floor_size - 1, -2):
        font = load_font(font_path, size, weight=weight)
        lines = wrap_text(draw, text, font, max_width)
        if len(lines) <= max_lines and all(measure_text(draw, ln, font)[0] <= max_width for ln in lines):
            return font, lines

    raise ValueError(
        f"{field_name} cannot fit within {max_lines} lines at {max_width}px width without truncation"
    )


def draw_tracked_centered(
    draw: ImageDraw.ImageDraw,
    text: str,
    center_x: int,
    y: int,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int, int],
    tracking: int = 8,
) -> int:
    widths = [measure_text(draw, ch, font)[0] for ch in text]
    total_w = sum(widths) + tracking * max(0, len(text) - 1)
    x = int(center_x - total_w / 2)
    max_h = 0
    for ch, cw in zip(text, widths):
        draw.text((x, y), ch, font=font, fill=fill)
        _, ch_h = measure_text(draw, ch, font)
        max_h = max(max_h, ch_h)
        x += cw + tracking
    return max_h


def draw_eight_point_star(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    outer_r: float,
    inner_r: float,
    fill: tuple[int, int, int, int],
) -> None:
    pts: list[tuple[float, float]] = []
    for i in range(16):
        angle = -math.pi / 2 + i * (math.pi / 8)
        r = outer_r if i % 2 == 0 else inner_r
        if i % 4 == 2:
            r = outer_r * 0.66
        pts.append((cx + math.cos(angle) * r, cy + math.sin(angle) * r))
    draw.polygon(pts, fill=fill)


def draw_vector_heart(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    size: float,
    fill: tuple[int, int, int, int],
) -> None:
    """Draw a smooth symmetric heart polygon centered at (cx, cy)."""
    pts: list[tuple[float, float]] = []
    steps = 48
    scale = size / 32.0
    for i in range(steps):
        t = (2.0 * math.pi * i) / steps
        hx = 16.0 * (math.sin(t) ** 3)
        hy = -(
            13.0 * math.cos(t)
            - 5.0 * math.cos(2.0 * t)
            - 2.0 * math.cos(3.0 * t)
            - math.cos(4.0 * t)
        )
        pts.append((cx + hx * scale, cy + hy * scale))
    draw.polygon(pts, fill=fill)


def draw_soft_shadow_text(
    base_img: Image.Image,
    pos: tuple[float, float],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int, int],
    shadow_alpha: int = 165,
) -> None:
    draw = ImageDraw.Draw(base_img)
    x, y = pos
    draw.text((x, y + 3), text, font=font, fill=(3, 6, 18, shadow_alpha))
    draw.text((x, y), text, font=font, fill=fill)


def compute_card_layout(
    mdraw: ImageDraw.ImageDraw,
    copy: CardCopy,
    font_dir: Path = DEFAULT_FONT_DIR,
) -> CardLayout:
    """
    Compute typography and card geometry within a strict combined height budget so
    every valid dedication (including max-length 60/140/60 inputs) fits cleanly
    above the glowing Christmas tree star (y ~ 780) without truncation.
    """
    serif_reg = font_dir / "CormorantGaramond-Regular.ttf"
    serif_ital = font_dir / "CormorantGaramond-Italic.ttf"
    sans_reg = font_dir / "IBMPlexSans-Regular.ttf"

    card_left = 68
    card_right = VIDEO_W - 68
    card_w = card_right - card_left
    inner_max_w = card_w - 104

    season_font = load_font(sans_reg, 22, weight=600)
    verify_font_glyphs(season_font, copy.season, field_name="season")
    footer_font = load_font(sans_reg, 20, weight=500)

    # First pass (scale=1.0) preserves the exact approved editorial proportions;
    # tighter tiers activate only when combined multi-line copy would touch the tree star.
    tiers = [
        (1.00, 48, 38, 35, 35, 1.12, 1.08, 1.24, 1.16, 15, 20, 16),
        (0.88, 40, 32, 30, 30, 1.08, 1.04, 1.18, 1.12, 12, 16, 12),
        (0.76, 34, 28, 26, 26, 1.04, 1.02, 1.14, 1.08, 10, 14, 10),
        (0.66, 28, 24, 24, 24, 1.02, 1.00, 1.10, 1.06, 8, 12, 8),
        (0.56, 24, 20, 22, 22, 1.00, 1.00, 1.06, 1.04, 8, 10, 6),
    ]

    for (
        scale,
        pad_top,
        pad_bottom,
        star_gap,
        season_gap,
        g_mult,
        r_mult,
        m_mult,
        s_mult,
        div_top,
        div_bot,
        msg_bot,
    ) in tiers:
        greeting_font, greeting_lines = fit_lines(
            mdraw,
            copy.greeting,
            serif_ital,
            start_size=max(26, int(round(54 * scale))),
            min_size=max(24, int(round(40 * scale))),
            weight=500,
            max_width=inner_max_w,
            max_lines=1,
            field_name="greeting",
        )
        verify_font_glyphs(greeting_font, copy.greeting, field_name="greeting")

        recipient_font, recipient_lines = fit_lines(
            mdraw,
            copy.recipient,
            serif_reg,
            start_size=max(30, int(round(82 * scale))),
            min_size=max(24, int(round(46 * scale))),
            weight=600,
            max_width=inner_max_w - (44 if copy.recipient_heart else 0),
            max_lines=3,
            field_name="recipient",
        )
        verify_font_glyphs(recipient_font, copy.recipient, field_name="recipient")

        msg_font = None
        msg_lines: list[str] = []
        if copy.message:
            msg_font, msg_lines = fit_lines(
                mdraw,
                copy.message,
                serif_ital,
                start_size=max(26, int(round(48 * scale))),
                min_size=max(22, int(round(36 * scale))),
                weight=600,
                max_width=inner_max_w - 8 - (38 if copy.message_heart else 0),
                max_lines=4,
                field_name="message",
            )
            verify_font_glyphs(msg_font, copy.message, field_name="message")

        sender_font, sender_lines = fit_lines(
            mdraw,
            copy.sender,
            serif_reg,
            start_size=max(26, int(round(46 * scale))),
            min_size=max(22, int(round(34 * scale))),
            weight=600,
            max_width=inner_max_w - (44 if copy.sender_heart else 0),
            max_lines=3,
            field_name="sender",
        )
        verify_font_glyphs(sender_font, copy.sender, field_name="sender")

        block_h = 0
        block_h += star_gap + season_gap
        block_h += len(greeting_lines) * int(greeting_font.size * g_mult) + 4
        block_h += len(recipient_lines) * int(recipient_font.size * r_mult)
        block_h += div_top + div_bot
        if msg_lines and msg_font is not None:
            block_h += len(msg_lines) * int(msg_font.size * m_mult) + msg_bot
        elif copy.message_heart:
            block_h += 36 + msg_bot
        block_h += len(sender_lines) * int(sender_font.size * s_mult) + 8

        card_h = block_h + pad_top + pad_bottom
        if card_h <= MAX_CARD_HEIGHT:
            card_top = max(MIN_CARD_TOP, min(128, int(756 - card_h)))
            card_bottom = card_top + card_h
            if card_bottom <= MAX_CARD_BOTTOM:
                return CardLayout(
                    season_font=season_font,
                    greeting_font=greeting_font,
                    greeting_lines=greeting_lines,
                    recipient_font=recipient_font,
                    recipient_lines=recipient_lines,
                    msg_font=msg_font,
                    msg_lines=msg_lines,
                    sender_font=sender_font,
                    sender_lines=sender_lines,
                    footer_font=footer_font,
                    card_left=card_left,
                    card_right=card_right,
                    card_top=card_top,
                    card_bottom=card_bottom,
                    pad_top=pad_top,
                    pad_bottom=pad_bottom,
                    star_gap=star_gap,
                    season_gap=season_gap,
                    greeting_line_mult=g_mult,
                    recipient_line_mult=r_mult,
                    msg_line_mult=m_mult,
                    sender_line_mult=s_mult,
                    divider_top_gap=div_top,
                    divider_bottom_gap=div_bot,
                    msg_bottom_gap=msg_bot,
                )

    raise ValueError(
        f"Combined dedication text exceeds card height budget ({MAX_CARD_HEIGHT}px above tree star)"
    )


def render_keepsake_overlay_png(
    copy: CardCopy,
    out_png: Path,
    font_dir: Path = DEFAULT_FONT_DIR,
) -> Path:
    """Render a 1080x1920 RGBA gold-on-midnight keepsake card overlay."""
    # Full-frame twilight scrim so the glowing Christmas tree shines softly behind
    img = Image.new("RGBA", (VIDEO_W, VIDEO_H), (0, 0, 0, 0))
    scrim = Image.new("RGBA", (VIDEO_W, VIDEO_H), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(scrim)

    # Top-heavy midnight velvet gradient that leaves the glowing tree + star luminous below
    for y in range(VIDEO_H):
        norm = y / VIDEO_H
        if norm < 0.44:
            alpha = int(170 + 38 * math.sin((norm / 0.44) * math.pi))
        elif norm < 0.72:
            # Smoothly lift scrim over the glowing star and Christmas tree crown
            t = (norm - 0.44) / 0.28
            alpha = int(170 * (1.0 - 0.72 * t))
        else:
            # Subtle grounding dusk toward the bottom footer
            t = (norm - 0.72) / 0.28
            alpha = int(48 + 75 * t)
        sdraw.line([(0, y), (VIDEO_W, y)], fill=(5, 10, 31, alpha))
    img = Image.alpha_composite(img, scrim)

    # Warm radial gold halo behind the keepsake arch
    glow = Image.new("RGBA", (VIDEO_W, VIDEO_H), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((150, 90, 930, 760), fill=(232, 180, 92, 46))
    gdraw.ellipse((300, 180, 780, 620), fill=(253, 215, 139, 36))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=90))
    img = Image.alpha_composite(img, glow)

    # Compute height-bounded layout so card stays cleanly above the tree star
    scratch = Image.new("RGBA", (VIDEO_W, VIDEO_H), (0, 0, 0, 0))
    mdraw = ImageDraw.Draw(scratch)
    layout = compute_card_layout(mdraw, copy, font_dir=font_dir)

    # Frosted dark observatory glass card with arched top corners + double gold hairline border
    card_layer = Image.new("RGBA", (VIDEO_W, VIDEO_H), (0, 0, 0, 0))
    cdraw = ImageDraw.Draw(card_layer)
    cdraw.rounded_rectangle(
        (layout.card_left, layout.card_top, layout.card_right, layout.card_bottom),
        radius=52,
        fill=(6, 12, 34, 236),
        outline=(232, 180, 92, 205),
        width=3,
    )
    cdraw.rounded_rectangle(
        (layout.card_left + 14, layout.card_top + 14, layout.card_right - 14, layout.card_bottom - 14),
        radius=40,
        fill=None,
        outline=(253, 215, 139, 82),
        width=1,
    )
    img = Image.alpha_composite(img, card_layer)

    draw = ImageDraw.Draw(img)
    cx = VIDEO_W // 2
    y = layout.card_top + layout.pad_top

    # Delicate sparkling star glow + 8-point Bethlehem star ornament
    star_glow = Image.new("RGBA", (VIDEO_W, VIDEO_H), (0, 0, 0, 0))
    sgdraw = ImageDraw.Draw(star_glow)
    sgdraw.ellipse((cx - 42, y - 42, cx + 42, y + 42), fill=(253, 215, 139, 95))
    star_glow = star_glow.filter(ImageFilter.GaussianBlur(radius=18))
    img = Image.alpha_composite(img, star_glow)
    draw = ImageDraw.Draw(img)
    draw_eight_point_star(draw, cx, y, outer_r=21, inner_r=7, fill=(253, 215, 139, 255))
    draw_eight_point_star(draw, cx - 46, y + 3, outer_r=6, inner_r=2.2, fill=(232, 180, 92, 180))
    draw_eight_point_star(draw, cx + 46, y + 3, outer_r=6, inner_r=2.2, fill=(232, 180, 92, 180))
    y += layout.star_gap

    # Season eyebrow
    draw_tracked_centered(
        draw,
        copy.season,
        cx,
        y,
        layout.season_font,
        fill=(*COLOR_GOLD, 245),
        tracking=9,
    )
    y += layout.season_gap

    # Greeting line ("Merry Christmas,")
    for line in layout.greeting_lines:
        tw, _ = measure_text(draw, line, layout.greeting_font)
        draw_soft_shadow_text(
            img,
            (cx - tw / 2, y),
            line,
            layout.greeting_font,
            fill=(*COLOR_GOLD_LIGHT, 255),
        )
        y += int(layout.greeting_font.size * layout.greeting_line_mult)
    y += 4

    # Recipient name(s)
    for idx, line in enumerate(layout.recipient_lines):
        tw, _ = measure_text(draw, line, layout.recipient_font)
        extra = 40 if (copy.recipient_heart and idx == len(layout.recipient_lines) - 1) else 0
        lx = cx - (tw + extra) / 2
        draw_soft_shadow_text(
            img,
            (lx, y),
            line,
            layout.recipient_font,
            fill=(*COLOR_CREAM, 255),
        )
        if extra:
            draw_vector_heart(
                ImageDraw.Draw(img),
                lx + tw + 24,
                y + layout.recipient_font.size * 0.56,
                size=32,
                fill=(*COLOR_HEART, 245),
            )
        y += int(layout.recipient_font.size * layout.recipient_line_mult)

    # Gold hairline divider with center diamond
    y += layout.divider_top_gap
    draw = ImageDraw.Draw(img)
    rule_half = 165
    draw.line(
        [(cx - rule_half, y), (cx - 16, y)],
        fill=(*COLOR_GOLD, 175),
        width=2,
    )
    draw.line(
        [(cx + 16, y), (cx + rule_half, y)],
        fill=(*COLOR_GOLD, 175),
        width=2,
    )
    draw.polygon(
        [(cx, y - 5), (cx + 6, y), (cx, y + 5), (cx - 6, y)],
        fill=(*COLOR_GOLD_LIGHT, 235),
    )
    y += layout.divider_bottom_gap

    # Optional personal message (higher contrast & weight for crisp mobile legibility)
    if layout.msg_lines and layout.msg_font is not None:
        for idx, line in enumerate(layout.msg_lines):
            tw, _ = measure_text(draw, line, layout.msg_font)
            has_msg_heart = copy.message_heart and idx == len(layout.msg_lines) - 1
            extra = 34 if has_msg_heart else 0
            lx = cx - (tw + extra) / 2
            draw_soft_shadow_text(
                img,
                (lx, y),
                line,
                layout.msg_font,
                fill=(255, 248, 224, 252),
                shadow_alpha=195,
            )
            if has_msg_heart:
                draw_vector_heart(
                    ImageDraw.Draw(img),
                    lx + tw + 20,
                    y + layout.msg_font.size * 0.56,
                    size=24,
                    fill=(*COLOR_HEART, 245),
                )
            y += int(layout.msg_font.size * layout.msg_line_mult)
        y += layout.msg_bottom_gap
    elif copy.message_heart:
        draw_vector_heart(
            ImageDraw.Draw(img),
            cx,
            y + 18,
            size=26,
            fill=(*COLOR_HEART, 245),
        )
        y += 36 + layout.msg_bottom_gap

    # Sender line
    for idx, line in enumerate(layout.sender_lines):
        tw, _ = measure_text(draw, line, layout.sender_font)
        has_tail_heart = copy.sender_heart and idx == len(layout.sender_lines) - 1
        extra = 36 if has_tail_heart else 0
        lx = cx - (tw + extra) / 2
        draw_soft_shadow_text(
            img,
            (lx, y),
            line,
            layout.sender_font,
            fill=(*COLOR_GOLD_LIGHT, 255),
        )
        if has_tail_heart:
            draw_vector_heart(
                ImageDraw.Draw(img),
                lx + tw + 22,
                y + layout.sender_font.size * 0.56,
                size=26,
                fill=(*COLOR_HEART, 245),
            )
        y += int(layout.sender_font.size * layout.sender_line_mult)

    # Whisper-subtle brand signature at very bottom of frame
    draw = ImageDraw.Draw(img)
    draw_tracked_centered(
        draw,
        "ORION ASCEND MEDIA",
        cx,
        VIDEO_H - 86,
        layout.footer_font,
        fill=(*COLOR_CREAM_MUTED, 195),
        tracking=8,
    )

    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png, format="PNG")
    return out_png


def synthesize_shimmer_tail_wav(out_wav: Path, duration_sec: float = 6.2, sr: int = 44100) -> Path:
    """
    Pure NumPy warm G-major harmonic shimmer decay matching Jingle Bells in G Major.
    Provides a seamless, unhurried musical decay under the closing keepsake card.
    """
    n = int(round(duration_sec * sr))
    t = np.linspace(0.0, duration_sec, n, endpoint=False, dtype=np.float64)

    # Gentle attack over 0.6s, lush exponential tail fading completely by end
    attack = np.minimum(1.0, t / 0.65)
    decay = np.exp(-t / 2.25)
    end_taper = np.clip((duration_sec - t) / 1.15, 0.0, 1.0)
    env = attack * decay * end_taper

    # G Major open chime voicing (G3, D4, G4, B4, D5)
    freqs = [(196.00, 0.30, 0.45), (293.66, 0.25, 0.55), (392.00, 0.28, 0.48), (493.88, 0.16, 0.62), (587.33, 0.11, 0.38)]
    left = np.zeros(n, dtype=np.float64)
    right = np.zeros(n, dtype=np.float64)

    for idx, (freq, amp, pan) in enumerate(freqs):
        detune = 1.0 + (idx - 2) * 0.0005
        tone = (
            np.sin(2.0 * np.pi * freq * t)
            + 0.22 * np.sin(2.0 * np.pi * (freq * 2.0 * detune) * t) * np.exp(-t / 1.4)
        )
        # Subtle warm vibrato shimmer
        shimmer = 1.0 + 0.04 * np.sin(2.0 * np.pi * (2.6 + idx * 0.35) * t)
        sig = amp * env * shimmer * tone
        left += sig * (1.0 - pan * 0.55)
        right += sig * (0.45 + pan * 0.55)

    # Keep whisper-warm (-24 dBFS peak) so it blends smoothly under master tail
    stereo = np.stack([left, right], axis=1)
    peak = float(np.max(np.abs(stereo))) or 1.0
    stereo = (stereo / peak) * 0.055
    pcm = np.clip(stereo * 32767.0, -32767, 32767).astype(np.int16)

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return out_wav


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run_ffmpeg(args: list[str]) -> None:
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg failed (exit {res.returncode}): {res.stderr.strip()}")


def render_personalized_video(
    copy: CardCopy,
    *,
    master_mp4: Path,
    output_mp4: Path,
    web_output_mp4: Path | None = None,
    poster_output: Path | None = None,
    font_dir: Path = DEFAULT_FONT_DIR,
) -> dict[str, object]:
    if not master_mp4.exists():
        raise FileNotFoundError(f"Master video not found: {master_mp4}")

    t0 = time.monotonic()
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="oam_xmas_card_") as tmp:
        tmp_dir = Path(tmp)
        overlay_png = tmp_dir / "keepsake_overlay.png"
        shimmer_wav = tmp_dir / "shimmer_tail.wav"

        render_keepsake_overlay_png(copy, overlay_png, font_dir=font_dir)
        synthesize_shimmer_tail_wav(shimmer_wav, duration_sec=8.4)

        # Fixed filtergraph - ZERO customer text ever interpolated here!
        filter_complex = (
            # 1) Extend master video smoothly by cloning the glowing lit tree finale frame
            f"[0:v]trim=0:{MASTER_CUT_SEC:.2f},setpts=PTS-STARTPTS,"
            f"tpad=stop_mode=clone:stop_duration={HOLD_EXTRA_SEC:.2f},"
            f"fps={VIDEO_FPS},format=rgba[base];"
            # 2) Keepsake RGBA card loops and fades in smoothly over the glowing tree finale
            f"[1:v]format=rgba,loop=loop=-1:size=1:start=0,fps={VIDEO_FPS},"
            f"trim=0:{TOTAL_SEC:.2f},setpts=PTS-STARTPTS,"
            f"fade=t=in:st={CARD_FADE_IN_START:.2f}:d={CARD_FADE_IN_DUR:.2f}:alpha=1[card];"
            # 3) Composite keepsake card over extended village video + gentle end fade to midnight
            f"[base][card]overlay=0:0:shortest=1,"
            f"fade=t=out:st={END_FADE_OUT_START:.2f}:d={END_FADE_OUT_DUR:.2f}:color=#050A1F,"
            f"format=yuv420p[vout];"
            # 4) Seamless audio: master audio + gentle G-major harmonic shimmer decay tail
            f"[0:a]atrim=0:34.00,asetpts=PTS-STARTPTS,apad=whole_dur={TOTAL_SEC:.2f}[amain];"
            f"[2:a]adelay=32600|32600,apad=whole_dur={TOTAL_SEC:.2f}[ashim];"
            f"[amain][ashim]amix=inputs=2:duration=first:normalize=0,"
            f"afade=t=out:st={END_FADE_OUT_START:.2f}:d={END_FADE_OUT_DUR:.2f}[aout]"
        )

        run_ffmpeg(
            [
                "-i",
                str(master_mp4),
                "-i",
                str(overlay_png),
                "-i",
                str(shimmer_wav),
                "-filter_complex",
                filter_complex,
                "-map",
                "[vout]",
                "-map",
                "[aout]",
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "19",
                "-profile:v",
                "high",
                "-level:v",
                "4.2",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-ar",
                "44100",
                "-movflags",
                "+faststart",
                "-t",
                f"{TOTAL_SEC:.2f}",
                str(output_mp4),
            ]
        )

        # Optional crisp mobile-first web preview (540x960 @ 30fps, faststart, ~3-4 MB)
        web_bytes = None
        if web_output_mp4 is not None:
            web_output_mp4.parent.mkdir(parents=True, exist_ok=True)
            run_ffmpeg(
                [
                    "-i",
                    str(output_mp4),
                    "-vf",
                    "scale=540:960:flags=lanczos,fps=30",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "medium",
                    "-crf",
                    "25",
                    "-maxrate",
                    "950k",
                    "-bufsize",
                    "1900k",
                    "-profile:v",
                    "high",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "96k",
                    "-movflags",
                    "+faststart",
                    str(web_output_mp4),
                ]
            )
            web_bytes = web_output_mp4.stat().st_size

        # Optional closing keepsake still frame for fast visual QA or card preview
        if poster_output is not None:
            poster_output.parent.mkdir(parents=True, exist_ok=True)
            run_ffmpeg(
                [
                    "-ss",
                    "35.8",
                    "-i",
                    str(output_mp4),
                    "-vframes",
                    "1",
                    "-q:v",
                    "2",
                    str(poster_output),
                ]
            )

    elapsed = round(time.monotonic() - t0, 2)
    return {
        "recipient": copy.recipient,
        "sender": copy.sender,
        "message": copy.message,
        "greeting": copy.greeting,
        "season": copy.season,
        "sender_heart": copy.sender_heart,
        "recipient_heart": copy.recipient_heart,
        "message_heart": copy.message_heart,
        "duration_sec": TOTAL_SEC,
        "output_mp4": str(output_mp4),
        "output_bytes": output_mp4.stat().st_size,
        "output_sha256": sha256_file(output_mp4),
        "web_output_mp4": str(web_output_mp4) if web_output_mp4 else None,
        "web_output_bytes": web_bytes,
        "poster_output": str(poster_output) if poster_output else None,
        "fulfillment_seconds": elapsed,
    }


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description="Composite a personalized gold-on-midnight Christmas keepsake card onto Jingle Bells Village."
    )
    ap.add_argument("--input", type=Path, default=DEFAULT_MASTER, help="Path to master MP4")
    ap.add_argument("--font-dir", type=Path, default=DEFAULT_FONT_DIR, help="Directory with OFL TTF fonts")
    ap.add_argument("--from-json", type=Path, default=None, help="JSON file with recipient, sender, message, greeting, season")
    ap.add_argument("--recipient", type=str, default=None, help="Recipient name(s), max 60 chars")
    ap.add_argument("--sender", type=str, default=None, help="Sender name(s), max 60 chars")
    ap.add_argument("--message", type=str, default="", help="Optional personal note, max 140 chars")
    ap.add_argument("--greeting", type=str, default="Merry Christmas,", help="Top greeting line")
    ap.add_argument("--season", type=str, default="Christmas 2026", help="Season label")
    ap.add_argument("--output", type=Path, required=True, help="Output 1080p60 MP4 path")
    ap.add_argument("--web-output", type=Path, default=None, help="Optional 720p30 web preview MP4 path")
    ap.add_argument("--poster-output", type=Path, default=None, help="Optional closing keepsake frame PNG/JPG path")
    ap.add_argument("--card-only-png", type=Path, default=None, help="Render only the RGBA overlay PNG and exit")
    return ap.parse_args(list(argv) if argv is not None else None)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    payload: dict[str, str] = {}
    if args.from_json is not None:
        payload = json.loads(args.from_json.read_text(encoding="utf-8"))

    recipient = args.recipient if args.recipient is not None else payload.get("recipient", "")
    sender = args.sender if args.sender is not None else payload.get("sender", "")
    message = args.message if args.message else payload.get("message", "")
    greeting = args.greeting if args.greeting != "Merry Christmas," else payload.get("greeting", "Merry Christmas,")
    season = args.season if args.season != "Christmas 2026" else payload.get("season", "Christmas 2026")

    copy = build_card_copy(
        recipient=recipient,
        sender=sender,
        message=message,
        greeting=greeting,
        season=season,
    )

    if args.card_only_png is not None:
        out = render_keepsake_overlay_png(copy, args.card_only_png, font_dir=args.font_dir)
        print(json.dumps({"card_only_png": str(out), "recipient": copy.recipient, "sender": copy.sender}, indent=2))
        return 0

    report = render_personalized_video(
        copy,
        master_mp4=args.input,
        output_mp4=args.output,
        web_output_mp4=args.web_output,
        poster_output=args.poster_output,
        font_dir=args.font_dir,
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
