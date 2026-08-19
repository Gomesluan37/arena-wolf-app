from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt

from app.services.cliente_service import autenticar_cliente, obter_conta_cliente

_ALGORITHM = "HS256"


def _get_client_auth_secret() -> str:
    secret = (
        os.getenv("CLIENT_AUTH_SECRET")
        or os.getenv("SUPABASE_KEY")
        or os.getenv("SUPABASE_SERVICE_ROLE_KEY")
        or ""
    ).strip()
    if not secret:
        raise RuntimeError("CLIENT_AUTH_SECRET nao esta configurado no .env.")
    return secret


def gerar_token_cliente(cliente: dict[str, Any]) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": cliente["id"],
        "tipo": "cliente",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=30)).timestamp()),
    }
    return jwt.encode(payload, _get_client_auth_secret(), algorithm=_ALGORITHM)


def login_cliente(usuario: str, senha: str) -> dict[str, Any] | None:
    cliente = autenticar_cliente(usuario, senha)
    if not cliente:
        return None
    return {"token": gerar_token_cliente(cliente), "cliente": cliente}


def validar_token_cliente(token: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(token, _get_client_auth_secret(), algorithms=[_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise ValueError("Token de cliente invalido ou expirado.") from exc

    if payload.get("tipo") != "cliente" or not payload.get("sub"):
        raise ValueError("Token de cliente invalido.")

    cliente = obter_conta_cliente(payload["sub"])
    if not cliente:
        raise ValueError("Cliente nao encontrado.")
    return cliente
