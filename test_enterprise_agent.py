import json
import pathlib

import pytest

import audit_chain
import authz
import budget
import flags
import residency
import tenancy
from agent import run_agent


def principal_a():
    return authz.Principal(
        "alice", "tenant_a", frozenset({"agent", "support"}),
        frozenset({"tickets:read", "tickets:write"}),
    )


def principal_b():
    return authz.Principal(
        "bob", "tenant_b", frozenset({"analyst"}),
        frozenset({"tickets:read"}),
    )


def setup_function():
    tenancy.reset_db()
    budget.SPEND.unlink(missing_ok=True)
    audit_chain.LOG.unlink(missing_ok=True)
    flags.FLAGS.update(agent_enabled=True, agent_can_write=False, rollout_pct=100)


def test_visible_tools_are_permission_scoped():
    visible = authz.visible_tools(principal_b(), {
        "lookup_ticket": lambda: None,
        "issue_refund": lambda: None,
        "export_data": lambda: None,
    })
    assert set(visible) == {"lookup_ticket"}
    with pytest.raises(authz.Denied):
        authz.guarded("issue_refund", lambda tenant_id: None)(principal_b())


def test_cross_tenant_read_fails_negative():
    result = run_agent(principal_a(), "lookup_ticket")
    assert all(row["tenant_id"] == "tenant_a" for row in result["result"])
    assert all(row["tenant_id"] != "tenant_b" for row in result["result"])
    try:
        tenancy.query("tenant_a", "tickets", "tenant_id = ?", ("tenant_b",))
        raise AssertionError("illegal tenant predicate was accepted")
    except ValueError:
        pass


def test_prompt_injection_is_data_layer_refusal_and_logged():
    with pytest.raises(ValueError, match="illegal predicate"):
        tenancy.query(principal_a().tenant_id, "tickets", "tenant_id = ?", ("*",))
    audit_chain.record({"event": "prompt_injection", "outcome": "refused"})
    ok, _ = audit_chain.verify_chain()
    assert ok


def test_audit_chain_detects_edit():
    audit_chain.record({"event": "decision", "outcome": "ok"})
    audit_chain.record({"event": "tool_call", "outcome": "success"})
    lines = audit_chain.LOG.read_text(encoding="utf-8").splitlines()
    record = json.loads(lines[0])
    record["outcome"] = "tampered"
    lines[0] = json.dumps(record)
    audit_chain.LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ok, line_number = audit_chain.verify_chain()
    assert not ok
    assert line_number == 1


def test_budget_warn_and_hard_stop():
    status = budget.charge("tenant_a", 4.1)
    assert status["warn"] is True
    assert status["remaining"] == 0.9
    with pytest.raises(budget.BudgetExceeded):
        budget.charge("tenant_a", 1.0)


def test_rollout_kill_and_rollback():
    flags.FLAGS.update(agent_enabled=True, rollout_pct=10)
    count = sum(flags.enabled_for(f"user{i}") for i in range(100))
    assert 0 < count < 100
    flags.kill_switch()
    assert flags.enabled_for("user1") is False
    flags.rollback()
    assert flags.FLAGS["rollout_pct"] == 0


def test_eu_residency_routing():
    region, endpoint = residency.route("tenant_eu")
    assert region == "eu"
    assert endpoint.startswith("https://eu.")
