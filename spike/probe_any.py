#!/usr/bin/env python3
"""Lista ofertas com operadora 'any' (SIM real) até o teto, ordenadas por taxa."""
import sys
import logging

sys.path.insert(0, ".")
logging.basicConfig(level=logging.ERROR)
from run_spike import SmsClient  # noqa: E402

sms = SmsClient("http://localhost:3100")
rows, _ = sms.prices("instagram")

teto = 0.1
cands = [r for r in rows if r["operator"] == "any" and (r["cost"] or 0) <= teto and r.get("count", 0) > 0]
cands.sort(key=lambda r: -(r.get("rate") or 0))
print("operadora 'any' (SIM real) <= %.2f — melhores por taxa:" % teto)
for r in cands[:15]:
    print("  %s|%s|any → custo %s, taxa %s, estoque %d" % (r["provider"], r["country"], r["cost"], r.get("rate"), r.get("count")))
print("total de ofertas 'any' <= teto:", len(cands))
# brazil especificamente
br = [r for r in rows if r["operator"] == "any" and r["country"] == "brazil"]
print("brazil|any:", br)
