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


def summarize(run_day: date) -> list[dict]:
    rows = []
    day = run_day.isoformat()
    lookback = (run_day - timedelta(days=C.DROP_LOOKBACK_DAYS)).isoformat()
    for dest_id, name, region, airports in C.DESTINATIONS:
        p = HIST / f"{dest_id}.json"
        h = json.loads(p.read_text()) if p.exists() else {"runs": {}}
        runs = h["runs"]
        series = [(d, r["min"]) for d, r in sorted(runs.items()) if r.get("min")]
        today = runs.get(day) or (runs[max(runs)] if runs else {})
        cur = today.get("min")
        before = [m for d, m in series if d < day]
        prev = before[-1] if before else None
        low30 = min((m for d, m in series if lookback <= d < day), default=None)
        dropped = bool(cur and low30 and cur <= low30 * (1 - C.DROP_PCT))
        best = today.get("best")
        if best:
            best = {**best, "link": gf_link(best["airport"], best["depart"], best["return"])}
        rows.append({
            "id": dest_id, "name": name, "region": region, "region_name": C.REGION_NAMES[region],
            "airports": airports, "status": today.get("status", "pending"),
            "source": today.get("source"), "min": cur, "best": best, "prev": prev, "low30": low30,
            "all_time_low": min((m for _, m in series), default=None),
            "ever_direct": bool(series), "dropped": dropped,
            "history": [{"date": d, "min": m} for d, m in series],
            "samples": [{**s, "link": gf_link(s["airport"], s["depart"], s["return"])}
                        for s in today.get("samples", [])],
        })
    return rows


def send_email(rows: list[dict], run_day: date, test: bool = False) -> None:
    drops = [r for r in rows if r["dropped"]]
    if test:
        # 測試信：假裝最便宜的 5 個目的地降價
        drops = sorted((r for r in rows if r["min"]), key=lambda r: r["min"])[:5]
        drops = [{**r, "low30": r["low30"] or r["min"]} for r in drops]
    if not drops:
        print("沒有降價，不寄信")
        return
    user, pw = os.environ.get("GMAIL_USER"), os.environ.get("GMAIL_APP_PASSWORD")
    to = os.environ.get("ALERT_TO") or user
    if not (user and pw):
        print("未設定 GMAIL_USER / GMAIL_APP_PASSWORD，略過寄信")
        return
    site = os.environ.get("SITE_URL", "")
    lines = [f"{run_day} 直飛來回機票降價（比過去 {C.DROP_LOOKBACK_DAYS} 天最低再低 {int(C.DROP_PCT*100)}% 以上）：", ""]
    for r in sorted(drops, key=lambda r: r["min"] / r["low30"]):
        b = r["best"]
        pct = (1 - r["min"] / r["low30"]) * 100
        lines += [f"■ {r['name']}：NT${r['min']:,}（30 天低點 NT${r['low30']:,}，降 {pct:.0f}%）",
                  f"  {b['depart']} → {b['return']}  {b['airlines']} {b['flight']}",
                  f"  {b['link']}", ""]
    if site:
        lines.append(f"完整走勢：{site}")
    msg = MIMEText("\n".join(lines), "plain", "utf-8")
    if test:
        lines.insert(0, "【測試信】這只是確認 Email 設定成功，下面是今天最便宜的 5 個目的地。\n")
    msg["Subject"] = ("【測試】" if test else "") + f"✈️ 機票降價 {len(drops)} 個目的地：" + "、".join(r["name"] for r in drops[:5])
    msg["From"], msg["To"] = user, to
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as s:
        s.login(user, pw)
        s.sendmail(user, [a.strip() for a in to.split(",")], msg.as_string())
    print(f"已寄出降價通知：{len(drops)} 個目的地")


def main() -> None:
    run_day = today_tw()
    rows = summarize(run_day)
    out = {"updated_at": datetime.now(TZ).isoformat(timespec="minutes"), "origin": C.ORIGIN,
           "currency": C.CURRENCY, "drop_pct": C.DROP_PCT, "lookback": C.DROP_LOOKBACK_DAYS,
           "stay_days": C.STAY_DAYS, "destinations": rows}
    (ROOT / "data" / "latest.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    if "--no-email" not in sys.argv:
        send_email(rows, run_day, test="--test-email" in sys.argv)


if __name__ == "__main__":
    main()
