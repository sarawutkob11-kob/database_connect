"""Round 20 T2 QA: extra coverage for handoff_protocol (fake data only).

Gaps over tests/test_handoff_protocol.py: case/spacing variants of forbidden
fields, exact size boundaries (names 256/257, payload 64 KiB / +1 byte),
UTF-8 BOM, Unicode names (multi-byte, NFC vs NFD), case-only differences,
profile_mismatch when the target exists in another Profile, non-object JSON,
version types, and that reasons / ACKs never echo payload text.
AC-4, AC-5, AC-6, AC-7, AC-9, AC-11, AC-13, AC-20 (D3, D4, D7).
"""

import copy
import json
import os
import sys
import unicodedata
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import handoff_protocol as hp  # noqa: E402

MARK = "ZZMARKZZ"  # text that must never come back in a reason or an ACK


def body(**over):
    data = {
        "version": 1,
        "request_id": "req-1",
        "profile_name": "P1",
        "group_name": "Daily",
        "script_name": "Check A",
    }
    data.update(over)
    return data


def raw(data, **dump_kw):
    return json.dumps(data, **dump_kw).encode("utf-8")


def groups():
    return [
        {
            "profile": "P1",
            "name": "Daily",
            "scripts": [
                {"name": "Check A", "query": "SELECT 1"},
                {"name": "check a", "query": "SELECT 2"},
                {"name": "Check B", "query": "SELECT 3"},
            ],
        },
        {"profile": "P2", "name": "Only P2", "scripts": [{"name": "X", "query": "SELECT 4"}]},
        {"profile": "P2", "name": "Daily", "scripts": [{"name": "Check A", "query": "SELECT 5"}]},
        {"profile": "P1", "name": "daily", "scripts": [{"name": "Check A", "query": "SELECT 6"}]},
    ]


class ParseExtraTests(unittest.TestCase):

    def assert_invalid(self, payload, reasons=None):
        with self.assertRaises(hp.HandoffInvalid) as ctx:
            hp.parse_handoff_request(payload)
        err = ctx.exception
        self.assertIs(err.status, hp.HandoffStatus.INVALID)
        if reasons is not None:
            self.assertIn(err.reason, reasons)
        return err

    # ---- forbidden / unknown fields (AC-13, AC-20)
    def test_forbidden_field_variants_rejected(self):
        variants = [
            "Run",
            "RUN",
            "SQL",
            "Sql",
            " sql",
            "sql ",
            "\tsql",
            "run\n",
            "Query",
            "PASSWORD",
            "Auto_Run",
            "auto-run",
            "execute ",
            "sql_text",
            "statement",
            "command",
            "cmd",
            "connection_string ",
            "",
            " ",
            "request_id ",
            " version",
            "Profile_Name",
        ]
        for key in variants:
            with self.subTest(key=repr(key)):
                self.assert_invalid(
                    raw(body(**{key: "SELECT 1"})), {"forbidden_field", "unknown_field"}
                )

    def test_forbidden_exact_names_use_forbidden_reason(self):
        for key in sorted(hp.FORBIDDEN_FIELDS):
            with self.subTest(key=key):
                self.assert_invalid(raw(body(**{key: True})), {"forbidden_field"})

    def test_forbidden_field_with_any_value_type(self):
        for value in (True, 1, None, [], {}, "x"):
            with self.subTest(value=value):
                self.assert_invalid(raw(body(run=value)), {"forbidden_field"})

    def test_nested_run_inside_name_is_not_accepted(self):
        self.assert_invalid(raw(body(script_name={"name": "Check A", "run": True})), {"bad_name"})

    # ---- top level / version
    def test_non_object_top_level(self):
        for payload in (
            b"[]",
            b'["version", 1]',
            b'"text"',
            b"1",
            b"1.5",
            b"true",
            b"null",
            raw([body()]),
        ):
            with self.subTest(payload=payload[:20]):
                self.assert_invalid(payload, {"not_object"})

    def test_version_types(self):
        for version in (True, False, 1.0, "1", None, [1], {"v": 1}, 2, 0, -1):
            with self.subTest(version=version):
                self.assert_invalid(raw(body(version=version)), {"bad_version"})

    def test_huge_int_version_is_invalid_not_crash(self):
        payload = (
            b'{"version": ' + b"9" * 5000 + b', "request_id": "r", '
            b'"profile_name": "P1", "group_name": "G", "script_name": "S"}'
        )
        self.assert_invalid(payload)

    def test_empty_and_whitespace_payload(self):
        for payload in (b"", b" ", b"\n", b"{}"):
            with self.subTest(payload=payload):
                self.assert_invalid(payload)

    def test_non_bytes_payload(self):
        for payload in (json.dumps(body()), None, memoryview(raw(body())), 123):
            with self.subTest(type=type(payload).__name__):
                self.assert_invalid(payload, {"bad_type"})

    # ---- encoding
    def test_utf8_bom_is_invalid_not_crash(self):
        self.assert_invalid(b"\xef\xbb\xbf" + raw(body()), {"bad_json"})

    def test_non_utf8_bytes(self):
        self.assert_invalid(
            json.dumps(body(group_name="กลุ่ม"), ensure_ascii=False).encode("cp874"), {"bad_json"}
        )
        self.assert_invalid(json.dumps(body()).encode("utf-16"), {"bad_json"})

    def test_unicode_names_accepted_exactly(self):
        names = {
            "profile_name": "โปรไฟล์ 1",
            "group_name": "กลุ่ม 日次 ✓",
            "script_name": "スクリプト 😀",
        }
        for ensure_ascii in (True, False):
            with self.subTest(ensure_ascii=ensure_ascii):
                req = hp.parse_handoff_request(raw(body(**names), ensure_ascii=ensure_ascii))
                self.assertEqual(
                    (req.profile_name, req.group_name, req.script_name), tuple(names.values())
                )

    def test_infinity_and_nan_rejected(self):
        for token in (b"NaN", b"Infinity", b"-Infinity"):
            with self.subTest(token=token):
                payload = raw(body()).replace(b'"version": 1', b'"version": ' + token)
                self.assert_invalid(payload, {"bad_json"})

    # ---- size boundaries
    def test_name_256_ok_257_rejected_in_chars(self):
        for ch in ("a", "ก", "😀"):  # 1-, 3- and 4-byte UTF-8
            with self.subTest(ch=ch):
                req = hp.parse_handoff_request(raw(body(group_name=ch * 256), ensure_ascii=False))
                self.assertEqual(len(req.group_name), 256)
                self.assert_invalid(
                    raw(body(group_name=ch * 257), ensure_ascii=False), {"bad_name"}
                )

    def test_every_name_field_has_limit(self):
        for field in hp.NAME_FIELDS:
            with self.subTest(field=field):
                hp.parse_handoff_request(raw(body(**{field: "n" * 256})))
                self.assert_invalid(raw(body(**{field: "n" * 257})), {"bad_name"})

    def test_payload_exactly_limit_ok_plus_one_rejected(self):
        base = raw(body())
        pad = hp.MAX_PAYLOAD_BYTES - len(base)
        exact = base[:-1] + b" " * pad + b"}"
        self.assertEqual(len(exact), hp.MAX_PAYLOAD_BYTES)
        self.assertEqual(hp.parse_handoff_request(exact).script_name, "Check A")
        over = base[:-1] + b" " * (pad + 1) + b"}"
        self.assertEqual(len(over), hp.MAX_PAYLOAD_BYTES + 1)
        self.assert_invalid(over, {"too_large"})

    def test_request_id_boundaries(self):
        hp.parse_handoff_request(raw(body(request_id="a" * 64)))
        for rid in ("a" * 65, "", "req 1", "req.1", "รหัส", "req-1\n", 1, None, True):
            with self.subTest(rid=rid):
                self.assert_invalid(raw(body(request_id=rid)), {"bad_request_id"})

    def test_names_with_control_or_blank(self):
        for name in ("", " ", "　", "a\x00b", "a\nb", "a\tb", "a\x7fb", 5, None, ["x"]):
            with self.subTest(name=repr(name)):
                self.assert_invalid(raw(body(script_name=name)), {"bad_name"})

    # ---- no echo (AC-10, D7)
    def test_reason_and_message_never_echo_payload(self):
        payloads = [
            raw(body(**{f"sql{MARK}": 1})),
            raw(body(**{MARK: 1})),
            raw(body(run=f"SELECT {MARK}")),
            raw(body(version=MARK)),
            raw(body(request_id=f"{MARK} bad id")),
            raw(body(group_name=MARK * 40)),
            raw(body(script_name=f"{MARK}\x00")),
            raw([MARK]),
            f'{{"{MARK}": 1, "{MARK}": 2}}'.encode(),
            f"{{bad json {MARK}".encode(),
            b"\xef\xbb\xbf" + MARK.encode(),
            b"\xff" + MARK.encode(),
        ]
        for payload in payloads:
            with self.subTest(payload=payload[:30]):
                err = self.assert_invalid(payload)
                for text in (err.reason, str(err), repr(err), repr(err.args)):
                    self.assertNotIn(MARK, text)
                self.assertRegex(err.reason, r"^[a-z_]+$")
                ack = hp.encode_ack(None, err.status)
                self.assertNotIn(MARK.encode(), ack)
                self.assertEqual(json.loads(ack), {"request_id": None, "status": "invalid"})


class AckExtraTests(unittest.TestCase):

    def test_ack_never_echoes_unsafe_ids(self):
        for rid in (
            f"{MARK} x",
            f'{MARK}","status":"ok',
            "a" * 65,
            "",
            123,
            b"req-1",
            "req-1\n",
            "รหัส",
        ):
            with self.subTest(rid=rid):
                ack = hp.encode_ack(rid, hp.HandoffStatus.NOT_FOUND)
                self.assertEqual(json.loads(ack), {"request_id": None, "status": "not_found"})
                self.assertNotIn(MARK.encode(), ack)

    def test_ack_valid_id_and_every_status(self):
        for status in hp.HandoffStatus:
            with self.subTest(status=status):
                ack = hp.encode_ack("a" * 64, status)
                self.assertEqual(json.loads(ack), {"request_id": "a" * 64, "status": status.value})

    def test_status_string_not_accepted(self):
        with self.assertRaises(TypeError):
            hp.encode_ack("req-1", "ok")


class ResolveExtraTests(unittest.TestCase):

    def resolve(
        self, data, profile="P1", group="Daily", script="Check A", current="P1", known=("P1", "P2")
    ):
        return hp.resolve_handoff_target(data, profile, group, script, known, current)

    def assert_unchanged_after(self, exc_type, **kw):
        data = groups()
        before = copy.deepcopy(data)
        with self.assertRaises(exc_type) as ctx:
            self.resolve(data, **kw)
        self.assertEqual(data, before)
        return ctx.exception

    def test_profile_mismatch_even_if_target_exists_elsewhere(self):  # D3 -> D23-6
        # Round 23: a target in another (known) Profile resolves with switch_profile
        data = groups()
        before = copy.deepcopy(data)
        target = self.resolve(data, profile="P2", group="Only P2", script="X", current="P1")
        self.assertEqual(target, hp.ResolvedTarget("P2", "Only P2", 0, True))
        self.assertEqual(data, before)
        # profile_mismatch is now only for a Profile the Connector does not know
        err = self.assert_unchanged_after(
            hp.HandoffProfileMismatch,
            profile="P2",
            group="Only P2",
            script="X",
            current="P1",
            known=("P1",),
        )
        self.assertEqual(err.reason, "profile_unknown")
        self.assertIs(err.status, hp.HandoffStatus.PROFILE_MISMATCH)

    def test_profile_case_or_space_is_mismatch(self):
        # exact match against known Profiles: no case/space guessing
        for profile in ("p1", "P1 ", " P1"):
            with self.subTest(profile=repr(profile)):
                err = self.assert_unchanged_after(hp.HandoffProfileMismatch, profile=profile)
                self.assertEqual(err.reason, "profile_unknown")

    def test_current_profile_empty_is_mismatch(self):
        # Round 23: an empty current Profile is no longer an error, only a switch
        data = groups()
        target = self.resolve(data, current="")
        self.assertEqual(target, hp.ResolvedTarget("P1", "Daily", 0, True))
        # a non-str current Profile stays invalid
        self.assert_unchanged_after(hp.HandoffInvalid, current=None)

    def test_case_only_differences_are_exact(self):  # D4
        data = groups()
        self.assertEqual(self.resolve(data).script_index, 0)
        self.assertEqual(self.resolve(data, script="check a").script_index, 1)
        target = self.resolve(data, group="daily")
        self.assertEqual((target.group_name, target.script_index), ("daily", 0))
        for script in ("CHECK A", "Check a", "Check  A", "Check A "):
            with self.subTest(script=repr(script)):
                self.assert_unchanged_after(hp.HandoffNotFound, script=script)
        self.assert_unchanged_after(hp.HandoffNotFound, group="DAILY")

    def test_unicode_normalization_is_not_guessed(self):
        nfc = unicodedata.normalize("NFC", "Café")
        nfd = unicodedata.normalize("NFD", "Café")
        self.assertNotEqual(nfc, nfd)
        data = [{"profile": "P1", "name": "G", "scripts": [{"name": nfc, "query": "SELECT 1"}]}]
        self.assertEqual(self.resolve(data, group="G", script=nfc).script_index, 0)
        with self.assertRaises(hp.HandoffNotFound):
            self.resolve(data, group="G", script=nfd)

    def test_thai_names_resolve(self):
        data = [
            {
                "profile": "โปรไฟล์",
                "name": "กลุ่ม",
                "scripts": [
                    {"name": "อื่น", "query": "SELECT 0"},
                    {"name": "สคริปต์", "query": "SELECT 1"},
                ],
            }
        ]
        target = hp.resolve_handoff_target(
            data, "โปรไฟล์", "กลุ่ม", "สคริปต์", ("โปรไฟล์",), "โปรไฟล์"
        )
        self.assertEqual(target, hp.ResolvedTarget("โปรไฟล์", "กลุ่ม", 1, False))

    def test_same_group_in_other_profile_is_not_ambiguous(self):  # AC-7
        self.assertEqual(self.resolve(groups()).script_index, 0)

    def test_errors_do_not_mutate_and_have_fixed_reasons(self):
        cases = (
            (hp.HandoffNotFound, {"group": "Nope"}, "group_not_found"),
            (hp.HandoffNotFound, {"script": "Nope"}, "script_not_found"),
            (hp.HandoffProfileMismatch, {"profile": "P3", "current": "P1"}, "profile_unknown"),
            (
                hp.HandoffNotFound,
                {"profile": "P2", "current": "P1", "group": "Nope"},
                "group_not_found",
            ),
            (hp.HandoffInvalid, {"script": ""}, "bad_name"),
            (hp.HandoffInvalid, {"script": "x" * 257}, "bad_name"),
        )
        for exc_type, kw, reason in cases:
            with self.subTest(kw=kw):
                err = self.assert_unchanged_after(exc_type, **kw)
                self.assertEqual(err.reason, reason)

    def test_ambiguous_does_not_mutate(self):
        data = groups()
        data[0]["scripts"].append({"name": "Check B", "query": "SELECT 9"})
        before = copy.deepcopy(data)
        with self.assertRaises(hp.HandoffAmbiguous) as ctx:
            self.resolve(data, script="Check B")
        self.assertEqual(ctx.exception.reason, "script_ambiguous")
        self.assertEqual(data, before)

    def test_resolve_error_text_never_echoes_names(self):
        for kw in ({"group": MARK}, {"script": MARK}, {"profile": MARK}, {"script": MARK + "\x00"}):
            with self.subTest(kw=kw):
                with self.assertRaises(hp.HandoffError) as ctx:
                    self.resolve(groups(), **kw)
                err = ctx.exception
                for text in (err.reason, str(err), repr(err)):
                    self.assertNotIn(MARK, text)

    def test_parse_then_resolve_rejects_other_profile_target(self):  # AC-9 flow
        # Round 23 (D23-6): another known Profile -> resolved + switch_profile;
        # a Profile unknown to the Connector -> profile_mismatch
        req = hp.parse_handoff_request(
            raw(body(profile_name="P2", group_name="Only P2", script_name="X"))
        )
        target = hp.resolve_handoff_target(
            groups(), req.profile_name, req.group_name, req.script_name, ("P1", "P2"), "P1"
        )
        self.assertEqual(target, hp.ResolvedTarget("P2", "Only P2", 0, True))
        with self.assertRaises(hp.HandoffProfileMismatch):
            hp.resolve_handoff_target(
                groups(), req.profile_name, req.group_name, req.script_name, ("P1",), "P1"
            )


if __name__ == "__main__":
    unittest.main()
