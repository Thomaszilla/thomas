"""每日抓價：Google Flights（主）→ Travelpayouts（備援，需設定 TRAVELPAYOUTS_TOKEN）。"""
from __future__ import annotations

import json
import os
import random
import sys
import time
import traceback
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

from . import config as C

ROOT = Path(__file__).resolve().parent.parent
HIST = ROOT / "data" / "history"
TZ = timezone(timedelta(hours=8))
KEEP_SAMPLE_RUNS = 14


def today_tw() -> date:
    return datetime.now(TZ).date()


def departure_dates(run_day: date) -> list[date]:
    """每週一個出發日，星期幾每天輪替。"""
    start = run_day + timedelta(days=C.START_OFFSET_DAYS + run_day.toordinal() % 7)
    return [start + timedelta(weeks=w) for w in range(C.WEEKS_AHEAD)]


# ---------- Google Flights ----------
def google_round_trip(dest: str, dep: date, ret: date) -> list[dict]:
    """先用 RPC 模式（在 GitHub Actions 上較不會被擋），空結果就重試，最後退回 HTML 模式。"""
    last_exc = None
    for attempt, mode in enumerate(["rpc", "rpc"]):
        try:
            res = _google_once(dest, dep, ret, mode)
            if res:
                return res
        except Exception as e:  # noqa: BLE001
            last_exc = e
        if attempt == 0:
            time.sleep(3 + random.random() * 3)
    if last_exc and not isinstance(last_exc, ValueError | json.JSONDecodeError):
        raise last_exc
    return []


def _google_once(dest: str, dep: date, ret: date, mode: str) -> list[dict]:
    from fast_flights import FlightQuery, ShoppingOptions, create_query, get_flights

    q = create_query(
        flights=[
            FlightQuery(date=dep.isoformat(), from_airport=C.ORIGIN, to_airport=dest),
            FlightQuery(date=ret.isoformat(), from_airport=dest, to_airport=C.ORIGIN),
        ],
        trip="round-trip",
        currency=C.CURRENCY,
        language="zh-TW",
        max_stops=0,
    )
    out = []
    shopping = ShoppingOptions(result_sort="price") if mode == "rpc" else None
    for f in get_flights(q, shopping=shopping):
        # 只留真正直飛（單一航段）
        if len(f.flights) != 1 or not f.price:
            continue
        seg = f.flights[0]
        out.append({
            "depart": dep.isoformat(),
            "return": ret.isoformat(),
            "price": int(f.price),
            "airport": dest,
            "code": seg.airline_code,
            "airlines": ", ".join(f.airlines),
            "flight": f"{seg.airline_code}{seg.flight_number}".strip(),
            "source": "google",
        })
    return out


# ---------- Travelpayouts (備援) ----------
def travelpayouts(dest: str, months: list[str]) -> list[dict]:
    token = os.environ.get("TRAVELPAYOUTS_TOKEN")
    if not token:
        return []
    out = []
    for m in months:
        r = requests.get(
            "https://api.travelpayouts.com/aviasales/v3/prices_for_dates",
            params={"origin": C.ORIGIN, "destination": dest, "departure_at": m,
                    "one_way": "false", "direct": "true", "currency": C.CURRENCY.lower(),
                    "sorting": "price", "limit": 30, "token": token},
            timeout=30,
        )
        r.raise_for_status()
        for t in r.json().get("data", []):
            if t.get("transfers", 0) or t.get("return_transfers", 0):
                continue
            out.append({
                "depart": t["departure_at"][:10],
                "return": (t.get("return_at") or "")[:10],
                "price": int(t["price"]),
                "airport": t.get("destination_airport", dest),
                "airlines": t.get("airline", ""),
                "flight": f"{t.get('airline', '')}{t.get('flight_number', '')}",
                "source": "travelpayouts",
            })
    return out


def load_hist(dest_id: str) -> dict:
    p = HIST / f"{dest_id}.json"
    return json.loads(p.read_text()) if p.exists() else {"runs": {}}


OUT = ROOT / "data" / "out"  # 這次有跑到的目的地另存一份，給 GitHub Actions 合併用


def save_hist(dest_id: str, h: dict) -> None:
    keys = sorted(h["runs"])
    for k in keys[:-KEEP_SAMPLE_RUNS]:
        h["runs"][k].pop("samples", None)
        h["runs"][k].pop("samples_fsc", None)
    text = json.dumps(h, ensure_ascii=False, indent=1)
    (HIST / f"{dest_id}.json").write_text(text)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{dest_id}.json").write_text(text)


def cheapest_per_day(items: list[dict]) -> list[dict]:
    """同一出發日（多機場）只留最便宜。"""
    by_day: dict[str, dict] = {}
    for s in items:
        if s["depart"] not in by_day or s["price"] < by_day[s["depart"]]["price"]:
            by_day[s["depart"]] = s
    return sorted(by_day.values(), key=lambda x: x["depart"])


def had_direct_recently(h: dict, run_day: date) -> bool:
    since = (run_day - timedelta(days=30)).isoformat()
    return any(r.get("min") for d, r in h["runs"].items() if since <= d < run_day.isoformat())


def scrape_destination(dest_id, name, region, airports, run_day, expect_direct=False) -> dict:
    stay = C.STAY_DAYS[region]
    samples, fsc, ok, err, empty = [], [], 0, 0, 0
    for i, dep in enumerate(departure_dates(run_day)):
        # 之前有直飛、這次前 6 個出發日卻全空 → 多半是被 Google 暫時限制，先停，稍後重試
        if expect_direct and i == 6 and not samples:
            return {"status": "throttled", "min": None, "best": None, "samples": [],
                    "queries_ok": ok, "queries_err": err, "queries_empty": empty}
        ret = dep + timedelta(days=stay)
        for ap in airports:
            try:
                res = google_round_trip(ap, dep, ret)
                ok += 1
                if res:
                    samples.append(min(res, key=lambda x: x["price"]))
                    full = [x for x in res if x.get("code") in C.FULL_SERVICE]
                    if full:
                        fsc.append(min(full, key=lambda x: x["price"]))
                else:
                    empty += 1
            except Exception as e:  # noqa: BLE001
                err += 1
                print(f"  ! {ap} {dep}: {type(e).__name__}: {e}"[:300], file=sys.stderr)
            time.sleep(random.uniform(*C.REQUEST_DELAY))
    source = "google"
    if not samples and os.environ.get("TRAVELPAYOUTS_TOKEN"):
        months = sorted({d.strftime("%Y-%m") for d in departure_dates(run_day)})
        for ap in airports:
            try:
                samples += travelpayouts(ap, months)
                ok += 1
            except Exception as e:  # noqa: BLE001
                err += 1
                print(f"  ! travelpayouts {ap}: {e}"[:300], file=sys.stderr)
        source = "travelpayouts"

    samples, fsc = cheapest_per_day(samples), cheapest_per_day(fsc)
    best_fsc = min(fsc, key=lambda x: x["price"]) if fsc else None
    fsc_fields = {"min_fsc": best_fsc and best_fsc["price"], "best_fsc": best_fsc, "samples_fsc": fsc}

    if samples:
        best = min(samples, key=lambda x: x["price"])
        return {"status": "ok", "source": source, "min": best["price"], "best": best,
                "samples": samples, **fsc_fields,
                "queries_ok": ok, "queries_err": err, "queries_empty": empty}
    # 大部分查詢都成功、只是都沒有直飛 → 視為無直飛；失敗太多才算抓取失敗
    status = "no_direct" if ok and ok >= 0.8 * (ok + err) else ("error" if not ok else "partial_error")
    return {"status": status, "source": source, "min": None, "best": None,
            "samples": [], **fsc_fields, "queries_ok": ok, "queries_err": err, "queries_empty": empty}


def main(args: list[str]) -> None:
    """用法：python -m tracker.scrape [--region JP] [tokyo osaka ...]"""
    HIST.mkdir(parents=True, exist_ok=True)
    run_day = today_tw()
    region_filter = None
    if "--region" in args:
        i = args.index("--region")
        region_filter = args[i + 1]
        args = args[:i] + args[i + 2:]
    retry_mode = "--retry-throttled" in args
    args = [a for a in args if a != "--retry-throttled"]
    only = set(args)
    todo = [d for d in C.DESTINATIONS
            if not ((region_filter and d[2] != region_filter) or (only and d[0] not in only))]
    if retry_mode:
        # 補抓模式：只跑今天被限制／失敗的目的地（換一台新機器、新 IP）
        bad = ("throttled", "error", "partial_error")
        todo = [d for d in todo if load_hist(d[0])["runs"].get(run_day.isoformat(), {}).get("status") in bad]
        print("補抓：", [d[1] for d in todo] or "沒有需要補抓的", flush=True)
    retry = []
    for attempt in (1,):  # 同一台機器重試沒用（同一個 IP），改由稍後的「補抓」排程換機器重跑
        for dest_id, name, region, airports in todo:
            t0 = time.time()
            print(f"[{datetime.now(TZ):%H:%M:%S}] {name} {airports}" + (" (重試)" if attempt == 2 else ""), flush=True)
            h = load_hist(dest_id)
            expect = had_direct_recently(h, run_day)
            try:
                run = scrape_destination(dest_id, name, region, airports, run_day, expect)
            except Exception:  # noqa: BLE001
                traceback.print_exc()
                run = {"status": "error", "min": None, "best": None, "samples": []}
            if expect and run["status"] == "no_direct":
                run["status"] = "throttled"
            print(f"   -> {run['status']} min={run['min']} fsc={run.get('min_fsc')} ok={run.get('queries_ok')} "
                  f"empty={run.get('queries_empty')} err={run.get('queries_err')} {time.time() - t0:.0f}s", flush=True)
            h.update({"id": dest_id, "name": name, "region": region, "airports": airports})
            h["runs"][run_day.isoformat()] = run
            save_hist(dest_id, h)
            if run["status"] in ("throttled", "error", "partial_error"):
                retry.append((dest_id, name, region, airports))
    if retry:
        print(f"今天被限制／失敗：{[r[1] for r in retry]}（稍後補抓排程會再試）", flush=True)

if __name__ == "__main__":
    main(sys.argv[1:])
