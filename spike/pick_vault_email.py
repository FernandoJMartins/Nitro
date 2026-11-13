#!/usr/bin/env python3
"""Escolhe qual conta do cofre usar: lista as ativas e troca o config para a indicada.

Uso: python pick_vault_email.py [indice]  (padrão: lista e usa a 2ª da lista)
"""
import json
import re
import sys

import requests

ENV = open("/opt/apps/keyvault/.env").read()

def env_val(k):
    m = re.search(rf"^{k}=(.*)$", ENV, re.M)
    return m.group(1).strip().strip('"') if m else None

s = requests.Session()
s.post("http://localhost:4000/api/auth/login",
       json={"email": env_val("ADMIN_EMAIL"), "password": env_val("ADMIN_PASSWORD")}, timeout=10)

creds = s.get("http://localhost:4000/api/credentials", timeout=10).json()
cands = [c for c in creds
         if c.get("status") == "ativo" and c.get("type") == "meta_ads"
         and any(d in str(c["fields"].get("email", "")).lower() for d in ("@hotmail", "@outlook"))]

print("ativas:")
for i, c in enumerate(cands):
    print(f"  [{i}] {c['fields'].get('email')}")

indice = int(sys.argv[1]) if len(sys.argv) > 1 else 1
escolhido = cands[indice]
campos = escolhido["fields"]
email = campos.get("email")

cfg = json.load(open("spike/config.json"))
cfg["email"] = email
cfg["email_password"] = campos.get("emailPassword", "")
cfg["email_totp_secret"] = campos.get("totpSecret", "")
cfg.pop("email_dropinbox", None)
json.dump(cfg, open("spike/config.json", "w"), indent=2)
with open("spike/email_vault.json", "w") as f:
    json.dump(campos, f)
print("config.json apontando para:", email)
