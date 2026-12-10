"""產生網頁用的 data/latest.json，並在有降價時寄 Email。"""
from __future__ import annotations

import json
import os
import smtplib
import sys
from datetime import date, datetime, timedelta
from email.mime.text import MIMEText
from pathlib import Path
from urllib.parse import quote

from . import config as C
from .scrape import HIST, ROOT, TZ, today_tw


def gf_link(airport: str, dep: str, ret: str) -> str:
    q = f"Flights from {C.ORIGIN} to {airport} on {dep} through {ret} nonstop"
    return f"https://www.google.com/travel/flights?hl=zh-TW&curr={C.CURRENCY}&q={quote(q)}"


def _stats(runs: dict, day: str, lookback: str, sfx: str) -> dict:
    """sfx = "" 整體最低；"_fsc" 傳統航空最低。"""
    series = [(d, r["min" + sfx]) for d, r in sorted(runs.items()) if r.get("min" + sfx)]
    today = runs.get(day) or (runs[max(runs)] if runs else {})
    cur = today.get("min" + sfx)
    before = [m for d, m in series if d < day]
    recent = [m for d, m in series if lookback <= d < day]
    low30 = min(recent, default=None)
    samples = [{**x, "link": gf_link(x["airport"], x["depart"], x["return"])}
               for x in today.get("samples" + sfx, [])]
    # 「比平常便宜多少」：有 2 次以上歷史就跟 30 天平均比，不然跟今天各出發日的中位數比
    if len(recent) >= 2:
        baseline, baseline_kind = round(sum(recent) / len(recent)), "30 天平均"
    elif len(samples) >= 6:  # 出發日太少時中位數不可靠，不算
        ps = sorted(x["price"] for x in samples)
        baseline, baseline_kind = ps[len(ps) // 2], "各出發日中位數"
    else:
        baseline, baseline_kind = None, None
    best = today.get("best" + sfx)
    if best:
        best = {**best, "link": gf_link(best["airport"], best["depart"], best["return"])}
    return {
        "min": cur, "best": best, "prev": before[-1] if before else None, "low30": low30,
        "all_time_low": min((m for _, m in series), default=None),
        "dropped": bool(day == max(runs, default=day) and cur and low30 and cur <= low30 * (1 - C.DROP_PCT)),
        "baseline": baseline, "baseline_kind": baseline_kind,
        "discount": round(1 - cur / baseline, 4) if cur and baseline else None,
        "history": [{"date": d, "min": m} for d, m in series],
        "samples": samples,
    }


def summarize(run_day: date) -> list[dict]:
    rows = []
    day = run_day.isoformat()
    lookback = (run_day - timedelta(days=C.DROP_LOOKBACK_DAYS)).isoformat()
    for dest_id, name, region, airports in C.DESTINATIONS:
        p = HIST / f"{dest_id}.json"
        runs = (json.loads(p.read_text()) if p.exists() else {"runs": {}})["runs"]
        today = runs.get(day) or (runs[max(runs)] if runs else {})
        show_day, stale_from = day, None
        if today.get("status") in ("throttled", "error", "partial_error"):
            # 這次被限制或失敗：顯示最近一次有資料的結果
            good = [d for d, r in sorted(runs.items()) if r.get("min")]
            if good:
                show_day = stale_from = good[-1]
                today = {**runs[good[-1]], "status": today["status"]}
        allf, fsc = _stats(runs, show_day, lookback, ""), _stats(runs, show_day, lookback, "_fsc")
        rows.append({
            "id": dest_id, "name": name, "region": region, "region_name": C.REGION_NAMES[region],
            "airports": airports, "status": today.get("status", "pending"),
            "source": today.get("source"), "ever_direct": bool(allf["history"]), "stale_from": stale_from,
            "fsc_tracked": "samples_fsc" in today,  # 舊資料沒有傳統航空欄位
            **allf, "fsc": fsc,
        })
    return rows


def _drop_lines(r: dict, s: dict, label: str) -> list[str]:
    b = s["best"]
    pct = (1 - s["min"] / s["low30"]) * 100
    return [f"■ {r['name']}{label}：NT${s['min']:,}（30 天低點 NT${s['low30']:,}，降 {pct:.0f}%）",
            f"  {b['depart']} → {b['return']}  {b['airlines']} {b['flight']}",
            f"  {b['link']}", ""]


def send_email(rows: list[dict], run_day: date, test: bool = False) -> None:
    drops = [r for r in rows if r["dropped"]]
    drops_fsc = [r for r in rows if r["fsc"]["dropped"]]
    if test:
        # 測試信：假裝最便宜的幾個目的地降價
        def fake(s):
            return {**s, "low30": s["low30"] or s["min"]}
        drops = [{**r, **fake(r)} for r in sorted((r for r in rows if r["min"]), key=lambda r: r["min"])[:3]]
        drops_fsc = [{**r, "fsc": fake(r["fsc"])} for r in sorted((r for r in rows if r["fsc"]["min"]), key=lambda r: r["fsc"]["min"])[:3]]
    if not drops and not drops_fsc:
        print("沒有降價，不寄信")
        return
    user, pw = os.environ.get("GMAIL_USER"), os.environ.get("GMAIL_APP_PASSWORD")
    to = os.environ.get("ALERT_TO") or user
    if not (user and pw):
        print("未設定 GMAIL_USER / GMAIL_APP_PASSWORD，略過寄信")
        return
    site = os.environ.get("SITE_URL", "")
    lines = [f"{run_day} 直飛來回機票降價（比過去 {C.DROP_LOOKBACK_DAYS} 天最低再低 {int(C.DROP_PCT*100)}% 以上）", ""]
    if test:
        lines.insert(0, "【測試信】這只是確認 Email 設定成功，下面是假裝降價的範例。\n")
    if drops:
        lines += ["【整體最便宜】", ""]
        for r in sorted(drops, key=lambda r: r["min"] / r["low30"]):
            lines += _drop_lines(r, r, "")
    if drops_fsc:
        lines += ["【傳統航空（星宇／長榮／華航／國泰）】", ""]
        for r in sorted(drops_fsc, key=lambda r: r["fsc"]["min"] / r["fsc"]["low30"]):
            lines += _drop_lines(r, r["fsc"], "（" + r["fsc"]["best"]["airlines"] + "）")
    if site:
        lines.append(f"網頁：{site}　總覽：{site}overview.html")
    names = list(dict.fromkeys([r["name"] for r in drops] + [r["name"] for r in drops_fsc]))
    msg = MIMEText("\n".join(lines), "plain", "utf-8")
    msg["Subject"] = ("【測試】" if test else "") + f"✈️ 機票降價 {len(names)} 個目的地：" + "、".join(names[:5])
    msg["From"], msg["To"] = user, to
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
        s.login(user, pw)
        s.sendmail(user, [a.strip() for a in to.split(",")], msg.as_string())
    print(f"已寄出降價通知：整體 {len(drops)}、傳統航空 {len(drops_fsc)}")


def main() -> None:
    run_day = today_tw()
    rows = summarize(run_day)
    out = {"updated_at": datetime.now(TZ).isoformat(timespec="minutes"), "origin": C.ORIGIN,
           "currency": C.CURRENCY, "drop_pct": C.DROP_PCT, "lookback": C.DROP_LOOKBACK_DAYS,
           "stay_days": C.STAY_DAYS, "full_service": C.FULL_SERVICE, "destinations": rows}
    (ROOT / "data" / "latest.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    if "--no-email" not in sys.argv:
        send_email(rows, run_day, test="--test-email" in sys.argv)


if __name__ == "__main__":
    main()
