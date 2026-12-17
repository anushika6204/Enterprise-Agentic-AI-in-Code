# Enterprise Agentic AI in Code

This Python project demonstrates the mandatory enterprise controls:

- Deny-by-default, scope-based tool authorization
- Server-side tenant isolation
- Hash-chained append-only audit records
- Per-tenant daily spending budgets
- Feature rollout, kill switch, and rollback
- EU residency routing

## Setup

Requires Python 3.11 or newer.

```powershell
py -m pip install -r requirements.txt
py -m pytest -q
py demo.py
```

## Run individual controls

- Authorization and visible tools: `py demo.py`
- Negative tests: `py -m pytest -q test_enterprise_agent.py`
- Audit chain verifier: `py -c "import audit_chain; print(audit_chain.verify_chain())"`
- Demolish an audit line to test tamper detection:
  `py -c "from pathlib import Path; p=Path('audit_chain.jsonl'); p.write_text(p.read_text().replace('\"ok\"','\"tampered\"',1)); print(__import__('audit_chain').verify_chain())"`

Before rerunning the demo, delete `audit_chain.jsonl`, `enterprise.db`, and `spend.json` if clean evidence is needed.

## Permission matrix

| Tool | Required scope | Roles expected |
|---|---|---|
| lookup_ticket | tickets:read | support, analyst, agent |
| add_tag | tickets:write | support, agent |
| issue_refund | billing:write | billing operator |
| export_data | data:export | data administrator |

Every call receives a `Principal`; no tool accepts a caller-supplied tenant ID. The tool wrapper overwrites tenant scope from the authenticated principal.

## Threat model

| Threat | Control | Test | Evidence |
|---|---|---|---|
| Prompt injection | Model instructions cannot change authorization or tenant scope; tenant is enforced in SQL and tools | Injection predicate with `tenant_id = ?` is rejected | `test_prompt_injection...` |
| Data exfiltration | Tenant predicate is forced by data layer; no raw SQL and table allowlist | Cross-tenant ticket result contains no tenant B data | `test_cross_tenant_read_fails_negative` |
| Over-permissioned tools | Declared scope plus deny-by-default wrapper and hidden tool registry | Refund denied for read-only principal | Authorization negative test |
| Runaway spend | Pre-call daily budget check and hard stop before tool execution | Charge 82%, then attempt 1 USD over 5 USD cap | `test_budget_warn_and_hard_stop` |

## 300-word reflection

The implementation treats identity and tenant context as server-side security state rather than model state. The `Principal` dataclass binds a user, tenant, roles, and scopes to each call. The tool wrapper rejects undeclared tools and missing scopes before execution, and `visible_tools` prevents denied tools from entering the caller-visible tool list. This addresses both direct misuse and accidental tool selection. It is important that the principal is created from the authenticated session: accepting identity or tenant fields in model output would turn the model into a security boundary.

Tenant isolation is implemented in `tenancy.query`. It allowlists tables, rejects predicates that mention tenant_id or contain SQL chaining, and always supplies tenant_id as a bound parameter. The database itself stores tenant_id on each table. Tests prove that even an attempted cross-tenant predicate does not widen the result. For a real deployment, SQLite should be replaced with a tenant-encrypted datastore and least-privilege service credentials.

The audit system appends JSON Lines records containing an UTC timestamp, previous hash, event, and current hash. Verification walks every record, compares `prev` pointers, and recomputes hashes. An edit or deletion changes the chain result and its exact record number. Audit integrity is strongest when the log is written by a separate append-only sink with restricted application permissions.

Cost governance charges only through a pre-authorized budget function. It warns at 80 percent and rejects both exhausted and would-exceed charges. The feature flag has a deterministic rollout, global kill switch, and zero-percent rollback path. A timed demonstration records kill and rollback latency.

Residency routing maps EU tenants exclusively to an EU endpoint. This is an in-memory policy in the assessment project; production should use signed tenant metadata and verified regional destinations. Limitations include using SQLite and local JSON rather than a distributed durable service. A production rollout would add HMAC-signed audit nodes, database row-level security, distributed budgets, secrets management, observability, and incident runbooks.
