"""Manage API keys for the CADENA web endpoint.

Only someone logged in to our Modal workspace can run this, which is what
controls access. Keys are stored as SHA-256 hashes on the `cadena-api-keys`
Volume; the plaintext key is printed once at creation and never stored.

    python cadena-cadquery-conversion/keys.py create NAME [--daily-limit 50]
    python cadena-cadquery-conversion/keys.py list
    python cadena-cadquery-conversion/keys.py revoke NAME

Revocations reach the endpoint within 30 seconds. No redeploy is needed.
"""

import argparse
import datetime
import hashlib
import io
import json
import re
import secrets
import sys
import time

import modal

keys_vol = modal.Volume.from_name("cadena-api-keys", create_if_missing=True)
usage = modal.Dict.from_name("cadena-api-usage", create_if_missing=True)


def _all() -> dict[str, dict]:
    out = {}
    for entry in keys_vol.listdir("/"):
        if entry.path.endswith(".json"):
            out[entry.path.removesuffix(".json")] = json.loads(b"".join(keys_vol.read_file(entry.path)))
    return out


def _put(h: str, rec: dict):
    with keys_vol.batch_upload(force=True) as up:
        up.put_file(io.BytesIO(json.dumps(rec, indent=2).encode()), f"/{h}.json")


def create(name: str, daily_limit: int):
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,40}", name):
        sys.exit("name: 1-40 characters, letters, digits, . _ -")
    if any(r["name"] == name and not r.get("revoked") for r in _all().values()):
        sys.exit(f"an active key named {name!r} exists; revoke it first")
    key = "cdn_" + secrets.token_urlsafe(32)
    h = hashlib.sha256(key.encode()).hexdigest()
    _put(h, {"name": name, "prefix": key[:10], "created": time.time(), "revoked": False, "daily_limit": daily_limit})
    print(f"Created key {name!r} (daily limit {daily_limit}). Shown once; send it privately:\n\n{key}\n")


def list_keys():
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()  # same day boundary as the endpoint
    rows = sorted(_all().items(), key=lambda kv: kv[1]["created"])
    if not rows:
        print("no keys")
    for h, r in rows:
        created = datetime.datetime.fromtimestamp(r["created"]).strftime("%Y-%m-%d %H:%M")
        state = "revoked" if r.get("revoked") else "active"
        used = usage.get(f"{h}:{today}", 0)
        print(f"{r['name']:<20} {r['prefix']}…  {state:<8} created {created}  today {used}/{r.get('daily_limit')}")


def revoke(name: str):
    hits = [(h, r) for h, r in _all().items() if r["name"] == name and not r.get("revoked")]
    if not hits:
        sys.exit(f"no active key named {name!r}")
    for h, r in hits:
        r.update(revoked=True, revoked_at=time.time())
        _put(h, r)
    print(f"revoked {name!r}; takes effect within 30 s")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create")
    c.add_argument("name")
    c.add_argument("--daily-limit", type=int, default=50)
    sub.add_parser("list")
    r = sub.add_parser("revoke")
    r.add_argument("name")
    a = p.parse_args()
    {"create": lambda: create(a.name, a.daily_limit), "list": list_keys, "revoke": lambda: revoke(a.name)}[a.cmd]()
