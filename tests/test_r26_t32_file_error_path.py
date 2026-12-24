"""Round 26 T32: _file_error_text must not let a full path through."""

import errno
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

text_of = app._file_error_text


class FileErrorPathTests(unittest.TestCase):
    def test_windows_path_in_oserror_without_filename(self):
        out = text_of(OSError("C:\\Users\\bob\\OneDrive\\x.json broke"))
        self.assertNotIn("C:\\Users", out)
        self.assertIn("x.json", out)
        self.assertIn("broke", out)

    def test_windows_path_with_spaces(self):
        out = text_of(OSError("C:\\Users\\bob\\OneDrive - Aware\\x.json broke"))
        self.assertNotIn("C:\\Users", out)
        self.assertNotIn("bob", out)
        self.assertIn("x.json", out)

    def test_unc_path(self):
        out = text_of(ValueError("cannot read \\\\srv\\share\\dir\\y.csv now"))
        self.assertNotIn("srv", out)
        self.assertNotIn("share", out)
        self.assertIn("y.csv", out)
        self.assertIn("now", out)

    def test_posix_path(self):
        out = text_of(OSError("bad /home/bob/data/z.xlsx here"))
        self.assertNotIn("/home", out)
        self.assertIn("z.xlsx", out)

    def test_value_error_with_path(self):
        out = text_of(ValueError("failed: C:\\data\\sub\\a.xlsx"))
        self.assertEqual(out, "failed: a.xlsx")

    def test_no_path_unchanged(self):
        self.assertEqual(text_of(ValueError("plain message")), "plain message")
        self.assertEqual(text_of(ValueError("a/b and 3/4")), "a/b and 3/4")

    def test_url_unchanged(self):
        msg = "GET https://host/x failed"
        self.assertEqual(text_of(ValueError(msg)), msg)

    def test_oserror_with_filename_unchanged(self):
        e = OSError(errno.ENOENT, "No such file or directory", "C:\\Users\\bob\\x.json")
        self.assertEqual(text_of(e), "No such file or directory: x.json")

    def test_oserror_without_filename_but_strerror(self):
        e = OSError(errno.EACCES, "Permission denied")
        self.assertEqual(text_of(e), "Permission denied")

    def test_password_still_masked(self):
        out = text_of(ValueError("connect PWD=hunter22secret; file C:\\a\\b\\c.txt"))
        self.assertNotIn("hunter22secret", out)
        self.assertNotIn("C:\\a", out)
        self.assertIn("c.txt", out)

    def test_forward_slash_windows_path_with_spaces(self):
        out = text_of(ValueError("cannot open C:/Users/bob/My Docs/x.json now"))
        self.assertEqual(out, "cannot open x.json now")

    def test_trailing_period_quote_paren(self):
        self.assertEqual(text_of(ValueError("read C:\\Users\\bob\\x.json.")), "read x.json.")
        self.assertEqual(
            text_of(ValueError("file 'C:\\Users\\bob\\x.json' bad")), "file 'x.json' bad"
        )
        self.assertEqual(text_of(ValueError("(C:\\Users\\bob\\x.json)")), "(x.json)")
        self.assertEqual(
            text_of(ValueError("open '/home/bob/x.txt' failed")), "open 'x.txt' failed"
        )
        self.assertEqual(text_of(ValueError("/home/bob/x.txt.")), "x.txt.")

    def test_thai_text_with_path(self):
        out = text_of(ValueError("เปิดไฟล์ C:\\Users\\bob\\ไฟล์.xlsx ไม่ได้"))
        self.assertEqual(out, "เปิดไฟล์ ไฟล์.xlsx ไม่ได้")

    def test_multiple_paths(self):
        out = text_of(ValueError("a C:\\u\\a.txt and D:\\v\\b.txt end"))
        self.assertEqual(out, "a a.txt and b.txt end")
        out = text_of(ValueError("Can't open C:\\Users\\bob\\x.json: bad, see /var/log/y.log"))
        self.assertNotIn("Users", out)
        self.assertNotIn("/var", out)
        self.assertIn("x.json", out)
        self.assertIn("y.log", out)

    def test_errno_prefix_kept(self):
        out = text_of(ValueError("[Errno 13] Permission denied: 'C:\\Users\\bob\\x.json'"))
        self.assertEqual(out, "[Errno 13] Permission denied: 'x.json'")

    def test_non_path_slashes_unchanged(self):
        for msg in ("1/2/3 ratio", "and/or/else", "https://h/a/b/c", "at 10:30 done"):
            self.assertEqual(text_of(ValueError(msg)), msg)

    def test_unc_trailing_period(self):
        self.assertEqual(text_of(ValueError("\\\\srv\\share\\x.csv.")), "x.csv.")

    def test_password_masked_next_to_path(self):
        out = text_of(ValueError("C:\\Users\\bob\\x.json PWD=abc12345;"))
        self.assertEqual(out, "x.json PWD=***;")

    def test_keyerror_repr_path(self):
        out = text_of(KeyError("C:\\Users\\bob\\x.json"))
        self.assertEqual(out, "'x.json'")
        self.assertNotIn("bob", out)

    def test_same_file_error_repr_path(self):
        import shutil
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "same.txt")
            with open(path, "w") as f:
                f.write("x")
            try:
                shutil.copyfile(path, path)
            except shutil.SameFileError as e:
                out = text_of(e)
        self.assertIn("same.txt", out)
        self.assertNotIn(os.path.dirname(path), out)
        # message built from repr text, no real file needed
        err = shutil.SameFileError(repr("C:\\Users\\bob\\a.txt") + " and " + repr("D:\\q\\b.txt"))
        self.assertEqual(text_of(err), "'a.txt' and 'b.txt'")

    def test_unc_repr_path(self):
        out = text_of(KeyError("\\\\srv\\share\\dir\\y.csv"))
        self.assertEqual(out, "'y.csv'")

    def test_repr_path_with_spaces(self):
        out = text_of(KeyError("C:\\Users\\bob\\My Docs\\x.json"))
        self.assertEqual(out, "'x.json'")
        self.assertNotIn("Docs", out)

    def test_keyerror_tuple_of_repr_paths(self):
        out = text_of(KeyError(("C:\\a\\b.txt", "D:\\c\\d.txt")))
        self.assertNotIn("C:", out)
        self.assertNotIn("D:", out)
        self.assertIn("b.txt", out)
        self.assertIn("d.txt", out)

    def test_shutil_error_list_of_tuples(self):
        import shutil

        out = text_of(shutil.Error([("C:\\src\\a.txt", "D:\\dst dir\\a.txt", "boom")]))
        self.assertNotIn("src", out)
        self.assertNotIn("dst", out)
        self.assertIn("boom", out)

    def test_doubled_backslash_non_path_unchanged(self):
        for msg in ("pattern \\\\d+ failed", "a\\\\nb", "bad regex \\d+"):
            self.assertEqual(app._strip_paths(msg), msg)

    def test_repr_path_followed_by_quote_or_comma(self):
        self.assertEqual(app._strip_paths("('C:\\\\a\\\\b.txt', 'x')"), "('b.txt', 'x')")


if __name__ == "__main__":
    unittest.main()
