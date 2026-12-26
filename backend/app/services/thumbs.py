"""Miniaturas (JPEG pequeno) de fotos e vídeos, geradas na 1ª vez e guardadas em
STORAGE_DIR/thumbs.

Existem porque o iPhone não mostra o 1º quadro de um <video> sem tocar nele, e
porque baixar dezenas de vídeos só para listar é lento no celular. O nome do
arquivo vem do caminho da mídia: a miniatura continua valendo depois que o vídeo
é apagado (retenção pós-postagem), então o histórico segue com imagem.
"""
from __future__ import annotations

import hashlib
import logging
import os
import subprocess
import threading
import time
import uuid
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse
from PIL import Image, ImageOps

from ..config import settings
from .video import FFMPEG

logger = logging.getLogger("nitro.thumbs")

LARGURA, ALTURA = 400, 720
VALIDADE_DIAS = 60  # depois disso é apagada (e refeita se alguém pedir e a mídia existir)
_IMAGEM = {".jpg", ".jpeg", ".png", ".webp"}
# servidor pequeno: no máximo 2 gerações ao mesmo tempo
_vagas = threading.BoundedSemaphore(2)


def _pasta() -> Path:
    p = settings.storage_path / "thumbs"
    p.mkdir(exist_ok=True)
    return p


def _gerar(origem: Path, destino: Path) -> None:
    if origem.suffix.lower() in _IMAGEM:
        with Image.open(origem) as im:
            im.draft("RGB", (LARGURA * 2, ALTURA * 2))
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((LARGURA, ALTURA))
            im.save(destino, "JPEG", quality=78)
        return
    # 1s adentro foge de tela preta de abertura; vídeo mais curto que isso usa o início
    for inicio in ("1", "0"):
        subprocess.run(
            [FFMPEG, "-y", "-v", "error", "-threads", "1", "-ss", inicio, "-i", str(origem), "-frames:v", "1",
             "-vf", f"scale={LARGURA}:-2", "-q:v", "5", str(destino)],
            timeout=20, check=False, capture_output=True,
        )
        if destino.exists() and destino.stat().st_size > 0:
            return
    raise RuntimeError("ffmpeg não gerou o quadro")


def miniatura(caminho: str) -> Path | None:
    """Caminho da miniatura da mídia (relativa a STORAGE_DIR), ou None se não der."""
    destino = _pasta() / (hashlib.sha1(caminho.encode()).hexdigest() + ".jpg")
    if destino.exists():
        return destino
    origem = settings.storage_path / caminho
    if not origem.is_file() or not _vagas.acquire(timeout=15):
        return None
    tmp = destino.with_name(f"{destino.stem}.{uuid.uuid4().hex}.tmp.jpg")
    try:
        if not destino.exists():
            _gerar(origem, tmp)
            os.replace(tmp, destino)
        return destino
    except Exception as exc:  # noqa: BLE001 — sem miniatura a tela mostra um ícone
        logger.warning("sem miniatura para %s: %s", caminho, exc)
        return None
    finally:
        tmp.unlink(missing_ok=True)
        _vagas.release()


def resposta(caminho: str) -> FileResponse:
    arquivo = miniatura(caminho)
    if arquivo is None:
        raise HTTPException(404, "Sem miniatura")
    return FileResponse(arquivo, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=604800"})


def limpar_antigas() -> int:
    limite = time.time() - VALIDADE_DIAS * 86400
    n = 0
    for f in _pasta().glob("*.jpg"):
        if f.stat().st_mtime < limite:
            f.unlink(missing_ok=True)
            n += 1
    return n
