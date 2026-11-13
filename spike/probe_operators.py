#!/usr/bin/env python3
"""Agrupa as ofertas de instagram por operadora (virtual vs real) e país."""
import sys
import logging
from collections import defaultdict

sys.path.insert(0, ".")
logging.basicConfig(level=logging.ERROR)
from run_spike import SmsClient  # noqa: E402

sms = SmsClient("http://localhost:3100")
rows, errors = sms.prices("instagram")

por_operadora = defaultdict(lambda: {"count": 0, "paises": set(), "min": 99, "max": 0})
for r in rows:
    op = r["operator"]
    por_operadora[op]["count"] += 1
    por_operadora[op]["paises"].add(r["country"])
    por_operadora[op]["min"] = min(por_operadora[op]["min"], r["cost"])
    por_operadora[op]["max"] = max(por_operadora[op]["max"], r["cost"])

print("operadoras por tipo (virtual = VoIP, o IG bloqueia para criação):")
for op, d in sorted(por_operadora.items(), key=lambda x: x[1]["count"], reverse=True):
    tipo = "VIRTUAL" if op.startswith("virtual") else "REAL/OUTRA"
    print("  %-14s %-10s %3d ofertas  min %-7s max %-7s  países: %s" % (
        op, tipo, d["count"], d["min"], d["max"], ", ".join(sorted(d["paises"]))[:80]))
