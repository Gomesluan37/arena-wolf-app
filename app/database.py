import os
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv
from supabase import Client, create_client

from app.local_database import LocalSQLiteClient

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _read_env(name: str) -> str | None:
    value = os.getenv(name)
    if value is None:
        return None
    normalized = value.strip().strip('"').strip("'")
    return normalized or None


SUPABASE_URL = _read_env("SUPABASE_URL")
SUPABASE_KEY = (
    _read_env("SUPABASE_KEY")
    or _read_env("SUPABASE_ANON_KEY")
    or _read_env("SUPABASE_SERVICE_ROLE_KEY")
)
DATABASE_PROVIDER = (_read_env("DATABASE_PROVIDER") or "sqlite").lower()
SQLITE_DB_PATH = Path(_read_env("SQLITE_DB_PATH") or (BASE_DIR / "data" / "arena_wolf.db"))
EXTERNAL_AUTOMATIONS_ENABLED = (
    (_read_env("EXTERNAL_AUTOMATIONS_ENABLED") or ("true" if DATABASE_PROVIDER == "supabase" else "false"))
    .strip()
    .lower()
    in {"1", "true", "sim", "yes", "on"}
)

if DATABASE_PROVIDER == "supabase":
    if not SUPABASE_URL:
        raise RuntimeError("SUPABASE_URL nao esta definido. Verifique o .env ou as variaveis de ambiente.")
    if not SUPABASE_KEY:
        raise RuntimeError("SUPABASE_KEY nao esta definido. Verifique o .env ou as variaveis de ambiente.")

    supabase: Client | LocalSQLiteClient = create_client(SUPABASE_URL, SUPABASE_KEY)
else:
    supabase = LocalSQLiteClient(SQLITE_DB_PATH)


def get_supabase_host() -> str:
    if DATABASE_PROVIDER != "supabase":
        return str(SQLITE_DB_PATH)

    try:
        return urlparse(SUPABASE_URL or "").hostname or "host-desconhecido"
    except ValueError:
        return "host-desconhecido"


def format_supabase_exception(exc: Exception, *, action: str = "acessar o banco") -> str:
    raw_message = str(exc).strip()
    normalized = raw_message.lower()
    host = get_supabase_host()

    if "10061" in raw_message or "connection refused" in normalized or "recusou ativamente" in normalized:
        return (
            f"Nao foi possivel conectar ao Supabase ({host}). "
            "A conexao foi recusada. Verifique sua internet, firewall/proxy "
            "ou se a URL do projeto esta correta no .env."
        )

    if "timeout" in normalized or "timed out" in normalized:
        return (
            f"O Supabase ({host}) demorou para responder ao tentar {action}. "
            "Verifique conectividade de rede e tente novamente."
        )

    if "getaddrinfo failed" in normalized or "name or service not known" in normalized:
        return (
            f"Nao foi possivel resolver o host do Supabase ({host}). "
            "Revise o SUPABASE_URL no .env."
        )

    if "does not exist" in normalized or "column" in normalized or "relation" in normalized:
        return (
            "Conectou ao Supabase, mas o schema esperado nao foi encontrado. "
            "Aplique os arquivos SQL mais recentes em schema/ antes de usar o app."
        )

    if raw_message:
        return f"Falha ao {action}. Detalhe: {raw_message}"

    return f"Nao foi possivel {action}."


def automacoes_externas_habilitadas() -> bool:
    return EXTERNAL_AUTOMATIONS_ENABLED
