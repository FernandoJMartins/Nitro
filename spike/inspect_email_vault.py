#!/usr/bin/env python3
"""Mostra só os NOMES dos campos e tamanhos do email_vault.json — nunca o conteúdo."""
import json

d = json.load(open("email_vault.json"))
for k, v in d.items():
    if isinstance(v, str):
        amostra = repr(v[:10] + "...") if len(v) > 12 else repr(v)
        print(f"{k} -> {amostra} ({len(v)} chars)")
    else:
        print(f"{k} -> {type(v).__name__}: {repr(v)[:60]}")
