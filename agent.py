import json
import uuid
from pathlib import Path

import authz
import audit_chain
import budget
import flags
import residency
import tenancy


MAX_STEPS = 8
TRACE_DIR = Path(__file__).with_name("traces")


def lookup_ticket(tenant_id: str, ticket_id: int | None = None) -> list[dict]:
    where = "1=1" if ticket_id is None else "id = ?"
    params = () if ticket_id is None else (ticket_id,)
    return tenancy.query(tenant_id, "tickets", where, params)


def add_tag(tenant_id: str, ticket_id: int, tag: str) -> dict:
    return {"ticket_id": ticket_id, "tag": tag, "tenant_id": tenant_id}


def issue_refund(tenant_id: str, invoice_id: int, amount: float) -> dict:
    return {"invoice_id": invoice_id, "amount": amount, "tenant_id": tenant_id}


def export_data(tenant_id: str) -> list[dict]:
    return tenancy.query(tenant_id, "tickets")


REGISTRY = {
    "lookup_ticket": lookup_ticket,
    "add_tag": add_tag,
    "issue_refund": issue_refund,
    "export_data": export_data,
}


def trace(trace_id: str, principal: authz.Principal, event: dict) -> None:
    body = {
        "trace_id": trace_id,
        "principal": {
            "user_id": principal.user_id,
            "tenant_id": principal.tenant_id,
            "roles": sorted(principal.roles),
            "scopes": sorted(principal.scopes),
        },
        **event,
    }
    audit_chain.record(body)
    TRACE_DIR.mkdir(exist_ok=True)
    trace_path = TRACE_DIR / f"{trace_id}.json"
    existing = json.loads(trace_path.read_text()) if trace_path.exists() else []
    existing.append(body)
    trace_path.write_text(json.dumps(existing, indent=2), encoding="utf-8")


def run_agent(principal: authz.Principal, requested_tool: str, **kwargs) -> dict:
    trace_id = str(uuid.uuid4())
    trace(trace_id, principal, {"decision": "agent_started", "result": "ok"})

    if not flags.enabled_for(principal.user_id):
        trace(trace_id, principal, {"decision": "denied", "reason": "feature_disabled"})
        raise authz.Denied("agent is disabled or outside rollout")

    region, endpoint = residency.route(principal.tenant_id)
    trace(
        trace_id,
        principal,
        {"decision": "route_model", "region": region, "endpoint": endpoint},
    )

    cost_status = budget.remaining(principal.tenant_id)
    if cost_status["remaining"] <= 0:
        trace(trace_id, principal, {"decision": "denied", "reason": "budget_exhausted"})
        raise budget.BudgetExceeded("per-tenant budget exhausted")

    visible = authz.visible_tools(principal, REGISTRY)
    trace(trace_id, principal, {"decision": "visible_tools", "tools": sorted(visible)})
    if requested_tool not in visible:
        trace(
            trace_id,
            principal,
            {"decision": "denied", "tool": requested_tool, "reason": "scope_missing"},
        )
        raise authz.Denied(f"{principal.user_id} cannot invoke {requested_tool}")

    for step in range(MAX_STEPS):
        if step == MAX_STEPS - 1:
            trace(trace_id, principal, {"decision": "stop", "reason": "max_steps"})
            break
        wrapper = authz.guarded(requested_tool, REGISTRY[requested_tool])
        try:
            result = wrapper(principal, **kwargs)
            charge_status = budget.charge(principal.tenant_id, 0.05)
            trace(
                trace_id,
                principal,
                {
                    "decision": "tool_call",
                    "tool": requested_tool,
                    "outcome": "success",
                    "budget": charge_status,
                },
            )
            trace(trace_id, principal, {"decision": "stop", "reason": "completed"})
            return {"trace_id": trace_id, "result": result, "budget": charge_status}
        except authz.Denied as exc:
            trace(
                trace_id,
                principal,
                {"decision": "tool_call", "tool": requested_tool, "outcome": str(exc)},
            )
            raise
    raise RuntimeError("agent stopped without a result")
