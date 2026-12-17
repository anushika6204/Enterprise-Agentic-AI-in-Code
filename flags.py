import hashlib
import time


FLAGS = {"agent_enabled": True, "agent_can_write": False, "rollout_pct": 10}


def enabled_for(user_id: str) -> bool:
    if not FLAGS["agent_enabled"]:
        return False
    bucket = int(hashlib.sha256(user_id.encode("utf-8")).hexdigest(), 16) % 100
    return bucket < FLAGS["rollout_pct"]


def kill_switch() -> str:
    FLAGS["agent_enabled"] = False
    return "agent disabled for all users"


def rollback() -> str:
    FLAGS["agent_enabled"] = True
    FLAGS["rollout_pct"] = 0
    return "agent restored with rollout_pct=0"


def timed_kill_switch_rollback() -> dict:
    start = time.monotonic()
    flags_killed = kill_switch()
    killed_at = time.monotonic()
    flags_restored = rollback()
    restored_at = time.monotonic()
    return {
        "kill_switch": flags_killed,
        "rollback": flags_restored,
        "kill_seconds": round(killed_at - start, 6),
        "rollback_seconds": round(restored_at - start, 6),
    }
