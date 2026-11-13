"""Lista os proxies do Nitro (nome, status, tipo de IP) — roda dentro do backend."""
from app.database import SessionLocal
from app.publishing.models import Proxy

db = SessionLocal()
for p in db.query(Proxy).order_by(Proxy.id).all():
    print(p.id, "|", p.nome_interno, "|", p.protocolo, "|",
          f"{p.host}:{p.porta}", "|", p.status, "|", p.tipo_ip, "|", p.latencia_ms)
db.close()
