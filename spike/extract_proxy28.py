"""Extrai a URL do proxy residencial (id 28) e grava /tmp/proxy28.json — sem imprimir segredos."""
import json
import urllib.parse

from app.database import SessionLocal
from app.publishing.models import Proxy

db = SessionLocal()
p = db.get(Proxy, 28)
db.close()
if p is None:
    raise SystemExit("proxy 28 nao encontrado")

def q(s):
    return urllib.parse.quote(str(s), safe="")

url = f"{p.protocolo}://{q(p.usuario)}:{q(p.senha)}@{p.host}:{p.porta}"
with open("/tmp/proxy28.json", "w") as f:
    json.dump({"proxy": url, "nome": p.nome_interno}, f)
print("ok —", p.nome_interno, "(", p.tipo_ip, ")")
