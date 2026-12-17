#!/usr/bin/env python3
"""Unit tests for personalize_christmas_card.py safe text handling and card rendering."""

import tempfile
import unittest
from pathlib import Path

from PIL import Image

from personalize_christmas_card import (
    DEFAULT_FONT_DIR,
    build_card_copy,
    render_keepsake_overlay_png,
    sanitize_text,
)


class TestSafeTextHandling(unittest.TestCase):
    def test_strips_control_chars_bidi_and_normalizes_whitespace(self) -> None:
        raw = "  Niko\x00 & \u202eKyrie\n\t! \u200b "
        cleaned, heart = sanitize_text(
            raw, max_len=60, field_name="recipient", required=True, detect_heart=True
        )
        self.assertEqual(cleaned, "Niko & Kyrie !")
        self.assertFalse(heart)

    def test_detects_heart_and_prevents_tofu_emoji(self) -> None:
        copy = build_card_copy(
            recipient="Niko & Kyrie!",
            sender="With love, Uncle Dan & Eli ❤️",
            message="Wishing you warmth & joy! 🎄✨",
        )
        self.assertTrue(copy.sender_heart)
        self.assertEqual(copy.sender, "With love, Uncle Dan & Eli")
        # Non-BMP emoji dropped cleanly without tofu boxes
        self.assertEqual(copy.message, "Wishing you warmth & joy!")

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
            recipient="Niko \u2014 Kyrie",
            sender="Dan \u2013 Eli",
            message="Warmth \u2015 peace",
        )
        self.assertNotIn("\u2014", copy.recipient)
        self.assertNotIn("\u2013", copy.sender)
        self.assertNotIn("\u2015", copy.message)

    def test_rejects_empty_required_or_overlong_fields(self) -> None:
        with self.assertRaises(ValueError):
            build_card_copy(recipient="   \x00  ", sender="Dan")
        with self.assertRaises(ValueError):
            build_card_copy(recipient="A" * 61, sender="Dan")
        with self.assertRaises(ValueError):
            build_card_copy(recipient="Niko", sender="Dan", message="B" * 141)

    def test_renders_overlay_png_for_standard_and_max_length_inputs(self) -> None:
        if not DEFAULT_FONT_DIR.exists():
            self.skipTest("OFL fonts not staged")
        with tempfile.TemporaryDirectory() as tmp:
            for idx, (rec, snd, msg) in enumerate(
                [
                    (
                        "Niko & Kyrie!",
                        "With love, Uncle Dan & Eli ❤️",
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
                render_keepsake_overlay_png(copy, out_png, font_dir=DEFAULT_FONT_DIR)
                self.assertTrue(out_png.exists())
                with Image.open(out_png) as im:
                    self.assertEqual(im.size, (1080, 1920))
                    self.assertEqual(im.mode, "RGBA")


if __name__ == "__main__":
    unittest.main()
