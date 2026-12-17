import datetime
import hashlib
import json
import pathlib
import threading


LOG = pathlib.Path(__file__).with_name("audit_chain.jsonl")
_lock = threading.Lock()


def _last_hash() -> str:
    if not LOG.exists():
        return "genesis"
    lines = LOG.read_text(encoding="utf-8").strip().splitlines()
    return json.loads(lines[-1])["hash"] if lines else "genesis"


def record(event: dict) -> str:
    with _lock:
        prev = _last_hash()
        body = {
            "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "prev": prev,
            **event,
        }
        body["hash"] = hashlib.sha256(
            json.dumps(body, sort_keys=True).encode("utf-8")
        ).hexdigest()
        with LOG.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(body, sort_keys=True) + "\n")
            handle.flush()
        return body["hash"]


def verify_chain(path: pathlib.Path = LOG) -> tuple[bool, int]:
    prev = "genesis"
    if not path.exists():
        return True, 0
    for line_number, line in enumerate(
        path.read_text(encoding="utf-8").strip().splitlines(), 1
    ):
        record_data = json.loads(line)
        claimed_hash = record_data.pop("hash")
        if record_data["prev"] != prev:
            return False, line_number
        recomputed = hashlib.sha256(
            json.dumps(record_data, sort_keys=True).encode("utf-8")
        ).hexdigest()
        if recomputed != claimed_hash:
            return False, line_number
        prev = claimed_hash
    return True, 0
