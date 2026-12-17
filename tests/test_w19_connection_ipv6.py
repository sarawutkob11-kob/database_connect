"""W19: IPv6 hosts in get_connection_string (Oracle, PostgreSQL, MySQL).

Pure URL building: nothing connects. Expected strings for ordinary hosts were
captured from the code before W19, so those URLs must not change.
"""

import os
import sys
import unittest

from sqlalchemy.engine import make_url

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database_connect_gui as app  # noqa: E402

SCHEMES = {
    "Oracle": "oracle+oracledb",
    "PostgreSQL": "postgresql+pg8000",
    "MySQL": "mysql+pymysql",
}

# (host typed, address expected in the URL)
IPV6_HOSTS = (
    ("::1", "::1"),
    ("[::1]", "::1"),
    ("[::1]:99", "::1"),
    ("fe80::1", "fe80::1"),
)


def _url(db_type: str, host: str, port: str) -> str:
    return app.DatabaseConnectorGUI.get_connection_string(
        None, db_type, "u", "p", host, port, "d"
    )


def _expected(db_type: str, netloc: str) -> str:
    tail = "?service_name=d" if db_type == "Oracle" else "/d"
    return f"{SCHEMES[db_type]}://u:p@{netloc}{tail}"


class TestIPv6Hosts(unittest.TestCase):
    def test_ipv6_host_is_kept_whole_with_and_without_port(self):
        for db_type in SCHEMES:
            for typed, address in IPV6_HOSTS:
                for port in ("", "1521"):
                    with self.subTest(db=db_type, host=typed, port=port):
                        url = _url(db_type, typed, port)
                        netloc = f"[{address}]" + (f":{port}" if port else "")
                        self.assertEqual(url, _expected(db_type, netloc))
                        parsed = make_url(url)
                        self.assertEqual(parsed.host, address)
                        self.assertEqual(parsed.port, int(port) if port else None)


class TestOrdinaryHostsUnchanged(unittest.TestCase):
    def test_plain_host(self):
        for db_type in SCHEMES:
            for typed in ("h", "db.example.com", "10.0.0.1"):
                with self.subTest(db=db_type, host=typed):
                    self.assertEqual(_url(db_type, typed, ""), _expected(db_type, typed))
                    self.assertEqual(
                        _url(db_type, typed, "1521"), _expected(db_type, f"{typed}:1521")
                    )

    def test_host_with_port_and_port_field_filled(self):
        for db_type in SCHEMES:
            with self.subTest(db=db_type):
                self.assertEqual(_url(db_type, "h:99", "1521"), _expected(db_type, "h:1521"))

    def test_host_with_port_and_empty_port_field(self):
        # behaviour before W19: Oracle cuts, PostgreSQL / MySQL keep as typed
        expected = {"Oracle": "h", "PostgreSQL": "[h:99]", "MySQL": "[h:99]"}
        for db_type, netloc in expected.items():
            with self.subTest(db=db_type):
                self.assertEqual(_url(db_type, "h:99", ""), _expected(db_type, netloc))


class TestPortValidation(unittest.TestCase):
    def test_non_numeric_port_is_refused_for_ipv6(self):
        for db_type in SCHEMES:
            with self.subTest(db=db_type):
                with self.assertRaises(ValueError):
                    _url(db_type, "::1", "abc")


if __name__ == "__main__":
    unittest.main()
