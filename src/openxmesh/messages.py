"""Only the host supplies access and selects the receiving service."""

import re
from dataclasses import dataclass

from .document import Finding, parse, require

MAX_BYTES = 4096


@dataclass(frozen=True)
class Access:
    """The host attests to a current observation for exactly one subject."""

    identity: str
    principal: str
    owner: str
    subject: str
    revision: str
    operations: frozenset[str]
    fields: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Delivery:
    correlation: str
    version: str
    operation: str
    effect: str
    transport: str
    path: str
    job: str
    subject: str
    revision: str
    reference: str


@dataclass(frozen=True)
class Reply:
    """Evidence may include other subjects. Never forward it as-is."""

    code: str
    records: dict[str, dict[str, str]] | None = None


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", value)


def decode(raw):
    require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_BYTES, "message-size")
    try:
        record = parse(raw)
    except (ValueError, RecursionError):
        raise Finding("malformed-message") from None
    require(isinstance(record, dict) and record.keys() == Delivery.__annotations__.keys(), "shape")
    for name, value in record.items():
        if name == "path":
            require(isinstance(value, str) and len(value) <= 128, "path")
        else:
            require(identifier(value), "identifier")
    return Delivery(**record)


def check_access(access, message):
    require(isinstance(access, Access), "access")
    require(access.subject == message.subject and access.revision == message.revision, "scope")
    require(isinstance(access.operations, frozenset) and message.operation in access.operations,
            "permission")
    require(isinstance(access.fields, frozenset), "fields")
