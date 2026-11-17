#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""查看 WorkBuddy 每个账号的积分包与到期时间（只读，不改任何东西）。

用法:
  python wb_credits.py            # 全部 workbuddy 账号
  python wb_credits.py --json     # 机器可读

输出列: 账号 | 积分包 | 来源 | 到期时间(CycleEnd) | 总量 | 剩余
"""
import json, os, sys, urllib.request
from datetime import datetime

ENDPOINT = "https://copilot.tencent.com"
UA = "WorkBuddy/5.9.3"


def auth_path():
    base = os.path.join(os.environ.get("USERPROFILE", ""), ".config", "magpie") if os.name == "nt" \
        else os.path.join(os.path.expanduser("~"), ".config", "magpie")
    return os.path.join(base, "plugin-auth.json")


def post(acc, path, body):
    req = urllib.request.Request(ENDPOINT + path, data=json.dumps(body).encode(), method="POST")
    for k, v in {"Content-Type": "application/json", "Accept": "application/json",
                 "User-Agent": UA, "Authorization": "Bearer " + acc["access"],
                 "X-User-Id": acc.get("uid", ""), "X-Domain": acc.get("domain", ""),
                 "X-Product": "SaaS", "X-IDE-Type": "WorkBuddy"}.items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def packages(acc):
    summary = post(acc, "/billing/meter/get-user-resource-summary", {}).get("data") or {}
    codes = [p["PackageCode"] for p in summary.get("Packages", [])]
    if not codes:
        return summary, []
    d = post(acc, "/billing/meter/get-user-resource-free-packages",
             {"PackageCodes": codes, "pageNumber": 1, "pageSize": 100}).get("data") or {}
    return summary, d.get("Accounts", [])


def days_left(endstr):
    try:
        end = datetime.strptime(endstr, "%Y-%m-%d %H:%M:%S")
        return (end - datetime.now()).days
    except Exception:
        return None


def main():
    as_json = "--json" in sys.argv
    db = json.load(open(auth_path(), encoding="utf-8"))
    rows = []
    for k, acc in db.items():
        if not (k == "workbuddy" or k.startswith("workbuddy#")):
            continue
        try:
            summary, pkgs = packages(acc)
        except Exception as e:
            rows.append({"account": acc.get("accountId"), "error": str(e)})
            continue
        for p in pkgs:
            attrs = {x["Key"]: x["Value"] for x in p.get("AccountAttributes", [])}
            rows.append({
                "account": acc.get("accountId"),
                "package": p.get("PackageName") or p.get("PackageCode"),
                "grant": attrs.get("grantReason") or "-",
                "expire": p.get("CycleEndTime"),
                "days_left": days_left(p.get("CycleEndTime")),
                "total": p.get("CycleCapacitySize"),
                "remain": p.get("CycleCapacityRemain"),
            })
        rows.append({"account": acc.get("accountId"), "total_credits": summary.get("TotalCredits")})

    if as_json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return 0
    print("%-13s %-22s %-14s %-19s %-6s %8s %8s" % ("账号", "积分包", "来源", "到期时间", "剩余天", "总量", "剩余"))
    print("-" * 100)
    for r in rows:
        if "error" in r:
            print("%-13s ERROR %s" % (r["account"], r["error"])); continue
        if "total_credits" in r:
            print("  %s 合计剩余: %s" % (r["account"], r["total_credits"])); continue
        dl = "" if r["days_left"] is None else str(r["days_left"])
        print("%-13s %-22s %-14s %-19s %-6s %8s %8s" % (
            r["account"], (r["package"] or "")[:22], (r["grant"] or "")[:14],
            r["expire"] or "-", dl, r["total"], r["remain"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
