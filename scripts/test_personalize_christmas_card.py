#!/usr/bin/env python3
"""Unit tests for personalize_christmas_card.py safe text handling and card rendering."""

import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from personalize_christmas_card import (
    DEFAULT_FONT_DIR,
    MAX_CARD_BOTTOM,
    MIN_CARD_TOP,
    build_card_copy,
    compute_card_layout,
    fit_lines,
    measure_text,
    render_keepsake_overlay_png,
    sanitize_text,
)


class TestSafeTextHandling(unittest.TestCase):
    def test_strips_control_chars_bidi_and_normalizes_whitespace(self) -> None:
        raw = "  Maya\x00 & \u202eTheo\n\t! \u200b "
        cleaned, heart = sanitize_text(
            raw, max_len=60, field_name="recipient", required=True, detect_heart=True
        )
        self.assertEqual(cleaned, "Maya & Theo !")
        self.assertFalse(heart)

    def test_detects_heart_and_prevents_tofu_emoji(self) -> None:
        copy = build_card_copy(
            recipient="Maya & Theo!",
            sender="With love, Aunt Clara & Sam ❤️",
            message="Wishing you warmth & joy! 🎄✨ ♥",
        )
        self.assertTrue(copy.sender_heart)
        self.assertTrue(copy.message_heart)
        self.assertEqual(copy.sender, "With love, Aunt Clara & Sam")
        # Non-BMP emoji dropped cleanly without tofu boxes; heart flag preserved
        self.assertEqual(copy.message, "Wishing you warmth & joy!")

    def test_preserves_heart_only_personal_note(self) -> None:
        if not DEFAULT_FONT_DIR.exists():
            self.skipTest("OFL fonts not staged")
        copy = build_card_copy(recipient="Maya & Theo", sender="Aunt Clara", message="♥")
        self.assertEqual(copy.message, "")
        self.assertTrue(copy.message_heart)
        with tempfile.TemporaryDirectory() as tmp:
            out_png = Path(tmp) / "heart_only.png"
            render_keepsake_overlay_png(copy, out_png, font_dir=DEFAULT_FONT_DIR)
            self.assertTrue(out_png.exists())

    def test_handles_ffmpeg_and_shell_metacharacters_safely(self) -> None:
        tricky = "O'Connor's: 100% [Joy]; $(id) `ls` \\ \"quoted\""
        copy = build_card_copy(
            recipient="José & Sofía O'Connor",
            sender="Aunt Marie: 100% Love",
            message=tricky,
        )
        self.assertEqual(copy.recipient, "José & Sofía O'Connor")
        self.assertIn("100%", copy.message)
        self.assertIn("$(id)", copy.message)

    def test_replaces_unicode_long_dashes(self) -> None:
        copy = build_card_copy(
            recipient="Maya \u2014 Theo",
            sender="Clara \u2013 Sam",
            message="Warmth \u2015 peace",
        )
        self.assertNotIn("\u2014", copy.recipient)
        self.assertNotIn("\u2013", copy.sender)
        self.assertNotIn("\u2015", copy.message)

    def test_rejects_empty_required_or_overlong_fields(self) -> None:
        with self.assertRaises(ValueError):
            build_card_copy(recipient="   \x00  ", sender="Clara")
        with self.assertRaises(ValueError):
            build_card_copy(recipient="A" * 61, sender="Clara")
        with self.assertRaises(ValueError):
            build_card_copy(recipient="Maya", sender="Clara", message="B" * 141)

    def test_renders_overlay_png_for_standard_and_max_length_inputs(self) -> None:
        if not DEFAULT_FONT_DIR.exists():
            self.skipTest("OFL fonts not staged")
        draw = ImageDraw.Draw(Image.new("RGBA", (1080, 1920), (0, 0, 0, 0)))
        with tempfile.TemporaryDirectory() as tmp:
            for idx, (rec, snd, msg) in enumerate(
                [
                    (
                        "Maya & Theo!",
                        "With love, Aunt Clara & Sam ❤️",
                        "May your home glow with warmth, music, and Christmas wonder.",
                    ),
                    (
                        "The Extraordinary Montgomery-Weatherstone Family & Friends!",
                        "With warmest wishes from Grandmother Evelyn & Grandfather",
                        "Wishing every single one of you a truly magical holiday season filled with music, laughter, peace, and memories you will treasure forever!",
                    ),
                ]
            ):
                out_png = Path(tmp) / f"card_{idx}.png"
                copy = build_card_copy(recipient=rec, sender=snd, message=msg)
                layout = compute_card_layout(draw, copy, font_dir=DEFAULT_FONT_DIR)
                self.assertGreaterEqual(layout.card_top, MIN_CARD_TOP)
                self.assertLessEqual(layout.card_bottom, MAX_CARD_BOTTOM)
                render_keepsake_overlay_png(copy, out_png, font_dir=DEFAULT_FONT_DIR)
                self.assertTrue(out_png.exists())
                with Image.open(out_png) as im:
                    self.assertEqual(im.size, (1080, 1920))
                    self.assertEqual(im.mode, "RGBA")

    def test_preserves_all_characters_and_width_bounds_on_wide_inputs(self) -> None:
        if not DEFAULT_FONT_DIR.exists():
            self.skipTest("OFL fonts not staged")
        serif_reg = DEFAULT_FONT_DIR / "CormorantGaramond-Regular.ttf"
        serif_ital = DEFAULT_FONT_DIR / "CormorantGaramond-Italic.ttf"
        draw = ImageDraw.Draw(Image.new("RGBA", (1080, 1920), (0, 0, 0, 0)))

        # Oversized word after flush ("A " + "W"*58) and 60 consecutive wide letters ("W"*60)
        for wide_rec in ("A " + "W" * 58, "W" * 60):
            font, lines = fit_lines(
                draw,
                wide_rec,
                serif_reg,
                start_size=82,
                min_size=46,
                weight=600,
                max_width=840,
                max_lines=3,
                field_name="recipient",
            )
            self.assertLessEqual(len(lines), 3)
            for ln in lines:
                self.assertLessEqual(measure_text(draw, ln, font)[0], 840)
            self.assertEqual("".join(lines).replace(" ", ""), wide_rec.replace(" ", ""))

        # Wide ALL-CAPS 138-char message preserves every single word without silent truncation
        wide_msg = (
            "WISHING EVERY SINGLE ONE OF YOU A WONDERFUL HOLIDAY SEASON FILLED WITH MUSIC, "
            "WARMTH, LAUGHTER, AND JOYFUL MEMORIES THIS CHRISTMAS TOGETHER."
        )
        font, lines = fit_lines(
            draw,
            wide_msg,
            serif_ital,
            start_size=48,
            min_size=36,
            weight=600,
            max_width=832,
            max_lines=4,
            field_name="message",
        )
        self.assertLessEqual(len(lines), 4)
        for ln in lines:
            self.assertLessEqual(measure_text(draw, ln, font)[0], 832)
        self.assertEqual(" ".join(lines), wide_msg)

    def test_rejects_unsupported_non_latin_scripts_fail_closed(self) -> None:
        if not DEFAULT_FONT_DIR.exists():
            self.skipTest("OFL fonts not staged")
        with tempfile.TemporaryDirectory() as tmp:
            for sample in ("新年快乐", "عيد ميلاد مجيد", "Ɛsi"):
                copy = build_card_copy(recipient=sample, sender="Aunt Clara")
                with self.assertRaises(ValueError):
                    render_keepsake_overlay_png(copy, Path(tmp) / "bad.png", font_dir=DEFAULT_FONT_DIR)


if __name__ == "__main__":
    unittest.main()
