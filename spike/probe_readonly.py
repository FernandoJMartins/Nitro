#!/usr/bin/env python3
"""Probe somente-leitura do sms-receiver — favoritos × preço/taxa/estoque × teto.

NÃO compra nada. Só lê /health, /api/vn/providers, /api/vn/prices e /api/vn/favs.
"""
import sys
import logging

sys.path.insert(0, ".")
logging.basicConfig(level=logging.INFO, format="%(message)s")
from run_spike import SmsClient  # noqa: E402

sms = SmsClient("http://localhost:3100")
print("health:", sms.health())
print("provedores:")
for p in sms.providers():
    print("  -", p)
rows, errors = sms.prices("instagram")
print("erros de preços:", errors or "nenhum")
print("total de ofertas:", len(rows))
favs = sms.favs()
print("favoritos (%d): %s" % (len(favs), favs))
max_custo = 0.1
print("favoritos x teto %.2f:" % max_custo)
for f in favs:
    r = next((x for x in rows if f"{x['provider']}|{x['country']}|{x['operator']}" == f), None)
    if r is None:
        print("  %s -> sem oferta agora" % f)
        continue
    ok = (r["cost"] or 0) <= max_custo
    taxa = r.get("rate")
    print("  %s -> custo %s, taxa %s, estoque %d %s" % (
        f, r["cost"], taxa if taxa is not None else "n/d", r.get("count"),
        "DENTRO" if ok else "ACIMA"))
