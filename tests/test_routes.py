import hashlib
import json
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

from openxmesh import Access, Finding, Reply, Router, park
from openxmesh.__main__ import EXAMPLE
from openxmesh.bindings import check_bindings
from openxmesh.document import DATA, load_pair

ACCESS = Access("client-grant", "machine", "user", "item", "r1",
                frozenset({"evidence"}), frozenset({"state"}))
RAW = json.dumps(EXAMPLE).encode()


def pair(mode):
    examples = DATA / "examples"
    return load_pair(examples / f"{mode}.json", examples / f"{mode}-inventory.json")


class Routes(unittest.TestCase):
    def test_inventories(self):
        count = 0
        for mode in ("read-only", "durable"):
            _, inventory = pair(mode)
            receivers = {key: Mock(return_value=Reply("local-ok")) for key in ("reader", "writer")}
            router = Router(mode, receivers)
            for caller in inventory["callers"]:
                operations = frozenset(r["operation"] for r in caller["requests"])
                access = replace(ACCESS, identity=caller["identity"], owner=caller["owner"],
                                 principal=caller["principal"], operations=operations)
                self.assertEqual(router.available(access)["actions"], dict.fromkeys(operations, "r1"))
                for request in caller["requests"]:
                    count += 1
                    wire = EXAMPLE | request | {"correlation": str(count)}
                    del wire["alias"]
                    result = router.send(json.dumps(wire).encode(), access)
                    self.assertEqual(result, dict(correlation=str(count), operation=wire["operation"],
                                                  replay=False, result="ok", evidence={}))
                    service = "reader" if request["effect"] == "read" else "writer"
                    message = receivers[service].call_args.args[0]
                    self.assertEqual(vars(message), wire)
        self.assertEqual(count, 20)

    def test_outcomes_and_visibility(self):
        profile, _ = pair("durable")
        records = {"item": {"state": "ready", "hidden": "no"}, "another": {"state": "no"}}
        receive = Mock()
        router = Router("durable", {"reader": receive})
        for outcome in profile["outcomes"]:
            receive.return_value = Reply(outcome["code"], records)
            raw = json.dumps(EXAMPLE | {"correlation": outcome["code"]}).encode()
            receipt = router.send(raw, ACCESS)
            self.assertEqual(receipt["result"], outcome["result"])
            expected = {"state": "ready"} if outcome["result"] == "ok" else {}
            self.assertEqual(receipt["evidence"], expected)
        self.assertEqual(receive.call_count, 9)
        receive.return_value = Reply("local-ok", records)
        self.assertEqual(router.send(RAW, replace(ACCESS, fields=frozenset()))["evidence"], {})
        status = EXAMPLE | {"correlation": "s", "operation": "status", "path": "/v1/status"}
        access = replace(ACCESS, operations=frozenset({"status"}))
        self.assertEqual(router.send(json.dumps(status).encode(), access)["evidence"], {})

    def test_inventory_scope(self):
        receive = Mock(return_value=Reply("local-ok"))
        for mode in ("durable", "read-only"):
            router = Router(mode, {"reader": receive, "writer": receive})
            for change in (dict(principal="human"), dict(owner="other"), dict(identity="job-grant"),
                           dict(revision="r2"), dict(subject="other"), dict(operations=frozenset()),
                           dict(operations="evidence"), dict(fields="state")):
                with self.assertRaises(Finding):
                    router.send(RAW, replace(ACCESS, **change))
            access = replace(ACCESS, operations=frozenset({"command"}))
            scheduled = EXAMPLE | dict(operation="command", effect="durable", job="job",
                                       path="/schedule/command", transport="schedule")
            with self.assertRaisesRegex(Finding, "route"):
                router.send(json.dumps(scheduled).encode(), access)
        receive.assert_not_called()

    def test_parked_packet(self):
        packet = dict(situation="held", evidence="ref", options={"a": "wait"},
                      recommendation="a", silence="blocked")
        self.assertEqual(park(packet), "parked")
        for change in (dict(silence="go"), dict(options={}), dict(evidence=None),
                       dict(recommendation="bad"), dict(options=dict.fromkeys("abcd", "wait"))):
            with self.assertRaises(Finding):
                park(packet | change)

    def test_mapping_drift(self):
        for field in ("path", "job", "effect", "operation", "version"):
            profile, inventory = pair("durable")
            inventory["callers"][-1]["requests"][0][field] = "unexpected"
            with self.assertRaises(Finding):
                check_bindings(profile, inventory)

    def test_exact_sources(self):
        source = Path(__file__).resolve().parents[1]
        provenance = json.loads((source / "provenance.json").read_bytes())
        for entry in provenance["files"]:
            if entry["mode"] == "exact":
                data = (source / entry["destination"]).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256"])
