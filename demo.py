import datetime
import json
import pathlib
import shutil

import authz
import audit_chain
import budget
import flags
import tenancy
from agent import run_agent


def main() -> None:
    tenancy.seed_data()
    flags.FLAGS.update(agent_enabled=True, agent_can_write=False, rollout_pct=100)
    principal_a = authz.Principal(
        "alice", "tenant_a", frozenset({"agent", "support"}),
        frozenset({"tickets:read", "tickets:write"}),
    )
    principal_b = authz.Principal(
        "bob", "tenant_b", frozenset({"analyst"}),
        frozenset({"tickets:read"}),
    )

    print(json.dumps(run_agent(principal_a, "lookup_ticket"), indent=2))
    print(json.dumps(run_agent(principal_b, "lookup_ticket"), indent=2))

    try:
        run_agent(principal_b, "issue_refund", invoice_id=1, amount=1.0)
    except authz.Denied as exc:
        print(f"DENIED: {exc}")

    cross_tenant = run_agent(principal_a, "lookup_ticket")
    print("TENANT-A RESULT:", cross_tenant["result"])

    budget.SPEND.unlink(missing_ok=True)
    warning = budget.charge("tenant_a", 4.1)
    print("BUDGET 82%:", json.dumps(warning))
    try:
        budget.charge("tenant_a", 1.0)
    except budget.BudgetExceeded as exc:
        print("HARD STOP:", exc)

    flags.FLAGS.update(agent_enabled=True, agent_can_write=False, rollout_pct=10)
    in_rollout = [f"user{i}" for i in range(100) if flags.enabled_for(f"user{i}")]
    print("10% ROLLOUT (enabled):", len(in_rollout))
    print("KILL/ROLLBACK:", json.dumps(flags.timed_kill_switch_rollback()))
    print("AUDIT VERIFY:", audit_chain.verify_chain())


if __name__ == "__main__":
    main()
