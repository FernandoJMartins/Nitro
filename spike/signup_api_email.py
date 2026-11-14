#!/usr/bin/env python3
"""Spike 4 — criação via API do app, fluxo legado por E-MAIL (sem SMS, sem navegador).

signup() com email: check_email → send_verify_email → código lido da caixa
própria (drop inbox por GET) → check_confirmation_code → accounts/create.
"""
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, ".")
from instagrapi import Client  # noqa: E402
from instagrapi.mixins.challenge import ChallengeChoice  # noqa: E402

from drop_inbox import ler_codigo  # noqa: E402


class MeuClient(Client):
    """Corrige bug do fork 3.2.12: private_request com with_signature=False
    devolve dict, mas check_age_eligibility chama .json() nele."""

    def check_age_eligibility(self, year, month, day):
        r = self.private_request(
            "consent/check_age_eligibility/",
            data={"_csrftoken": self.token, "day": day, "year": year, "month": month},
            with_signature=False,
        )
        return r.json() if hasattr(r, "json") else r

LOG = logging.getLogger("spike.api_email")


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
    proxy = cfg.get("proxy") or None
    email = cfg["email"]

    try:
        cl = MeuClient(proxy=proxy)

        def handler(username, choice):
            LOG.info("fork pediu o código (choice=%s) — lendo a caixa %s...", choice, email)
            if choice == ChallengeChoice.EMAIL or "EMAIL" in str(choice):
                codigo = ler_codigo(email, float(cfg.get("email_timeout_min", 8)))
                LOG.info("código obtido: %s", codigo)
                return codigo
            return None

        cl.challenge_code_handler = handler

        user = cl.signup(
            username=cfg["username"],
            password=cfg["password"],
            email=email,
            full_name=cfg["full_name"],
            year=1994,
            month=5,
            day=17,
        )
        result["stages"].append("signup_api_email_ok")
        LOG.info("CONTA CRIADA: @%s (id %s)", user.username, user.pk)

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

        result["ok"] = True
        result["notes"].append("conta criada e sessão validada")
    except Exception as exc:  # noqa: BLE001
        LOG.exception("criação via API/e-mail falhou")
        result["notes"].append(f"erro: {exc!r}")
    finally:
        result["terminado_em"] = datetime.now().isoformat()
        (out / "result_api_email.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
        print("\n===== RESUMO =====")
        print(json.dumps(result, indent=2, ensure_ascii=False))
        print(f"saída em {out}")


if __name__ == "__main__":
    main()
