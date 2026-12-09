"""除錯用：印出 Google Flights 回傳的原始資料片段。"""
import sys, time
from fast_flights import FlightQuery, create_query
from fast_flights.fetcher import fetch_flights_html
from selectolax.lexbor import LexborHTMLParser

for dest, dep, ret in [("NRT", "2027-01-16", "2027-01-21"), ("HND", "2027-01-16", "2027-01-21"), ("BOS", "2027-01-16", "2027-01-26"), ("NRT", "2027-01-16", "2027-01-21")]:
    for stops in (0, None):
        q = create_query(flights=[FlightQuery(date=dep, from_airport="TPE", to_airport=dest),
                                  FlightQuery(date=ret, from_airport=dest, to_airport="TPE")],
                         trip="round-trip", currency="TWD", language="zh-TW", max_stops=stops)
        html = fetch_flights_html(q)
        s = LexborHTMLParser(html).css_first(r"script.ds\:1")
        t = s.text() if s else None
        print("=====", dest, "stops", stops, "len html", len(html), "script", None if t is None else len(t))
        if t:
            print(t[:600]); print("...TAIL:", t[-300:])
        time.sleep(3)
