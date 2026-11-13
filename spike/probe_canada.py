#!/usr/bin/env python3
"""Ofertas do HeroSMS para canada (instagram)."""
import sys
import logging

sys.path.insert(0, ".")
logging.basicConfig(level=logging.ERROR)
from run_spike import SmsClient  # noqa: E402

sms = SmsClient("http://localhost:3100")
rows, errors = sms.prices("instagram")
print("erros:", errors or "nenhum")
cands = [r for r in rows if r["provider"] == "HeroSMS" and r["countryName"] == "canada"]
cands.sort(key=lambda r: r["cost"])
print("HeroSMS canada (%d ofertas):" % len(cands))
for r in cands[:10]:
    print("  HeroSMS|%s|%s → custo %s, estoque %d" % (r["country"], r["operator"], r["cost"], r.get("count")))
