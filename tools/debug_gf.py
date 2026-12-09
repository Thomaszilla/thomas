"""除錯用：比較不同抓法在 GitHub Actions 上的成功率。"""
import time, traceback
from fast_flights import FlightQuery, create_query, get_flights, ShoppingOptions

def q(dest, dep, ret, lang, cur, stops=0):
    return create_query(flights=[FlightQuery(date=dep, from_airport="TPE", to_airport=dest),
                                 FlightQuery(date=ret, from_airport=dest, to_airport="TPE")],
                        trip="round-trip", currency=cur, language=lang, max_stops=stops)

cases = [("NRT","2027-01-16","2027-01-21"),("KIX","2027-02-06","2027-02-11"),("LAX","2027-03-06","2027-03-16")]
for label, kw in [("html zh-TW TWD", dict(lang="zh-TW", cur="TWD")),
                  ("html en-US USD", dict(lang="en-US", cur="USD")),
                  ("rpc zh-TW TWD", dict(lang="zh-TW", cur="TWD", rpc=True)),
                  ("rpc en-US TWD", dict(lang="en-US", cur="TWD", rpc=True))]:
    for dest, dep, ret in cases:
        rpc = kw.pop("rpc", False) if "rpc" in kw else False
        try:
            r = get_flights(q(dest, dep, ret, kw["lang"], kw["cur"]),
                            shopping=ShoppingOptions(result_sort="cheapest") if rpc else None)
            direct = [f for f in r if len(f.flights) == 1]
            print(f"OK   {label:16} {dest} n={len(r)} direct={len(direct)} min={min((f.price for f in direct), default=None)}", flush=True)
        except Exception as e:
            print(f"FAIL {label:16} {dest} {type(e).__name__}: {str(e)[:120]}", flush=True)
        if rpc: kw["rpc"] = True
        time.sleep(3)
