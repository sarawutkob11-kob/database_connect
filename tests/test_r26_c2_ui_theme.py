"""Round 26 T19: ui_theme.py holds pure theme constants/helpers re-exported by the main file."""

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _path in (ROOT, ROOT / "tests"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import database_connect_gui as app  # noqa: E402
import ui_theme  # noqa: E402

MOVED = (
    "UI",
    "UI_FONT",
    "UI_FONT_SM",
    "PASSWORD_ICON_SHOW",
    "PASSWORD_ICON_HIDE",
    "UI_FONT_SEMI",
    "UI_FONT_LABEL",
    "UI_FONT_TITLE",
    "UI_FONT_MONO",
    "ui_button_style",
    "_UI_HOVER",
    "DIALOG_TONES",
    "_rgb",
    "_png_rgba",
    "_sdf_round_rect",
    "_seg_dist",
    "_image_rows",
)


class UiThemeModule(unittest.TestCase):
    def test_reexports_are_identical_objects(self):
        for name in MOVED:
            with self.subTest(name=name):
                self.assertIs(getattr(app, name), getattr(ui_theme, name))

    def test_make_image_stays_in_main_file(self):
        self.assertFalse(hasattr(ui_theme, "_make_image"))
        self.assertTrue(callable(app._make_image))

    def test_password_icon_codepoints_unchanged(self):
        self.assertEqual(ord(ui_theme.PASSWORD_ICON_SHOW), 0xE890)
        self.assertEqual(ord(ui_theme.PASSWORD_ICON_HIDE), 0xED1A)
        self.assertEqual(len(ui_theme.PASSWORD_ICON_SHOW), 1)
        self.assertEqual(len(ui_theme.PASSWORD_ICON_HIDE), 1)

    def test_import_without_tkinter_or_main(self):
        code = (
            "import sys; sys.path.insert(0, sys.argv[1]); import ui_theme; "
            "bad = [m for m in ('tkinter', 'database_connect_gui') if m in sys.modules]; "
            "sys.exit(1 if bad else 0)"
        )
        r = subprocess.run([sys.executable, "-I", "-c", code, str(ROOT)], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_pure_helpers_work(self):
        self.assertEqual(ui_theme._rgb("#2563EB"), (0x25, 0x63, 0xEB))
        self.assertTrue(ui_theme._png_rgba(1, 1, [[0, 0, 0, 255]]).startswith(b"\x89PNG"))


if __name__ == "__main__":
    unittest.main()
