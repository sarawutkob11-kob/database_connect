"""T2 (Round 20/21): handoff protocol validation, ACK and target resolution.

Fake profile/group/script names only. No Tk, no WinAPI, no database.
AC-4, AC-5, AC-6, AC-7, AC-9, AC-11, AC-13, AC-20; decisions D3, D4, D7.
"""

import copy
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import handoff_protocol as hp  # noqa: E402

S = hp.HandoffStatus


def body(**overrides) -> dict:
    data = {
        "version": 1,
        "request_id": "fake-req-001",
        "profile_name": "FAKE_P1",
        "group_name": "FAKE_G1",
        "script_name": "FAKE_S2",
    }
    data.update(overrides)
    return data


def raw(data) -> bytes:
    return json.dumps(data).encode("utf-8")


def groups_fixture() -> list:
    return [
        {
            "profile": "FAKE_P1",
            "name": "FAKE_G1",
            "scripts": [
                {"name": "FAKE_S1", "query": "SELECT 1 FROM FAKE_T"},
                {"name": "FAKE_S2", "query": "SELECT 2 FROM FAKE_T"},
                {"name": "FAKE_S3", "query": "SELECT 3 FROM FAKE_T"},
                {"name": "FAKE_DUP", "query": "SELECT 4 FROM FAKE_T"},
                {"name": "FAKE_DUP", "query": "SELECT 5 FROM FAKE_T"},
            ],
        },
        {
            "profile": "FAKE_P2",
            "name": "FAKE_G1",
            "scripts": [
                {"name": "FAKE_S2", "query": "SELECT 6 FROM FAKE_T"},
            ],
        },
        {
            "profile": "FAKE_P1",
            "name": "FAKE_GDUP",
            "scripts": [{"name": "FAKE_S1", "query": "SELECT 7 FROM FAKE_T"}],
        },
        {
            "profile": "FAKE_P1",
            "name": "FAKE_GDUP",
            "scripts": [{"name": "FAKE_S1", "query": "SELECT 8 FROM FAKE_T"}],
        },
        {
            "profile": "FAKE_P1",
            "name": "fake_g1",
            "scripts": [{"name": "FAKE_S2", "query": "SELECT 9 FROM FAKE_T"}],
        },
    ]


class ParseValidTests(unittest.TestCase):
    def test_valid_request_parsed(self):
        req = hp.parse_handoff_request(raw(body()))
        self.assertEqual(req, hp.HandoffRequest("fake-req-001", "FAKE_P1", "FAKE_G1", "FAKE_S2"))

    def test_request_has_reference_fields_only(self):
        fields = set(hp.HandoffRequest.__dataclass_fields__)
        self.assertEqual(fields, {"request_id", "profile_name", "group_name", "script_name"})

    def test_bytearray_and_unicode_names_accepted(self):
        req = hp.parse_handoff_request(bytearray(raw(body(group_name="กลุ่มทดสอบ"))))
        self.assertEqual(req.group_name, "กลุ่มทดสอบ")

    def test_names_kept_exact_not_stripped(self):
        req = hp.parse_handoff_request(raw(body(script_name=" FAKE_S2 ")))
        self.assertEqual(req.script_name, " FAKE_S2 ")

    def test_request_is_frozen(self):
        req = hp.parse_handoff_request(raw(body()))
        with self.assertRaises(Exception):
            req.script_name = "OTHER"  # type: ignore[misc]


class ParseInvalidTests(unittest.TestCase):
    def assert_invalid(self, payload, reason=None):
        with self.assertRaises(hp.HandoffInvalid) as ctx:
            hp.parse_handoff_request(payload)
        self.assertIs(ctx.exception.status, S.INVALID)
        if reason is not None:
            self.assertEqual(ctx.exception.reason, reason)
        return ctx.exception

    def test_run_and_sql_fields_rejected(self):  # AC-13, AC-20
        for field in (
            "run",
            "auto_run",
            "execute",
            "action",
            "sql",
            "query",
            "password",
            "host",
            "port",
            "user",
            "database",
            "dsn",
            "connection_string",
            "credentials",
        ):
            for value in (True, "1", "SELECT 1 FROM FAKE_T", 0, None):
                with self.subTest(field=field, value=value):
                    self.assert_invalid(raw(body(**{field: value})), "forbidden_field")

    def test_unknown_field_rejected(self):
        self.assert_invalid(raw(body(extra="x")), "unknown_field")
        self.assert_invalid(raw(body(Script_Name="FAKE_S2")), "unknown_field")

    def test_missing_fields_rejected(self):  # AC-4, AC-G27
        for field in ("version", "request_id", "profile_name", "group_name"):
            data = body()
            del data[field]
            with self.subTest(field=field):
                self.assert_invalid(raw(data), "missing_field")
        # Round 23 (AC-G27): script_name is optional -> group-only request
        data = body()
        del data["script_name"]
        req = hp.parse_handoff_request(raw(data))
        self.assertEqual(req, hp.HandoffRequest("fake-req-001", "FAKE_P1", "FAKE_G1", None))
        self.assertIsNone(req.script_name)

    def test_bad_version(self):
        for value in (0, 2, "1", 1.0, True, None, [1]):
            with self.subTest(value=value):
                self.assert_invalid(raw(body(version=value)), "bad_version")

    def test_bad_request_id(self):
        for value in ("", "a" * 65, "has space", "x/y", "ไทย", 1, None, ["a"]):
            with self.subTest(value=value):
                self.assert_invalid(raw(body(request_id=value)), "bad_request_id")

    def test_bad_names(self):
        bad = (
            "",
            "   ",
            "a" * 257,
            "tab\tname",
            "nl\nname",
            "nul\x00",
            5,
            None,
            True,
            ["FAKE"],
            {"n": 1},
        )
        for field in hp.NAME_FIELDS:
            for value in bad:
                with self.subTest(field=field, value=value):
                    self.assert_invalid(raw(body(**{field: value})), "bad_name")

    def test_name_length_limit_inclusive(self):
        req = hp.parse_handoff_request(raw(body(group_name="g" * 256)))
        self.assertEqual(len(req.group_name), 256)

    def test_payload_size_limit(self):
        filler = "x" * hp.MAX_PAYLOAD_BYTES
        self.assert_invalid(raw(body(pad=filler)), "too_large")
        exact = b" " * (hp.MAX_PAYLOAD_BYTES - len(raw(body()))) + raw(body())
        self.assertEqual(len(exact), hp.MAX_PAYLOAD_BYTES)
        self.assertEqual(hp.parse_handoff_request(exact).request_id, "fake-req-001")

    def test_bad_json_and_types(self):
        self.assert_invalid(b"", "bad_json")
        self.assert_invalid(b"{not json", "bad_json")
        self.assert_invalid(b"\xff\xfe", "bad_json")
        self.assert_invalid(b'{"version": NaN}', "bad_json")
        self.assert_invalid(b"[[[]]]", "not_object")
        self.assert_invalid(raw([body()]), "not_object")
        self.assert_invalid(raw("text"), "not_object")
        self.assert_invalid("{}", "bad_type")
        self.assert_invalid(None, "bad_type")

    def test_deep_nesting_is_invalid_not_crash(self):
        half = hp.MAX_PAYLOAD_BYTES // 2
        self.assert_invalid(b"[" * half + b"]" * half)
        self.assert_invalid(b'{"a":' * 10000 + b"1" + b"}" * 10000)

    def test_duplicate_keys_rejected(self):
        payload = (
            b'{"version":1,"request_id":"r1","profile_name":"FAKE_P1",'
            b'"group_name":"FAKE_G1","script_name":"FAKE_S2",'
            b'"script_name":"FAKE_S3"}'
        )
        self.assert_invalid(payload, "duplicate_field")

    def test_error_reason_never_contains_payload(self):  # AC-10
        secret = "Fake-PW-9999"
        err = self.assert_invalid(raw(body(password=secret, sql="SELECT FAKE_SECRET")))
        self.assertNotIn(secret, str(err))
        self.assertNotIn("FAKE_SECRET", str(err))
        self.assertNotIn(secret, repr(err.args))


class AckTests(unittest.TestCase):  # D7
    def test_statuses(self):
        self.assertEqual(
            [s.value for s in S],
            ["ok", "not_found", "ambiguous", "profile_mismatch", "invalid", "busy"],
        )

    def test_ack_has_exactly_two_fields(self):
        for status in S:
            with self.subTest(status=status):
                data = json.loads(hp.encode_ack("fake-req-001", status))
                self.assertEqual(data, {"request_id": "fake-req-001", "status": status.value})

    def test_ack_is_bytes(self):
        self.assertIsInstance(hp.encode_ack("r1", S.OK), bytes)

    def test_unknown_or_unsafe_request_id_becomes_null(self):
        for rid in (None, "", "SELECT * FROM FAKE_T", "a" * 65, 7):
            with self.subTest(rid=rid):
                data = json.loads(hp.encode_ack(rid, S.INVALID))  # type: ignore[arg-type]
                self.assertEqual(data, {"request_id": None, "status": "invalid"})

    def test_status_must_be_enum(self):
        with self.assertRaises(TypeError):
            hp.encode_ack("r1", "ok")  # type: ignore[arg-type]

    def test_error_classes_map_to_status(self):
        self.assertIs(hp.HandoffInvalid("x").status, S.INVALID)
        self.assertIs(hp.HandoffNotFound("x").status, S.NOT_FOUND)
        self.assertIs(hp.HandoffAmbiguous("x").status, S.AMBIGUOUS)
        self.assertIs(hp.HandoffProfileMismatch("x").status, S.PROFILE_MISMATCH)
        for cls in (
            hp.HandoffInvalid,
            hp.HandoffNotFound,
            hp.HandoffAmbiguous,
            hp.HandoffProfileMismatch,
        ):
            self.assertTrue(issubclass(cls, hp.HandoffError))


class ResolveTests(unittest.TestCase):
    def setUp(self):
        self.groups = groups_fixture()
        self.snapshot = copy.deepcopy(self.groups)

    def tearDown(self):
        self.assertEqual(self.groups, self.snapshot, "groups must not be mutated")

    def resolve(
        self,
        profile="FAKE_P1",
        group="FAKE_G1",
        script="FAKE_S2",
        current="FAKE_P1",
        known=("FAKE_P1", "FAKE_P2"),
    ):
        return hp.resolve_handoff_target(self.groups, profile, group, script, known, current)

    def assert_status(self, exc_type, status, **kw):
        with self.assertRaises(exc_type) as ctx:
            self.resolve(**kw)
        self.assertIs(ctx.exception.status, status)
        return ctx.exception

    def test_exact_match(self):
        self.assertEqual(self.resolve(), hp.ResolvedTarget("FAKE_P1", "FAKE_G1", 1, False))
        self.assertEqual(self.resolve(script="FAKE_S3").script_index, 2)

    def test_same_group_name_other_profile(self):  # AC-7
        target = self.resolve(profile="FAKE_P2", current="FAKE_P2")
        self.assertEqual(target, hp.ResolvedTarget("FAKE_P2", "FAKE_G1", 0, False))

    def test_profile_mismatch_checked_before_search(self):  # D3 -> D23-6, AC-G28
        # Round 23: profile_mismatch now means "Profile unknown to the Connector"
        # and is checked before the Group search.
        err = self.assert_status(
            hp.HandoffProfileMismatch, S.PROFILE_MISMATCH, profile="FAKE_P2", known=("FAKE_P1",)
        )
        self.assertEqual(err.reason, "profile_unknown")
        # unknown Profile wins even when the Group would not exist
        self.assert_status(
            hp.HandoffProfileMismatch, S.PROFILE_MISMATCH, profile="FAKE_P9", group="FAKE_NOPE"
        )
        # a different current Profile is no longer an error: switch_profile
        target = self.resolve(profile="FAKE_P2", current="FAKE_P1")
        self.assertEqual(target, hp.ResolvedTarget("FAKE_P2", "FAKE_G1", 0, True))
        target = self.resolve(profile="FAKE_P1", current="FAKE_P2")
        self.assertEqual(target, hp.ResolvedTarget("FAKE_P1", "FAKE_G1", 1, True))
        self.assertTrue(self.resolve(current="").switch_profile)
        # the lookup stays in the requested Profile: no fallback to the current one
        err = self.assert_status(
            hp.HandoffNotFound, S.NOT_FOUND, profile="FAKE_P2", script="FAKE_S3", current="FAKE_P1"
        )
        self.assertEqual(err.reason, "script_not_found")

    def test_group_not_found(self):  # AC-5
        err = self.assert_status(hp.HandoffNotFound, S.NOT_FOUND, group="FAKE_NOPE")
        self.assertEqual(err.reason, "group_not_found")

    def test_script_not_found(self):  # AC-5
        err = self.assert_status(hp.HandoffNotFound, S.NOT_FOUND, script="FAKE_NOPE")
        self.assertEqual(err.reason, "script_not_found")

    def test_exact_case_and_whitespace(self):  # D4: never guess
        self.assert_status(hp.HandoffNotFound, S.NOT_FOUND, script="fake_s2")
        self.assert_status(hp.HandoffNotFound, S.NOT_FOUND, script="FAKE_S2 ")
        self.assert_status(hp.HandoffNotFound, S.NOT_FOUND, group=" FAKE_G1")
        self.assert_status(hp.HandoffProfileMismatch, S.PROFILE_MISMATCH, profile="fake_p1")
        # case-different group name is a different group, resolved exactly
        target = self.resolve(group="fake_g1")
        self.assertEqual(target, hp.ResolvedTarget("FAKE_P1", "fake_g1", 0, False))

    def test_duplicate_script_is_ambiguous(self):  # AC-6
        err = self.assert_status(hp.HandoffAmbiguous, S.AMBIGUOUS, script="FAKE_DUP")
        self.assertEqual(err.reason, "script_ambiguous")

    def test_duplicate_group_is_ambiguous(self):  # AC-6
        err = self.assert_status(
            hp.HandoffAmbiguous, S.AMBIGUOUS, group="FAKE_GDUP", script="FAKE_S1"
        )
        self.assertEqual(err.reason, "group_ambiguous")

    def test_invalid_names(self):
        for kw in (
            {"profile": ""},
            {"group": "   "},
            {"script": ""},
            {"script": "a" * 257},
            {"group": 3},
            {"current": None},
            {"script": 5},
        ):
            with self.subTest(kw=kw):
                self.assert_status(hp.HandoffInvalid, S.INVALID, **kw)
        # Round 23 (AC-G27/G28): script None is a group-only request, not invalid
        self.assertEqual(
            self.resolve(script=None), hp.ResolvedTarget("FAKE_P1", "FAKE_G1", None, False)
        )

    def test_malformed_entries_are_skipped_not_guessed(self):
        self.groups[:] = [
            None,
            "x",
            {"profile": "FAKE_P1", "name": "FAKE_G1", "scripts": [None, "x", {"name": "FAKE_S2"}]},
        ]
        self.snapshot = copy.deepcopy(self.groups)
        self.assertEqual(self.resolve().script_index, 2)

    def test_group_without_scripts_list(self):
        for scripts in (None, "FAKE_S2", {"name": "FAKE_S2"}):
            self.groups[:] = [{"profile": "FAKE_P1", "name": "FAKE_G1", "scripts": scripts}]
            self.snapshot = copy.deepcopy(self.groups)
            with self.subTest(scripts=scripts):
                self.assert_status(hp.HandoffNotFound, S.NOT_FOUND)

    def test_groups_not_a_list(self):
        self.groups = None  # type: ignore[assignment]
        self.snapshot = None
        self.assert_status(hp.HandoffNotFound, S.NOT_FOUND)

    def test_empty_groups(self):
        self.groups[:] = []
        self.snapshot = []
        self.assert_status(hp.HandoffNotFound, S.NOT_FOUND)

    def test_target_is_frozen_and_has_no_sql(self):
        target = self.resolve()
        self.assertEqual(
            set(hp.ResolvedTarget.__dataclass_fields__),
            {"profile_name", "group_name", "script_index", "switch_profile"},
        )
        with self.assertRaises(Exception):
            target.script_index = 0  # type: ignore[misc]


class IsolationTests(unittest.TestCase):  # AC-11, AC-13: no execution path
    def test_module_has_no_ui_db_or_winapi_imports(self):
        path = hp.__file__
        with open(path, encoding="utf-8") as handle:
            source = handle.read()
        for name in (
            "tkinter",
            "ctypes",
            "sqlalchemy",
            "database_connect_gui",
            "subprocess",
            "threading",
            "socket",
            "pandas",
        ):
            with self.subTest(name=name):
                self.assertNotIn(f"import {name}", source)
                self.assertNotIn(f"from {name}", source)

    def test_no_run_like_public_names(self):
        public = [n for n in dir(hp) if not n.startswith("_")]
        for name in public:
            lowered = name.lower()
            with self.subTest(name=name):
                self.assertNotIn("run", lowered)
                self.assertNotIn("exec", lowered)

    def test_parse_then_resolve_flow(self):
        groups = groups_fixture()
        req = hp.parse_handoff_request(raw(body()))
        target = hp.resolve_handoff_target(
            groups,
            req.profile_name,
            req.group_name,
            req.script_name,
            ("FAKE_P1", "FAKE_P2"),
            "FAKE_P1",
        )
        self.assertEqual(groups[0]["scripts"][target.script_index]["name"], "FAKE_S2")
        ack = json.loads(hp.encode_ack(req.request_id, S.OK))
        self.assertEqual(ack, {"request_id": "fake-req-001", "status": "ok"})


if __name__ == "__main__":
    unittest.main()
