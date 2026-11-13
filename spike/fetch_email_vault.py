#!/usr/bin/env python3
"""Lista os Outlooks ativos do KeyVault e grava o escolhido em email_vault.json
(segredos NUNCA impressos — só o endereço de e-mail, para identificação)."""
import json
import re
import sys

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
# os Outlooks ficam salvos como tipo meta_ads (e-mail + senha do e-mail + totp)
outlooks = [c for c in creds
            if c.get("status") == "ativo"
            and c.get("type") == "meta_ads"
            and any(d in str(c["fields"].get("email", "")).lower() for d in ("@hotmail", "@outlook"))]
print("outlooks/hotmails ativos:", len(outlooks))
for c in outlooks:
    print(f"  id={c['id']} nome={c['name']} email={c['fields'].get('email')}")

if not outlooks:
    sys.exit("nenhum outlook/hotmail ativo no cofre")

escolhido = outlooks[0]
with open("spike/email_vault.json", "w") as f:
    json.dump(escolhido["fields"], f)
email = escolhido["fields"].get("email")
cfg_path = "spike/config.json"
cfg = json.load(open(cfg_path))
cfg["email"] = email
cfg.setdefault("email_timeout_min", 12)
cfg.setdefault("codigo_email_arquivo", "codigo_email.txt")
json.dump(cfg, open(cfg_path, "w"), indent=2)
print("gravado spike/email_vault.json e config.json atualizado para:", email)
