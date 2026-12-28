"""Bounded in-process routing. The application owns its receivers."""

from threading import Lock
from typing import Callable

from .bindings import translate
from .catalog import Catalog
from .disclosure import project
from .document import Finding, require
from .messages import Access, Delivery, Reply, check_access, decode, identifier


def _evidence(reply, route, subject, fields):
    if route["role"] != "evidence" or not fields:
        return {}
    records = {} if reply.records is None else reply.records
    require(isinstance(records, dict), "records")
    row = records.get(subject, {})
    require(isinstance(row, dict), "row")
    allowed = project("evidence", {subject: row}, {subject: fields}, subject)[subject]
    require(all(isinstance(value, str) for value in allowed.values()), "evidence-type")
    return allowed


class Router:
    def __init__(self, mode: str, receivers: dict[str, Callable[[Delivery], Reply]], *, capacity=1024):
        require(type(capacity) is int and capacity > 0, "capacity")
        self._catalog = Catalog(mode)
        self._receivers = dict(receivers)
        self._capacity = capacity
        self._lock = Lock()
        self._receipts = {}

    def available(self, access: Access):
        require(isinstance(access, Access) and identifier(access.subject)
                and identifier(access.revision) and isinstance(access.operations, frozenset), "scope")
        return self._catalog.available(access)

    def _reserve(self, key, message):
        with self._lock:
            if key in self._receipts:
                previous, result = self._receipts[key]
                require(previous == message, "correlation-conflict")
                require(result is not None, "unresolved")
                return result
            require(len(self._receipts) < self._capacity, "capacity")
            self._receipts[key] = message, None
            return None

    def send(self, raw: bytes, access: Access):
        """Return a receipt. A replay never carries historical evidence."""
        message = decode(raw)
        check_access(access, message)
        route = self._catalog.resolve(access, message)
        receive = self._receivers.get(route["service"])
        require(callable(receive), "no-receiver")
        key = (access.identity, access.principal, access.owner, message.correlation)
        result = self._reserve(key, message)
        replay = result is not None
        evidence = {}
        if not replay:
            try:
                reply = receive(message)
                require(isinstance(reply, Reply) and reply.code in route["codes"], "reply")
                result = translate(self._catalog.profile, reply.code)
                if result == "ok":
                    evidence = _evidence(reply, route, access.subject, access.fields)
            except Exception:
                # The receiver may have consumed the reference. Keep its reservation.
                raise Finding("unresolved") from None
            with self._lock:
                self._receipts[key] = message, result
        return dict(correlation=message.correlation, operation=message.operation,
                    result=result, replay=replay, evidence=evidence)
