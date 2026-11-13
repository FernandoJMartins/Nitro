#!/usr/bin/env python3
"""Lista TODAS as credenciais do KeyVault (nome, tipo, status, e-mail) — sem senhas."""
import json
import re

import requests

ENV = open("/opt/apps/keyvault/.env").read()

def env_val(k):
    m = re.search(rf"^{k}=(.*)$", ENV, re.M)
    return m.group(1).strip().strip('"') if m else None

base = "http://localhost:4000"
s = requests.Session()
r = s.post(base + "/api/auth/login",
           json={"email": env_val("ADMIN_EMAIL"), "password": env_val("ADMIN_PASSWORD")},
           timeout=10)
r.raise_for_status()

creds = s.get(base + "/api/credentials", timeout=10).json()
print("total:", len(creds))
for c in creds:
    f = c.get("fields") or {}
    print(f"  id={c['id']} tipo={c['type']} status={c.get('status')} nome={c['name']} email={f.get('email')}")
