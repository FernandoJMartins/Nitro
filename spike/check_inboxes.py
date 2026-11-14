#!/usr/bin/env python3
"""Checa se as caixas fviainboxes têm mensagens (a entrega do serviço funciona?)."""
import json
import re
import sys

import requests

sys.path.insert(0, ".")
ENV = open("/opt/apps/keyvault/.env").read()

def env_val(k):
    m = re.search(rf"^{k}=(.*)$", ENV, re.M)
    return m.group(1).strip().strip('"') if m else None

s = requests.Session()
s.post("http://localhost:4000/api/auth/login",
       json={"email": env_val("ADMIN_EMAIL"), "password": env_val("ADMIN_PASSWORD")}, timeout=10)
creds = s.get("http://localhost:4000/api/credentials", timeout=10).json()

inboxes = set()
for c in creds:
    notas = str((c.get("fields") or {}).get("notes") or "")
    for m in re.findall(r"[a-zA-Z0-9._-]+@[a-zA-Z0-9.-]+", notas):
        if "fviainboxes.com" in m or "fviadropinbox.com" in m:
            inboxes.add(m)

print("caixas encontradas nas notas:", len(inboxes))
for email in sorted(inboxes):
    user, _, domain = email.partition("@")
    try:
        r = requests.get(f"https://fviainboxes.com/messages?username={user}&domain={domain}", timeout=15)
        msgs = (r.json().get("result")) or []
        print(f"  {email} -> {len(msgs)} mensagens")
        for m in msgs[-3:]:
            print("     -", str(m.get("subject"))[:60])
    except Exception as exc:  # noqa: BLE001
        print(f"  {email} -> erro {exc!r}")
