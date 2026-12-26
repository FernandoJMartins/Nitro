"""Rotas de pastas para organizar mídias (por usuário).

Uma pasta guarda vídeos + fotos + fotos hot juntos. Músicas são universais
(não usam pasta).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user
from ..models import Folder, Media, User
from ..schemas import FolderCreate, FolderOut, FolderUpdate

router = APIRouter(prefix="/api/v1/folders", tags=["folders"])


@router.post("", response_model=FolderOut)
def create_folder(body: FolderCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    nome = body.nome.strip()
    if not nome:
        raise HTTPException(status_code=400, detail="nome é obrigatório")
    if db.scalar(select(Folder).where(Folder.user_id == user.id, Folder.nome == nome)):
        raise HTTPException(status_code=409, detail=f"Você já tem uma pasta '{nome}'")
    folder = Folder(user_id=user.id, nome=nome)
    db.add(folder)
    db.commit()
    db.refresh(folder)
    return folder


@router.get("", response_model=list[FolderOut])
def list_folders(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    pastas = list(db.scalars(select(Folder).where(Folder.user_id == user.id).order_by(Folder.nome)))
    linhas = db.execute(
        select(Media.folder_id, func.count(Media.id), func.max(Media.id))
        .where(Media.user_id == user.id, Media.folder_id.is_not(None))
        .group_by(Media.folder_id)
    )
    resumo = {fid: (total, capa) for fid, total, capa in linhas}
    return [
        FolderOut(
            id=p.id, nome=p.nome, criado_em=p.criado_em,
            total=resumo.get(p.id, (0, None))[0], capa_id=resumo.get(p.id, (0, None))[1],
        )
        for p in pastas
    ]


@router.patch("/{folder_id}", response_model=FolderOut)
def rename_folder(
    folder_id: int, body: FolderUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    folder = db.get(Folder, folder_id)
    if not folder or folder.user_id != user.id:
        raise HTTPException(status_code=404, detail="Pasta não encontrada")
    nome = body.nome.strip()
    if not nome:
        raise HTTPException(status_code=400, detail="nome é obrigatório")
    # não pode colidir com outra pasta do mesmo usuário
    existe = db.scalar(
        select(Folder).where(Folder.user_id == user.id, Folder.nome == nome, Folder.id != folder_id)
    )
    if existe:
        raise HTTPException(status_code=409, detail=f"Você já tem uma pasta '{nome}'")
    folder.nome = nome
    db.commit()
    db.refresh(folder)
    return folder


@router.delete("/{folder_id}", status_code=204)
def delete_folder(folder_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    folder = db.get(Folder, folder_id)
    if not folder or folder.user_id != user.id:
        raise HTTPException(status_code=404, detail="Pasta não encontrada")
    # as mídias NÃO são apagadas — só saem da pasta.
    db.execute(update(Media).where(Media.folder_id == folder_id).values(folder_id=None))
    db.delete(folder)
    db.commit()
