#!/usr/bin/env python3
"""Merge: copia emailPassword/totpSecret do email_vault.json para o config.json."""
import json

v = json.load(open("spike/email_vault.json"))
cfg = json.load(open("spike/config.json"))
cfg["email_password"] = v.get("emailPassword", "")
cfg["email_totp_secret"] = v.get("totpSecret", "")
json.dump(cfg, open("spike/config.json", "w"), indent=2)
print("config.json atualizado com senha e segredo TOTP do e-mail (sem imprimir nada)")
