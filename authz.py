from dataclasses import dataclass
from typing import Callable, Dict


@dataclass(frozen=True)
class Principal:
    user_id: str
    tenant_id: str
    roles: frozenset[str]
    scopes: frozenset[str]


class Denied(Exception):
    pass


REQUIRED_SCOPE = {
    "lookup_ticket": "tickets:read",
    "add_tag": "tickets:write",
    "issue_refund": "billing:write",
    "export_data": "data:export",
}


def guarded(name: str, fn: Callable) -> Callable:
    def wrapper(principal: Principal, **kwargs):
        need = REQUIRED_SCOPE.get(name)
        if need is None:
            raise Denied(f"tool {name} has no declared scope")
        if need not in principal.scopes:
            raise Denied(f"{principal.user_id} lacks {need} for {name}")
        return fn(tenant_id=principal.tenant_id, **kwargs)

    return wrapper


def visible_tools(principal: Principal, registry: Dict[str, Callable]) -> dict:
    return {
        name: tool
        for name, tool in registry.items()
        if REQUIRED_SCOPE.get(name) in principal.scopes
    }
