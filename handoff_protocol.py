"""Planning Progress handoff protocol: validation, ACK and target resolution.

Pure Python (Round 20 T2). No Tk, no WinAPI, no database access and no path
to execution: a request can only *name* a Group, or a Script inside it
(Profile + Group [+ Script], exact match, D4). Fields that could start a run
or carry SQL/credentials are rejected by the allowlist (Round 21, AC-13, AC-20).

Round 23: `script_name` is optional (group-only request) and the target is
resolved in the *requested* Profile, which only has to exist in the
Connector; the caller switches Profile when `switch_profile` is set.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Collection, Dict, List, Mapping, Optional, Sequence, Tuple

PROTOCOL_VERSION = 1
MAX_PAYLOAD_BYTES = 64 * 1024
MAX_NAME_CHARS = 256
REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}")

VERSION_FIELD = "version"
NAME_FIELDS: Tuple[str, ...] = ("profile_name", "group_name", "script_name")
ALLOWED_FIELDS = frozenset((VERSION_FIELD, "request_id") + NAME_FIELDS)
# script_name may be left out (group-only request, Round 23).
REQUIRED_FIELDS = frozenset((VERSION_FIELD, "request_id", "profile_name", "group_name"))
# Not needed for the allowlist (any other field is already rejected); kept so
# the reason code can tell a run/SQL/credential attempt from a typo.
FORBIDDEN_FIELDS = frozenset(
    (
        "run",
        "auto_run",
        "execute",
        "action",
        "sql",
        "query",
        "password",
        "pwd",
        "user",
        "username",
        "host",
        "port",
        "database",
        "dsn",
        "connection",
        "connection_string",
        "credentials",
    )
)
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


class HandoffStatus(str, Enum):
    """ACK status codes (D7). The only outcome sent back to the caller."""

    OK = "ok"
    NOT_FOUND = "not_found"
    AMBIGUOUS = "ambiguous"
    PROFILE_MISMATCH = "profile_mismatch"
    INVALID = "invalid"
    BUSY = "busy"


class HandoffError(Exception):
    """Rejected request. `reason` is a fixed code, never request content."""

    status = HandoffStatus.INVALID

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class HandoffInvalid(HandoffError):
    status = HandoffStatus.INVALID


class HandoffNotFound(HandoffError):
    status = HandoffStatus.NOT_FOUND


class HandoffAmbiguous(HandoffError):
    status = HandoffStatus.AMBIGUOUS


class HandoffProfileMismatch(HandoffError):
    status = HandoffStatus.PROFILE_MISMATCH


@dataclass(frozen=True)
class HandoffRequest:
    """A validated request: reference names only, no SQL or run flag.

    `script_name` None = group-only request (select the Group, no Script).
    """

    request_id: str
    profile_name: str
    group_name: str
    script_name: Optional[str] = None


@dataclass(frozen=True)
class ResolvedTarget:
    """One Group (and optionally one Script, by index inside
    `group["scripts"]` at resolve time) in the requested Profile."""

    profile_name: str
    group_name: str
    script_index: Optional[int]  # None = group-only
    switch_profile: bool  # requested Profile differs from the current one


def is_valid_request_id(value: Any) -> bool:
    return isinstance(value, str) and REQUEST_ID_PATTERN.fullmatch(value) is not None


def _is_valid_name(value: Any) -> bool:
    return (
        isinstance(value, str)
        and 0 < len(value) <= MAX_NAME_CHARS
        and bool(value.strip())
        and not _CONTROL_CHARS.search(value)
    )


def _reject_duplicate_keys(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise HandoffInvalid("duplicate_field")
        result[key] = value
    return result


def _reject_constant(_name: str) -> Any:
    raise HandoffInvalid("bad_json")


def _decode_object(payload: Any) -> Dict[str, Any]:
    if not isinstance(payload, (bytes, bytearray)):
        raise HandoffInvalid("bad_type")
    if len(payload) > MAX_PAYLOAD_BYTES:
        raise HandoffInvalid("too_large")
    try:
        text = bytes(payload).decode("utf-8")
        data = json.loads(
            text, object_pairs_hook=_reject_duplicate_keys, parse_constant=_reject_constant
        )
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise HandoffInvalid("bad_json") from None
    if not isinstance(data, dict):
        raise HandoffInvalid("not_object")
    return data


def _check_fields(data: Mapping[str, Any]) -> None:
    extra = set(data) - ALLOWED_FIELDS
    if extra & FORBIDDEN_FIELDS:
        raise HandoffInvalid("forbidden_field")
    if extra:
        raise HandoffInvalid("unknown_field")
    if REQUIRED_FIELDS - set(data):
        raise HandoffInvalid("missing_field")


def parse_handoff_request(payload: bytes) -> HandoffRequest:
    """Validate a raw request; raise HandoffInvalid on any problem."""
    data = _decode_object(payload)
    _check_fields(data)
    version = data[VERSION_FIELD]
    if type(version) is not int or version != PROTOCOL_VERSION:
        raise HandoffInvalid("bad_version")
    if not is_valid_request_id(data["request_id"]):
        raise HandoffInvalid("bad_request_id")
    for field in NAME_FIELDS:
        if field in data and not _is_valid_name(data[field]):
            raise HandoffInvalid("bad_name")
    return HandoffRequest(
        data["request_id"], data["profile_name"], data["group_name"], data.get("script_name")
    )


def encode_ack(request_id: Optional[str], status: HandoffStatus) -> bytes:
    """ACK with exactly `request_id` and `status`; bad ids are sent as null."""
    if not isinstance(status, HandoffStatus):
        raise TypeError("status must be HandoffStatus")
    safe_id = request_id if is_valid_request_id(request_id) else None
    body = {"request_id": safe_id, "status": status.value}
    return json.dumps(body, ensure_ascii=True, separators=(",", ":")).encode("ascii")


def _matching_groups(
    groups: Sequence[Any], profile_name: str, group_name: str
) -> List[Mapping[str, Any]]:
    return [
        g
        for g in groups
        if isinstance(g, Mapping)
        and g.get("profile") == profile_name
        and g.get("name") == group_name
    ]


def _matching_script_indexes(group: Mapping[str, Any], script_name: str) -> List[int]:
    scripts = group.get("scripts")
    if not isinstance(scripts, (list, tuple)):
        return []
    return [
        i for i, s in enumerate(scripts) if isinstance(s, Mapping) and s.get("name") == script_name
    ]


def _single(matches: Sequence[Any], what: str) -> Any:
    if not matches:
        raise HandoffNotFound(f"{what}_not_found")
    if len(matches) > 1:
        raise HandoffAmbiguous(f"{what}_ambiguous")
    return matches[0]


def resolve_handoff_target(
    groups: Sequence[Any],
    profile_name: str,
    group_name: str,
    script_name: Optional[str],
    known_profiles: Collection[str],
    current_profile: str,
) -> ResolvedTarget:
    """Exact Profile + Group [+ Script] lookup (D4) in the requested Profile.

    The Profile only has to be one the Connector knows (`known_profiles`);
    a different current Profile is not an error, it sets `switch_profile`.
    `script_name` None = group-only (`script_index` None). Never guesses and
    never mutates `groups`. Raises HandoffProfileMismatch, HandoffNotFound,
    HandoffAmbiguous or HandoffInvalid.
    """
    names = [profile_name, group_name]
    if script_name is not None:
        names.append(script_name)
    if not all(_is_valid_name(n) for n in names) or not isinstance(current_profile, str):
        raise HandoffInvalid("bad_name")
    if profile_name not in known_profiles:
        raise HandoffProfileMismatch("profile_unknown")
    if not isinstance(groups, (list, tuple)):
        raise HandoffNotFound("group_not_found")
    group = _single(_matching_groups(groups, profile_name, group_name), "group")
    index: Optional[int] = None
    if script_name is not None:
        index = _single(_matching_script_indexes(group, script_name), "script")
    return ResolvedTarget(
        profile_name, group_name, index, switch_profile=profile_name != current_profile
    )
