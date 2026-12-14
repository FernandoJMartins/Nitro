"""Importar várias frases de uma vez, separadas por ";" (ou uma por linha).
Rodar: python -m pytest -q test_frases_import.py
"""
import os
import shutil

os.environ["DATABASE_URL"] = "sqlite:///./_smoke_frases_imp.db"
os.environ["STORAGE_DIR"] = "./_smoke_frases_imp_storage"
if os.path.exists("_smoke_frases_imp.db"):
    os.remove("_smoke_frases_imp.db")
shutil.rmtree("_smoke_frases_imp_storage", ignore_errors=True)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import settings  # noqa: E402
from app.main import app  # noqa: E402
from app.routers.phrases import dividir_frases  # noqa: E402


def test_dividir_por_ponto_e_virgula_e_linhas():
    texto = ' Primeira frase. ; Segunda, com vírgula;;\n"Terceira"\r\n  ;  \nQuarta; '
    assert dividir_frases(texto) == ["Primeira frase.", "Segunda, com vírgula", "Terceira", "Quarta"]


def test_dividir_tira_aspas_soltas_das_pontas():
    # colado de um bloco entre aspas: "frase 1\nfrase 2"
    assert dividir_frases('"frase 1\nfrase 2"') == ["frase 1", "frase 2"]
    assert dividir_frases("ele disse \"oi\"") == ['ele disse "oi"']


@pytest.fixture(scope="module")
def api():
    settings.storage_path.mkdir(parents=True, exist_ok=True)
    c = TestClient(app)
    email = sorted(settings.admin_emails_set)[0] if settings.admin_emails_set else "a@a.com"
    tok = c.post("/api/v1/auth/register", json={"email": email, "senha": "segredo1"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    tipo = c.post("/api/v1/phrase-types", json={"nome": "NOVAS FRASES"}, headers=h).json()["id"]
    return c, h, tipo


def test_importar_cria_frases_e_ignora_repetidas(api):
    c, h, tipo = api
    r = c.post("/api/v1/phrases/import", json={"phrase_type_id": tipo, "texto": "a; b ;; a\nc"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json() == {"criadas": 3, "repetidas": 1}
    textos = sorted(p["texto"] for p in c.get(f"/api/v1/phrases?tipo_id={tipo}", headers=h).json())
    assert textos == ["a", "b", "c"]
    origens = {p["origem"] for p in c.get(f"/api/v1/phrases?tipo_id={tipo}", headers=h).json()}
    assert origens == {"manual"}

    r = c.post("/api/v1/phrases/import", json={"phrase_type_id": tipo, "texto": "b; d"}, headers=h)
    assert r.json() == {"criadas": 1, "repetidas": 1}  # "b" já estava na pasta


def test_importar_vazio_e_pasta_alheia(api):
    c, h, tipo = api
    r = c.post("/api/v1/phrases/import", json={"phrase_type_id": tipo, "texto": " ; \n "}, headers=h)
    assert r.status_code == 400
    r = c.post("/api/v1/phrases/import", json={"phrase_type_id": 999999, "texto": "x"}, headers=h)
    assert r.status_code == 404
