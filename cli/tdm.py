#!/usr/bin/env python3
"""tdm - command line client for the Test Data Manager API.

Zero dependencies (Python 3.9+ stdlib only), so it can be copied onto any build agent or laptop.

  export TDM_URL=https://tdm.example.azurecontainerapps.io
  export TDM_API_KEY=...            # if the server has TDM_API_KEYS set

  tdm templates                                   # list templates
  tdm template-create -f customer.json            # create / new version
  tdm generate customer -n 100 --release R5 --app-version 5.0.0 --feature payments --env sit
  tdm generate customer -n 1 --set tier=GOLD --preview
  tdm import -f data.json --template product --release R5
  tdm list --release R5 --status available
  tdm checkout customer -n 2 --by "$(Build.BuildId)" --release R5 --where tier=GOLD > data.json
  tdm release 12 13 --consumed
  tdm taint --release R4 --reason "schema changed in R5"
  tdm promote --release R4 --to-release R5 --to-app-version 5.0.0
  tdm cleanup --apply
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

URL = os.getenv("TDM_URL", "http://localhost:8000").rstrip("/")
KEY = os.getenv("TDM_API_KEY")


def call(method, path, body=None):
    req = urllib.request.Request(URL + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None)
    req.add_header("Content-Type", "application/json")
    req.add_header("X-User", os.getenv("TDM_USER") or os.getenv("BUILD_REQUESTEDFOR") or os.getenv("USER", "cli"))
    if KEY:
        req.add_header("X-API-Key", KEY)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            raw = r.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode()}")


def parse_kv(pairs):
    """--set a=1 --set b.c=x  ->  {"a": 1, "b": {"c": "x"}} (values parsed as JSON when possible)."""
    out = {}
    for p in pairs or []:
        k, _, v = p.partition("=")
        try:
            v = json.loads(v)
        except ValueError:
            pass
        node = out
        *parents, leaf = k.split(".")
        for part in parents:
            node = node.setdefault(part, {})
        node[leaf] = v
    return out


def labels(a, prefix=""):
    g = lambda n: getattr(a, prefix + n, None)  # noqa: E731
    return {"environment": g("env"), "release": g("release"), "app_version": g("app_version"),
            "feature": g("feature"), "tags": g("tag") or []}


def flt(a):
    f = {k: v for k, v in {"template_name": getattr(a, "template", None), "environment": a.env,
                           "release": a.release, "app_version": a.app_version, "feature": a.feature,
                           "status": getattr(a, "status", None), "batch_id": getattr(a, "batch", None),
                           "created_before": getattr(a, "before", None)}.items() if v}
    if getattr(a, "tag", None):
        f["tag"] = a.tag[0]
    if getattr(a, "where", None):
        f["data_contains"] = parse_kv(a.where)
    if getattr(a, "ids", None):
        f["ids"] = a.ids
    return f


def add_labels(p, many_tags=True):
    p.add_argument("--env")
    p.add_argument("--release")
    p.add_argument("--app-version")
    p.add_argument("--feature")
    p.add_argument("--tag", action="append", help="repeatable")


def main():
    ap = argparse.ArgumentParser(prog="tdm", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("templates")
    p = sub.add_parser("template-create"); p.add_argument("-f", "--file", required=True)

    p = sub.add_parser("generate"); p.add_argument("template"); p.add_argument("-n", "--count", type=int, default=1)
    p.add_argument("--set", action="append", help="override field, e.g. tier=GOLD or address.city=Leeds")
    p.add_argument("--seed", type=int); p.add_argument("--ttl-days", type=int)
    p.add_argument("--preview", action="store_true", help="do not store, just print"); add_labels(p)

    p = sub.add_parser("import"); p.add_argument("-f", "--file", required=True); p.add_argument("--template")
    p.add_argument("--ttl-days", type=int); add_labels(p)

    for name in ("list", "taint", "untaint", "promote"):
        p = sub.add_parser(name); p.add_argument("--template"); p.add_argument("--batch"); p.add_argument("--before")
        p.add_argument("--where", action="append"); p.add_argument("--ids", type=int, nargs="*"); add_labels(p)
        if name == "list":
            p.add_argument("--status"); p.add_argument("--limit", type=int, default=50)
        if name == "taint":
            p.add_argument("--status"); p.add_argument("--reason", required=True)
        if name == "promote":
            p.add_argument("--status")
            for t in ("env", "release", "app-version", "feature"):
                p.add_argument(f"--to-{t}")

    p = sub.add_parser("checkout"); p.add_argument("template"); p.add_argument("-n", "--count", type=int, default=1)
    p.add_argument("--by", required=True, help="lease owner, e.g. pipeline run id")
    p.add_argument("--minutes", type=int, default=60); p.add_argument("--where", action="append")
    p.add_argument("--no-generate", action="store_true"); add_labels(p)

    p = sub.add_parser("release"); p.add_argument("ids", type=int, nargs="+"); p.add_argument("--consumed", action="store_true")

    p = sub.add_parser("cleanup"); p.add_argument("--status", action="append")
    p.add_argument("--older-than-days", type=int, default=0); p.add_argument("--apply", action="store_true")

    sub.add_parser("stats")
    a = ap.parse_args()

    if a.cmd == "templates":
        out = call("GET", "/api/templates")
    elif a.cmd == "template-create":
        out = call("POST", "/api/templates", json.load(open(a.file)))
    elif a.cmd == "generate":
        out = call("POST", "/api/generate", {"template_name": a.template, "count": a.count, "overrides": parse_kv(a.set),
                                            "labels": labels(a), "seed": a.seed, "ttl_days": a.ttl_days,
                                            "persist": not a.preview})
    elif a.cmd == "import":
        data = json.load(open(a.file))
        out = call("POST", "/api/records/import", {"records": data if isinstance(data, list) else [data],
                                                   "template_name": a.template, "labels": labels(a),
                                                   "ttl_days": a.ttl_days})
    elif a.cmd == "list":
        out = call("POST", f"/api/records/search?limit={a.limit}", flt(a))
    elif a.cmd == "checkout":
        out = call("POST", "/api/records/checkout", {"filter": flt(a), "count": a.count, "leased_by": a.by,
                                                     "lease_minutes": a.minutes,
                                                     "generate_if_missing": not a.no_generate})
    elif a.cmd == "release":
        out = call("POST", f"/api/records/release?consumed={str(a.consumed).lower()}", a.ids)
    elif a.cmd == "taint":
        out = call("POST", "/api/taint", {"filter": flt(a), "reason": a.reason})
    elif a.cmd == "untaint":
        out = call("POST", "/api/untaint", flt(a))
    elif a.cmd == "promote":
        target = {"environment": a.to_env, "release": a.to_release, "app_version": a.to_app_version,
                  "feature": a.to_feature}
        out = call("POST", "/api/promote", {"filter": flt(a), "target": target})
    elif a.cmd == "cleanup":
        body = {"older_than_days": a.older_than_days, "dry_run": not a.apply}
        if a.status:
            body["statuses"] = a.status
        out = call("POST", "/api/cleanup", body)
    else:
        out = call("GET", "/api/stats")
    json.dump(out, sys.stdout, indent=2, default=str)
    print()


if __name__ == "__main__":
    main()
