"""Read-only fixture client. Supply one JSON request on stdin or use --example."""

import argparse
import json
import sys

from . import Access, Finding, Reply, Router
from .messages import MAX_BYTES

EXAMPLE = dict(correlation="first", version="1.0.0", operation="evidence", effect="read",
               transport="http", path="/v1/evidence", job="none", subject="item",
               revision="r1", reference="item")


def _sample(_message):
    return Reply("local-ok", {"item": {"state": "ready", "detail": "internal"}})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--example", action="store_true", help="send a synthetic evidence request")
    args = parser.parse_args()
    raw = json.dumps(EXAMPLE).encode() if args.example else sys.stdin.buffer.read(MAX_BYTES + 1)
    access = Access("client-grant", "machine", "user", "item", "r1",
                    frozenset({"evidence"}), frozenset({"state"}))
    try:
        receipt = Router("read-only", {"reader": _sample}).send(raw, access)
    except Finding:
        print('{"error":"refused"}', file=sys.stderr)
        return 1
    print(json.dumps(receipt, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
