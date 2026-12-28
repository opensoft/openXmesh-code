# openXmesh

Send a versioned reference to an in-process receiver. A host supplies
current scope and chooses the receivers. The package needs no checkout
of openXfactory, running service or production credentials.

## Install and test

Use a fresh virtual environment with Python 3.12 in this code leg.

```sh
python -m pip install --only-binary=:all: --require-hashes -r requirements.txt
python -m pip install --no-index --no-deps --no-build-isolation .
python -m pip check
openxmesh --example
tests="$PWD/tests"
(cd /tmp && python -I -B -m unittest discover -s "$tests")
```

The CLI also accepts one JSON object on stdin, limited to 4096 bytes.
It uses a fixed synthetic read-only client. The example below returns
only the state field of item. All fields are required strings.

```json
{"correlation":"first","version":"1.0.0","operation":"evidence","effect":"read","transport":"http","path":"/v1/evidence","job":"none","subject":"item","revision":"r1","reference":"item"}
```

## Host API

```python
import json
from openxmesh import Access, Router, Reply
from openxmesh.__main__ import EXAMPLE

def read(message):
    return Reply("local-ok", {message.subject: {"state": "ready", "detail": "internal"}})

router = Router("read-only", {"reader": read})
access = Access("client-grant", "machine", "user", "item", "r1",
                frozenset({"evidence"}), frozenset({"state"}))
assert router.available(access)["actions"] == {"evidence": "r1"}
assert router.send(json.dumps(EXAMPLE).encode(), access)["evidence"] == {"state": "ready"}
```

The host must authenticate first and provide fresh access on every call.
Use a separate router per trust domain. The bundled catalogs are public
pilot examples. The durable example also maps a writer and scheduled job.
Transports are labels only. Receivers must verify references, permissions,
preconditions, proof and idempotency before any effect. No result grants
approval. Use `park(packet)` to check a decision packet for parked delivery.

A correlation is scoped to one caller on one router. Retries return the
same result without evidence. Conflicts and unresolved deliveries raise
`Finding`. Reconcile uncertainty with the receiver. The bounded ledger
defaults to 1024 entries, rejects new deliveries when full and does not
survive process exit. Use a fresh correlation to request fresh evidence.
See provenance.json for the public reference and source transformations.
