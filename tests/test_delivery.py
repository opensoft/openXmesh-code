import json
import subprocess
import sys
import unittest
from dataclasses import replace
from unittest.mock import Mock

from openxmesh import Access, Finding, Reply, Router
from openxmesh.__main__ import EXAMPLE

ACCESS = Access("client-grant", "machine", "user", "item", "r1",
                frozenset({"evidence"}), frozenset({"state"}))
RAW = json.dumps(EXAMPLE).encode()


def wire(**changes):
    return json.dumps(EXAMPLE | changes).encode()


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.receive = Mock(return_value=Reply("local-ok", {"item": {"state": "ready"}}))
        self.router = Router("read-only", {"reader": self.receive}, capacity=1)

    def test_discovery_is_detached(self):
        first = self.router.available(ACCESS)
        first["versions"].clear()
        first["actions"].clear()
        self.assertEqual(self.router.available(ACCESS),
                         dict(versions=["1.0.0"], actions={"evidence": "r1"}, available=True))

    def test_closed_envelope(self):
        for raw in (
            b"", b"[]", b"{}", b"null", b"\xff", b"[" * 2000, b"x" * 4097,
            b'{"job":"none",' + RAW[1:], wire(owner="user"), wire(operations=["evidence"]),
            wire(version="2.0.0"), wire(job="job"), wire(transport="rpc"), wire(effect="durable"),
            wire(path="/v1/status"), wire(path="https://invalid.example"), wire(path=[]),
            wire(reference=""), wire(revision=False), wire(correlation="bad\n"), wire(subject=1.2),
            wire(reference="../data"), wire(correlation=None), wire(revision="r2"),
        ):
            with self.assertRaises(Finding):
                self.router.send(raw, ACCESS)
        self.receive.assert_not_called()

    def test_replay_and_conflict(self):
        receipt = self.router.send(RAW, ACCESS)
        self.assertEqual(receipt["evidence"], {"state": "ready"})
        retry = self.router.send(RAW, replace(ACCESS, fields=frozenset()))
        self.assertEqual(retry, receipt | dict(replay=True, evidence={}))
        with self.assertRaisesRegex(Finding, "permission"):
            self.router.send(RAW, replace(ACCESS, operations=frozenset()))
        with self.assertRaisesRegex(Finding, "correlation-conflict"):
            self.router.send(wire(reference="other"), ACCESS)
        with self.assertRaisesRegex(Finding, "capacity"):
            self.router.send(wire(correlation="next"), ACCESS)
        self.receive.assert_called_once()

    def test_lost_or_invalid_response(self):
        for outcome in (RuntimeError("internal"), Reply("other"), None,
                        Reply("local-ok", []), Reply("local-ok", False), Reply("local-ok", ""),
                        Reply("local-ok", {"item": {"state": {"hidden": "value"}}})):
            receive = Mock(side_effect=[outcome])
            router = Router("read-only", {"reader": receive})
            for _ in range(2):
                with self.assertRaisesRegex(Finding, "^unresolved$"):
                    router.send(RAW, ACCESS)
            receive.assert_called_once()

    def test_in_flight_duplicate(self):
        def overlapping(_message):
            with self.assertRaisesRegex(Finding, "unresolved"):
                self.router.send(RAW, ACCESS)
            return Reply("local-pending")

        self.receive.side_effect = overlapping
        self.assertEqual(self.router.send(RAW, ACCESS)["result"], "pending")
        self.receive.assert_called_once()

    def test_missing_receiver_and_mode(self):
        with self.assertRaisesRegex(Finding, "no-receiver"):
            Router("read-only", {}).send(RAW, ACCESS)
        with self.assertRaisesRegex(Finding, "mode"):
            Router("../profile", {})

    def test_cli(self):
        def run(raw):
            return subprocess.run([sys.executable, "-I", "-m", "openxmesh"], input=raw,
                                  capture_output=True, timeout=20, check=False)

        ok = run(RAW)
        self.assertEqual(ok.returncode, 0)
        self.assertEqual(json.loads(ok.stdout)["evidence"], {"state": "ready"})
        bad = run(wire(owner="secret"))
        self.assertEqual(bad.returncode, 1)
        self.assertEqual(bad.stdout, b"")
        self.assertEqual(bad.stderr, b'{"error":"refused"}\n')
