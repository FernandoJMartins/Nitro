#!/usr/bin/env python3
"""Ofertas 'any' do 5sim para instagram (SIM real) — com preço, taxa e estoque."""
import sys
import logging

sys.path.insert(0, ".")
logging.basicConfig(level=logging.ERROR)
from run_spike import SmsClient  # noqa: E402

sms = SmsClient("http://localhost:3100")
rows, _ = sms.prices("instagram")
cands = [r for r in rows if r["provider"] == "5sim" and r["operator"] == "any"]
cands.sort(key=lambda r: r["cost"])
print("5sim|any para instagram (%d ofertas):" % len(cands))
for r in cands[:25]:
    print("  5sim|%s|any → custo %s, taxa %s, estoque %d" % (r["country"], r["cost"], r.get("rate"), r.get("count")))
print("...")
print("abaixo de 0.1:", sum(1 for r in cands if (r["cost"] or 0) <= 0.1))
