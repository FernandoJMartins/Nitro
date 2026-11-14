#!/usr/bin/env python3
"""Spike 2 — criação de conta VIA API do app (instagrapi do Nitro), SEM navegador.

Mesmo canal não-oficial do app que o Nitro usa para login/publicação:
comprar SMS → send_signup_sms_code → código lido do sms-receiver →
accounts_create (create_validated) → bio/foto → settings no formato do Nitro.
"""
import json
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, ".")
from instagrapi import Client  # noqa: E402
from instagrapi.mixins.challenge import ChallengeChoice  # noqa: E402

from run_spike import SmsClient, acao_segura, escolher_compra  # noqa: E402

LOG = logging.getLogger("spike.api_signup")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = json.load(open("config.json"))
    out = Path(cfg.get("out_dir", "out")) / datetime.now().strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    fh = logging.FileHandler(out / "spike.log", encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.getLogger().addHandler(fh)
    LOG.info("saída em %s", out)

    result = {"ok": False, "stages": [], "notes": [], "iniciado_em": datetime.now().isoformat()}
    sms = SmsClient(cfg["sms_receiver_url"])
    proxy = cfg.get("proxy") or None

    try:
        order = escolher_compra(sms, cfg)
        pid = f"{order['provider']}:{order['id']}"
        result["order"] = {"pid": pid, "phone": order["phone"], "provider": order["provider"]}
        LOG.info("número comprado: %s (pid %s)", order["phone"], pid)

        cl = Client(proxy=proxy)

        def handler(username, choice):
            LOG.info("fork pediu o código (choice=%s) — lendo do sms-receiver...", choice)
            if choice == ChallengeChoice.SMS or "SMS" in str(choice):
                codigo = sms.wait_code(pid, float(cfg.get("code_timeout_min", 8)))
                LOG.info("código obtido: %s", codigo)
                return codigo
            return None

        cl.challenge_code_handler = handler

        user = cl.signup(
            username=cfg["username"],
            password=cfg["password"],
            phone_number=order["phone"],
            full_name=cfg["full_name"],
            year=1994,
            month=5,
            day=17,
        )
        result["stages"].append("signup_api_ok")
        LOG.info("CONTA CRIADA: @%s (id %s)", user.username, user.pk)

        # sessão: o create_validated pode já deixar logado; senão, login normal
        try:
            cl.user_info(cl.user_id)
            LOG.info("sessão já ativa após a criação")
        except Exception:  # noqa: BLE001
            LOG.info("fazendo login com a senha criada...")
            cl.login(cfg["username"], cfg["password"])

        if cfg.get("bio") and hasattr(cl, "account_set_biography"):
            cl.account_set_biography(cfg["bio"])
            result["stages"].append("bio_ok")
        foto = Path(cfg["profile_pic"])
        if foto.exists() and hasattr(cl, "account_change_picture"):
            cl.account_change_picture(foto)
            result["stages"].append("foto_ok")

        settings_blob = json.dumps(cl.get_settings())
        (out / "session_settings.json").write_text(settings_blob, encoding="utf-8")
        LOG.info("settings serializados (%d bytes) — formato do session_data do Nitro", len(settings_blob))

        cl2 = Client(proxy=proxy)
        cl2.set_settings(json.loads(settings_blob))
        cl2.user_info(cl2.user_id)
        result["stages"].append("sessao_validada")
        LOG.info("sessão reidratada e validada")

        acao_segura(sms, pid, "finish", result)
        result["ok"] = True
        result["notes"].append("pedido SMS finalizado")
    except Exception as exc:  # noqa: BLE001
        LOG.exception("criação via API falhou")
        result["notes"].append(f"erro: {exc!r}")
        pid = result.get("order", {}).get("pid")
        if pid:
            acao_segura(sms, pid, "cancel", result)
    finally:
        result["terminado_em"] = datetime.now().isoformat()
        (out / "result_api.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        print("\n===== RESUMO =====")
        print(json.dumps(result, indent=2, ensure_ascii=False))
        print(f"saída em {out}")


if __name__ == "__main__":
    main()
