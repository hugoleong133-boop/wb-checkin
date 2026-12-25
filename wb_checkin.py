#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WorkBuddy 每日签到 —— 独立运行版（不依赖 magpie / 电脑常开）
纯标准库，Python 3.8+ 即可；Linux / Windows / 容器 / GitHub Actions 通吃。

用法:
  # 1) 本机直接从 magpie 的凭据库读（Windows: %USERPROFILE%\\.config\\magpie\\plugin-auth.json）
  python wb_checkin.py --from-magpie

  # 2) 导出成可搬运的账号文件（含活 token，注意保管）
  python wb_checkin.py --from-magpie --export wb-accounts.json

  # 3) 在服务器 / CI 上跑导出的账号文件
  python wb_checkin.py --accounts wb-accounts.json

  # 4) 允许用 refresh token 续期，并把新 token 写回账号文件
  python wb_checkin.py --accounts wb-accounts.json --refresh --save

选项:
  --json        机器可读输出
  --include-ai  连 workbuddy-ai 站点一起（默认只处理国内站 workbuddy）
  --timeout N   单请求超时秒数（默认 25）

退出码: 0 全部成功/已签/无机活动；1 有失败；3 有账号 token 失效需重新导出
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

ENDPOINT = os.environ.get("WB_ENDPOINT", "https://copilot.tencent.com")
UA = "WorkBuddy/5.9.3"
STATUS_PATH = "/v2/billing/meter/checkin-activity-status"
CHECKIN_PATH = "/v2/billing/meter/daily-checkin"
REFRESH_PATH = "/v2/plugin/auth/token/refresh"
EARLY_MS = 3 * 24 * 3600 * 1000  # 距到期 3 天内就提醒/续期


def magpie_auth_path():
    if os.name == "nt":
        base = os.path.join(os.environ.get("USERPROFILE", ""), ".config", "magpie")
    else:
        base = os.path.join(os.path.expanduser("~"), ".config", "magpie")
    return os.path.join(base, "plugin-auth.json")


def load_from_magpie(include_ai=False):
    path = magpie_auth_path()
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    out = {}
    for k, v in raw.items():
        if not isinstance(v, dict) or "access" not in v:
            continue
        if k == "workbuddy" or k.startswith("workbuddy#"):
            pass
        elif include_ai and (k == "workbuddy-ai" or k.startswith("workbuddy-ai#")):
            pass
        else:
            continue
        label = v.get("accountId") or k
        out[k] = {
            "access": v.get("access"),
            "refresh": v.get("refresh"),
            "uid": v.get("uid", ""),
            "domain": v.get("domain", ""),
            "expires": v.get("expires"),
            "account": label,
        }
    return out


def endpoint_for(acc):
    dom = (acc.get("domain") or "").lower()
    if "workbuddy.ai" in dom:
        return "https://www.workbuddy.ai"
    return ENDPOINT


def http_post(path, headers, body=None, timeout=25, base=None):
    url = (base or ENDPOINT) + path
    data = json.dumps(body if body is not None else {}).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    for k, v in headers.items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:  # 网络层异常，没有 HTTP 状态
        return None, "NETWORK: %s" % e


def meter(acc, path, body=None, timeout=25):
    """返回 (data, err)；err 是 dict(code/status/msg) 或 None"""
    headers = {
        "User-Agent": UA,
        "Authorization": "Bearer " + (acc.get("access") or ""),
        "X-User-Id": acc.get("uid") or "",
        "X-Domain": acc.get("domain") or "copilot.tencent.com",
        "X-Product": "SaaS",
        "X-IDE-Type": "WorkBuddy",
    }
    status, text = http_post(path, headers, body, timeout, endpoint_for(acc))
    if status is None:
        return None, {"status": None, "code": None, "msg": text}
    try:
        env = json.loads(text) if text.strip() else {}
    except Exception:
        env = {}
    code = 0
    try:
        code = int(env.get("code") or 0)
    except Exception:
        code = 0
    if status >= 400 or code:
        msg = env.get("msg") or env.get("message") or text[:200] or ("HTTP %s" % status)
        return None, {"status": status, "code": code, "msg": msg}
    return env.get("data"), None


def do_refresh(acc, timeout=25):
    headers = {
        "User-Agent": UA,
        "X-Refresh-Token": acc.get("refresh") or "",
        "X-Auth-Refresh-Source": "plugin",
        "X-Domain": acc.get("domain") or "copilot.tencent.com",
    }
    status, text = http_post(REFRESH_PATH, headers, {}, timeout, endpoint_for(acc))
    if status is None:
        return None, {"msg": text}
    try:
        env = json.loads(text) if text.strip() else {}
    except Exception:
        env = {}
    if status >= 400 or int(env.get("code") or 0):
        return None, {"status": status, "msg": env.get("msg") or text[:200]}
    got = env.get("data") or {}
    if not got.get("accessToken"):
        return None, {"status": status, "msg": "no accessToken in refresh reply"}
    now = int(time.time() * 1000)
    acc["access"] = got["accessToken"]
    if got.get("refreshToken"):
        acc["refresh"] = got["refreshToken"]
    if got.get("expiresAt"):
        acc["expires"] = got["expiresAt"]
    elif got.get("expiresIn"):
        acc["expires"] = now + int(got["expiresIn"]) * 1000
    return got, None


def checkin_one(label, acc, args):
    """返回 (result_dict, need_export_bool, failed_bool)"""
    r = {"label": label, "account": acc.get("account") or label}
    # 临期提醒
    exp = acc.get("expires")
    if isinstance(exp, (int, float)) and exp > 0:
        hours = (exp - time.time() * 1000) / 3600000.0
        r["expires_in_days"] = round(hours / 24.0, 1)
        if exp - time.time() * 1000 < EARLY_MS and args.refresh:
            got, err = do_refresh(acc, args.timeout)
            if err:
                r["refresh_err"] = err.get("msg")

    data, err = meter(acc, STATUS_PATH, {}, args.timeout)
    if err and err.get("status") == 401 and args.refresh:
        got, rerr = do_refresh(acc, args.timeout)
        if rerr is None:
            data, err = meter(acc, STATUS_PATH, {}, args.timeout)
    if err:
        if err.get("status") == 401:
            r["outcome"] = "token_expired"
            r["msg"] = "access token 被拒；请在 magpie 所在机器重新导出账号文件"
            return r, True, False
        r["outcome"] = "failed"
        r["msg"] = err.get("msg")
        return r, False, True

    if not (data or {}).get("active"):
        r["outcome"] = "inactive"
        r["msg"] = "该账号没有每日签到活动"
        return r, False, False
    if (data.get("today_checked_in") if data.get("today_checked_in") is not None else data.get("todayCheckedIn")):
        credit = data.get("today_credit")
        if credit is None:
            credit = data.get("daily_credit")
        r["outcome"] = "already"
        if credit:
            r["credit"] = credit
        return r, False, False

    got, err = meter(acc, CHECKIN_PATH, {}, args.timeout)
    if err:
        code = err.get("code")
        if code == 1001:
            r["outcome"] = "already"
            return r, False, False
        if code == 1002:
            r["outcome"] = "ineligible"
            r["msg"] = err.get("msg") or "需要 WorkBuddy 自家 app 的登录态"
            return r, False, False
        if code == 1003:
            r["outcome"] = "inactive"
            r["msg"] = err.get("msg")
            return r, False, False
        if err.get("status") == 401:
            r["outcome"] = "token_expired"
            r["msg"] = "签到接口 401，token 失效"
            return r, True, False
        r["outcome"] = "failed"
        r["msg"] = err.get("msg")
        return r, False, True

    got = got or {}
    r["outcome"] = "claimed"
    if got.get("credit"):
        r["credit"] = got["credit"]
    if got.get("streak_days"):
        r["streak"] = got["streak_days"]
    if got.get("message"):
        r["msg"] = got.get("message")
    return r, False, False


def main():
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--from-magpie", action="store_true")
    ap.add_argument("--accounts")
    ap.add_argument("--export")
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--include-ai", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--timeout", type=int, default=25)
    args = ap.parse_args()

    if args.from_magpie:
        accounts = load_from_magpie(args.include_ai)
        src = magpie_auth_path()
    elif args.accounts:
        with open(args.accounts, "r", encoding="utf-8") as f:
            accounts = json.load(f)
        src = args.accounts
        # 兼容裸 dict 与 {"accounts": {...}}
        if "accounts" in accounts and isinstance(accounts["accounts"], dict):
            accounts = accounts["accounts"]
    else:
        print("需要 --from-magpie 或 --accounts FILE", file=sys.stderr)
        return 2

    if not accounts:
        print("没有找到 workbuddy 账号", file=sys.stderr)
        return 2

    if args.export:
        with open(args.export, "w", encoding="utf-8") as f:
            json.dump(accounts, f, ensure_ascii=False, indent=1)
        try:
            if os.name != "nt":
                os.chmod(args.export, 0o600)
        except Exception:
            pass
        if not args.quiet:
            print("已导出 %d 个账号 -> %s（内含活 token，请勿外传）" % (len(accounts), args.export), file=sys.stderr)

    results = []
    any_fail = False
    any_expired = False
    for label, acc in accounts.items():
        try:
            r, need_export, failed = checkin_one(label, acc, args)
        except Exception as e:
            r, need_export, failed = {"label": label, "outcome": "failed", "msg": str(e)}, False, True
        results.append(r)
        any_fail = any_fail or failed
        any_expired = any_expired or need_export

    if args.json:
        print(json.dumps({"source": src, "results": results}, ensure_ascii=False, indent=1))
    else:
        now = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")
        print("WorkBuddy 签到 · %s · 源=%s" % (now, src))
        for r in results:
            extra = ""
            if "credit" in r:
                extra += " +%s" % r["credit"]
            if "streak" in r:
                extra += " · %s 天连签" % r["streak"]
            if "expires_in_days" in r:
                extra += " · token剩%s天" % r["expires_in_days"]
            msg = (" · " + r["msg"]) if r.get("msg") else ""
            print("  [%-12s] %-14s%s%s" % (r["outcome"], r["account"], extra, msg))

    if args.refresh and args.save:
        target = args.accounts or None
        if target:
            with open(target, "w", encoding="utf-8") as f:
                json.dump(accounts, f, ensure_ascii=False, indent=1)
            try:
                if os.name != "nt":
                    os.chmod(target, 0o600)
            except Exception:
                pass

    if any_expired:
        return 3
    if any_fail:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
