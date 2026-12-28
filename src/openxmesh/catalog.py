"""Load only bundled pilot profiles and match a host-attested caller."""

from .bindings import check_bindings, discover
from .document import DATA, load_pair, require

ADDRESS = ("version", "operation", "transport", "path", "effect", "job")


class Catalog:
    def __init__(self, mode):
        require(mode in ("durable", "read-only"), "mode")
        examples = DATA / "examples"
        self.profile, inventory = load_pair(
            examples / f"{mode}.json", examples / f"{mode}-inventory.json"
        )
        require(self.profile["mode"] == mode, "mode")
        check_bindings(self.profile, inventory)
        self.routes = {}
        for caller in inventory["callers"]:
            identity = caller["identity"], caller["principal"], caller["owner"]
            for request in caller["requests"]:
                key = identity + tuple(request[k] for k in ADDRESS)
                require(key not in self.routes, "ambiguous-route")
                self.routes[key] = next(
                    b for b in self.profile["bindings"]
                    if (b["version"], b["id"]) == (request["version"], request["operation"])
                )

    def resolve(self, access, message):
        key = (access.identity, access.principal, access.owner)
        route = self.routes.get(key + tuple(getattr(message, k) for k in ADDRESS))
        require(route is not None, "route")
        return route

    def available(self, access):
        key = (access.identity, access.principal, access.owner)
        allowed = {b["id"] for k, b in self.routes.items() if k[:3] == key}
        observed = {op: access.revision for op in allowed}
        result = discover(self.profile, observed, access.operations)
        result["versions"] = list(result["versions"])
        return result
