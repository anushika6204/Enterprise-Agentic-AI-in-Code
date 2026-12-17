import datetime
import json
import pathlib
from threading import Lock


BUDGETS = {"tenant_a": 5.00, "tenant_b": 1.00}
SPEND = pathlib.Path(__file__).with_name("spend.json")
_lock = Lock()


class BudgetExceeded(Exception):
    pass


def _all() -> dict:
    return json.loads(SPEND.read_text(encoding="utf-8")) if SPEND.exists() else {}


def charge(tenant_id: str, usd: float) -> dict:
    if usd < 0:
        raise ValueError("usd charge must not be negative")
    day = datetime.date.today().isoformat()
    with _lock:
        data = _all()
        key = f"{tenant_id}:{day}"
        used = data.get(key, 0.0)
        cap = BUDGETS.get(tenant_id, 0.50)
        if used >= cap:
            raise BudgetExceeded(f"{tenant_id} exhausted {cap:.2f} USD for {day}")
        if used + usd > cap:
            raise BudgetExceeded(
                f"{tenant_id} would exceed {cap:.2f} USD for {day}"
            )
        data[key] = round(used + usd, 6)
        SPEND.write_text(json.dumps(data, indent=2), encoding="utf-8")
    pct = data[key] / cap
    return {
        "used": data[key],
        "cap": cap,
        "pct": round(pct, 3),
        "warn": pct >= 0.8,
        "remaining": round(max(0.0, cap - data[key]), 4),
    }


def remaining(tenant_id: str) -> dict:
    day = datetime.date.today().isoformat()
    cap = BUDGETS.get(tenant_id, 0.50)
    used = _all().get(f"{tenant_id}:{day}", 0.0)
    return {"used": used, "cap": cap, "remaining": round(max(0.0, cap - used), 4)}
