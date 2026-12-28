"""Pure checks on already authenticated proof, grants and authorized field sets."""

from .document import require


def deliver(packet):
    options = packet.get("options")
    require(
        packet.get("situation")
        and packet.get("evidence")
        and isinstance(options, dict)
        and 1 <= len(options) <= 3
        and all(options.values())
        and packet.get("recommendation") in options
        and packet.get("silence") == "blocked",
        "parked-delivery",
    )
    return "parked"


def project(surface, records, rights, subject=None):
    require(surface in ("total", "list", "cache", "projection", "export", "evidence"), "surface")
    visible = {
        key: {field: row[field] for field in rights[key] if field in row}
        for key, row in records.items()
        if rights.get(key) and subject in (None, key)
    }
    return len(visible) if surface == "total" else visible
