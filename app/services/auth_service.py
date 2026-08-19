import bcrypt

from app.database import format_supabase_exception, supabase
from app.services.schema_compat import decode_bytea_text, encode_bytea_text, utc_now_iso

_CARGOS_VALIDOS = {"admin", "gerente", "atendente", "operador"}


def _hash_password(raw: str) -> str:
    return bcrypt.hashpw(raw.encode(), bcrypt.gensalt()).decode()


def _is_bcrypt_hash(value: str) -> bool:
    return isinstance(value, str) and value.startswith(("$2a$", "$2b$", "$2y$"))


def _extract_stored_password(funcionario: dict) -> str:
    senha_hash = decode_bytea_text(funcionario.get("senha_hash"))
    if senha_hash:
        return senha_hash
    return funcionario.get("senha", "") or ""


def _sanitize_funcionario(funcionario: dict) -> dict:
    sanitized = dict(funcionario)
    sanitized.pop("senha_hash", None)
    sanitized.pop("senha", None)
    return sanitized


def _check_password(stored_password: str, raw: str) -> bool:
    if not stored_password or raw is None:
        return False

    if not _is_bcrypt_hash(stored_password):
        return stored_password == raw

    try:
        return bcrypt.checkpw(raw.encode(), stored_password.encode())
    except (ValueError, TypeError):
        return False


def _migrar_senha_legada(funcionario_id: str, raw: str) -> None:
    try:
        (
            supabase.table("funcionarios")
            .update(
                {
                    "senha_hash": encode_bytea_text(_hash_password(raw)),
                    "senha_algoritmo": "bcrypt",
                }
            )
            .eq("id", funcionario_id)
            .execute()
        )
    except Exception as exc:
        print(f"Erro ao migrar senha legada do funcionario {funcionario_id}: {exc}")


def _normalizar_usuario(usuario: str) -> str:
    usuario_limpo = (usuario or "").strip().lower()
    if len(usuario_limpo) < 3:
        raise ValueError("Usuario deve ter ao menos 3 caracteres.")
    return usuario_limpo


def _normalizar_nome(nome: str, *, usuario_fallback: str = "") -> str:
    nome_limpo = " ".join((nome or "").split())
    if not nome_limpo:
        nome_limpo = usuario_fallback
    if len(nome_limpo) < 3:
        raise ValueError("Nome do funcionario deve ter ao menos 3 caracteres.")
    return nome_limpo


def _normalizar_cargo(cargo: str | None) -> str:
    cargo_limpo = (cargo or "admin").strip().lower()
    if cargo_limpo not in _CARGOS_VALIDOS:
        raise ValueError(f"Cargo invalido. Use um destes: {', '.join(sorted(_CARGOS_VALIDOS))}.")
    return cargo_limpo


def _autenticar_usuario_antigo(usuario, senha):
    return autenticar_usuario(usuario, senha)


def criar_funcionario_inicial():
    try:
        res = (
            supabase.table("funcionarios")
            .select("id")
            .is_("deleted_at", "null")
            .limit(1)
            .execute()
        )
        if res.data:
            return

        payload = {
            "usuario": "admin",
            "senha_hash": encode_bytea_text(_hash_password("123")),
            "senha_algoritmo": "bcrypt",
            "nome": "Administrador",
            "cargo": "admin",
        }
        supabase.table("funcionarios").insert(payload).execute()
        print("Funcionario administrador inicial criado: admin / 123")
    except Exception as exc:
        print(f"Erro ao verificar/criar funcionario inicial: {exc}")


def listar_funcionarios():
    try:
        res = (
            supabase.table("funcionarios")
            .select("id, usuario, nome, cargo, criado_em, atualizado_em, ultimo_login_em")
            .is_("deleted_at", "null")
            .order("nome")
            .execute()
        )
        return res.data or []
    except Exception as exc:
        print(f"Erro ao listar funcionarios: {exc}")
        return []


def criar_novo_funcionario(dados):
    usuario = _normalizar_usuario(dados.get("usuario"))
    senha = (dados.get("senha") or "").strip()
    if not senha:
        raise ValueError("Senha e obrigatoria.")

    nome = _normalizar_nome(dados.get("nome"), usuario_fallback=usuario)
    cargo = _normalizar_cargo(dados.get("cargo"))

    try:
        existing = (
            supabase.table("funcionarios")
            .select("id")
            .eq("usuario", usuario)
            .is_("deleted_at", "null")
            .limit(1)
            .execute()
        )
        if existing.data:
            raise ValueError("Ja existe um funcionario com esse usuario.")

        payload = {
            "usuario": usuario,
            "senha_hash": encode_bytea_text(_hash_password(senha)),
            "senha_algoritmo": "bcrypt",
            "nome": nome,
            "cargo": cargo,
        }
        return supabase.table("funcionarios").insert(payload).execute()
    except ValueError:
        raise
    except Exception as exc:
        raise RuntimeError(format_supabase_exception(exc, action="criar o funcionario")) from exc


def excluir_funcionario(id_funcionario):
    return (
        supabase.table("funcionarios")
        .update({"deleted_at": utc_now_iso()})
        .eq("id", id_funcionario)
        .is_("deleted_at", "null")
        .execute()
    )


def autenticar_usuario(usuario, senha):
    usuario_limpo = (usuario or "").strip().lower()
    senha_limpa = senha or ""
    if not usuario_limpo or not senha_limpa:
        return None

    try:
        res = (
            supabase.table("funcionarios")
            .select("*")
            .eq("usuario", usuario_limpo)
            .is_("deleted_at", "null")
            .limit(1)
            .execute()
        )
        if not res.data:
            return None

        funcionario = res.data[0]
        senha_armazenada = _extract_stored_password(funcionario)
        if not _check_password(senha_armazenada, senha_limpa):
            return None

        if not funcionario.get("senha_hash") and not _is_bcrypt_hash(senha_armazenada):
            _migrar_senha_legada(funcionario["id"], senha_limpa)

        (
            supabase.table("funcionarios")
            .update({"ultimo_login_em": utc_now_iso()})
            .eq("id", funcionario["id"])
            .execute()
        )
        return _sanitize_funcionario(funcionario)
    except Exception as exc:
        raise RuntimeError(format_supabase_exception(exc, action="validar o login")) from exc
