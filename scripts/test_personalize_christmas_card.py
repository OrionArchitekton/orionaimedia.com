#!/usr/bin/env python3
"""Unit tests for personalize_christmas_card.py safe text handling and card rendering."""

import json
import os
import stat
import subprocess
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

    def test_detects_hearts_and_rejects_unsupported_emoji_fail_closed(self) -> None:
        copy = build_card_copy(
            recipient="Maya & Theo!",
            sender="With love, Aunt Clara & Sam ❤️",
            message="Wishing you warmth & joy! ♥",
        )
        self.assertTrue(copy.sender_heart)
        self.assertTrue(copy.message_heart)
        self.assertEqual(copy.sender, "With love, Aunt Clara & Sam")
        self.assertEqual(copy.message, "Wishing you warmth & joy!")

        # Non-heart emoji and supplementary-plane glyphs are preserved through sanitize_text
        # so verify_font_glyphs rejects them fail-closed instead of silently dropping buyer text.
        if DEFAULT_FONT_DIR.exists():
            with tempfile.TemporaryDirectory() as tmp:
                for bad_msg in ("Wishing you joy! 🎄✨", "🎄"):
                    bad_copy = build_card_copy(
                        recipient="Maya & Theo!",
                        sender="Aunt Clara",
                        message=bad_msg,
                    )
                    with self.assertRaises(ValueError):
                        render_keepsake_overlay_png(bad_copy, Path(tmp) / "emoji.png", font_dir=DEFAULT_FONT_DIR)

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
            for sample in ("新年快乐", "عيد ميلاد مجيد", "Ɛsi", "Maya & \U00020bb7"):
                copy = build_card_copy(recipient=sample, sender="Aunt Clara")
                with self.assertRaises(ValueError):
                    render_keepsake_overlay_png(copy, Path(tmp) / "bad.png", font_dir=DEFAULT_FONT_DIR)


class TestStripeShellScripts(unittest.TestCase):
    def _write_mock_stripe(self, bin_dir: Path, log_path: Path) -> None:
        mock_path = bin_dir / "stripe"
        mock_path.write_text(
            f"""#!/usr/bin/env python3
import json, sys
args = sys.argv[1:]
with open({str(log_path)!r}, "a", encoding="utf-8") as f:
    f.write(json.dumps(args) + "\\n")
is_live = "--live" in args
if args[:2] == ["account", "retrieve"]:
    print(json.dumps({{"id": "acct_1UIz7aJkJR6ftNd6", "business_profile": {{"name": "Orion Apex Capital"}}}}))
elif args[:2] == ["products", "create"]:
    print(json.dumps({{"id": "prod_mock123", "livemode": is_live}}))
elif args[:2] == ["prices", "create"]:
    print(json.dumps({{"id": "price_mock123", "livemode": is_live}}))
elif args[:2] == ["payment_links", "create"]:
    print(json.dumps({{"id": "plink_mock123", "url": "https://buy.stripe.com/test_mock123", "livemode": is_live}}))
elif args[:2] == ["payment_links", "retrieve"]:
    print(json.dumps({{"id": args[2], "active": True, "livemode": is_live}}))
elif args[:2] == ["payment_links", "update"]:
    print(json.dumps({{"id": args[2], "active": False, "livemode": is_live}}))
elif args[:3] == ["checkout", "sessions", "list"]:
    has_cursor = any("starting_after=cs_page1" in a for a in args)
    if not has_cursor:
        print(json.dumps({{
            "has_more": True,
            "data": [{{
                "id": "cs_page1",
                "livemode": is_live,
                "created": 1798142000,
                "expires_at": 1798228400,
                "status": "complete",
                "payment_status": "paid",
                "amount_total": 999,
                "client_reference_id": "xmas2026_yt",
                "customer_details": {{"email": "buyer1@example.com"}},
                "payment_intent": {{"id": "pi_1", "created": 1798142010, "status": "succeeded"}},
                "custom_fields": [{{"key": "recipientNames", "text": {{"value": "Maya & Theo"}}}}],
            }}],
        }}))
    else:
        print(json.dumps({{
            "has_more": False,
            "data": [{{
                "id": "cs_page2",
                "livemode": is_live,
                "created": 1798142100,
                "expires_at": 1798228500,
                "status": "open",
                "payment_status": "unpaid",
                "amount_total": 999,
                "client_reference_id": "xmas2026_ig",
                "customer_details": {{"email": "buyer2@example.com"}},
                "payment_intent": None,
                "custom_fields": [],
            }}],
        }}))
else:
    sys.stderr.write("Unexpected mock stripe args: " + str(args) + "\\n")
    sys.exit(9)
""",
            encoding="utf-8",
        )
        mock_path.chmod(mock_path.stat().st_mode | stat.S_IXUSR)

    def test_create_and_close_scripts_execute_end_to_end_with_mocked_stripe(self) -> None:
        scripts_dir = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp) / "bin"
            bin_dir.mkdir()
            log_path = Path(tmp) / "calls.jsonl"
            self._write_mock_stripe(bin_dir, log_path)

            env = os.environ.copy()
            env.pop("STRIPE_API_KEY", None)
            env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"

            # 1) Create Payment Link end-to-end (product -> price -> payment_link)
            res_create = subprocess.run(
                ["bash", str(scripts_dir / "create-stripe-payment-link.sh")],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_create.returncode, 0, msg=res_create.stderr + res_create.stdout)
            self.assertIn("Payment Link ID: plink_mock123", res_create.stdout)

            # 2) Deactivate + paginate 2 pages in live mode
            res_close = subprocess.run(
                [
                    "bash",
                    str(scripts_dir / "close-christmas-card-sales.sh"),
                    "--payment-link",
                    "plink_mock123",
                    "--live-confirmed",
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_close.returncode, 0, msg=res_close.stderr + res_close.stdout)
            self.assertIn('"session_id": "cs_page1"', res_close.stdout)
            self.assertIn('"session_id": "cs_page2"', res_close.stdout)
            self.assertIn("Reconciliation complete: 2 session(s) across 2 page(s).", res_close.stdout)

            # 3) List-only reconciliation does NOT call payment_links update
            log_path.unlink()
            res_list = subprocess.run(
                [
                    "bash",
                    str(scripts_dir / "close-christmas-card-sales.sh"),
                    "--payment-link",
                    "plink_mock123",
                    "--list-only",
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res_list.returncode, 0, msg=res_list.stderr + res_list.stdout)
            calls = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
            self.assertFalse(any(c[:2] == ["payment_links", "update"] for c in calls))
            self.assertEqual(sum(1 for c in calls if c[:3] == ["checkout", "sessions", "list"]), 2)


if __name__ == "__main__":
    unittest.main()
