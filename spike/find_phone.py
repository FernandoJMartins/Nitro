#!/usr/bin/env python3
"""Procura campos de telefone (chip) nas credenciais do KeyVault — lista só nomes/máscaras."""
import json
import re

import requests

ENV = open("/opt/apps/keyvault/.env").read()

def env_val(k):
    m = re.search(rf"^{k}=(.*)$", ENV, re.M)
    return m.group(1).strip().strip('"') if m else None

s = requests.Session()
s.post("http://localhost:4000/api/auth/login",
       json={"email": env_val("ADMIN_EMAIL"), "password": env_val("ADMIN_PASSWORD")}, timeout=10)
creds = s.get("http://localhost:4000/api/credentials", timeout=10).json()

PHONE = re.compile(r"(\+?\d[\d\s-]{8,}\d)")
for c in creds:
    f = c.get("fields") or {}
    for k, v in f.items():
        if not isinstance(v, str):
            continue
        if k.lower() in ("phone", "telefone", "numero", "sms"):
            print(f"id={c['id']} nome={c['name']} campo={k} -> máscara: {v[:4]}...{v[-4:]}")
        else:
            m = PHONE.search(v)
            if m and len(re.sub(r"\D", "", m.group(1))) >= 10:
                num = m.group(1)
                print(f"id={c['id']} nome={c['name']} campo={k} -> número: {num[:4]}...{num[-4:]} ({len(re.sub(chr(92)+'D','',num))} dígitos)")
