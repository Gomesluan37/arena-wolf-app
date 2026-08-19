from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
PROMPTS_DIR = BASE_DIR / "prompts"
ARENA_WOLF_WHATSAPP_PROMPT_PATH = PROMPTS_DIR / "arena_wolf_whatsapp_system_prompt.txt"


def carregar_prompt_atendente_whatsapp() -> str:
    return ARENA_WOLF_WHATSAPP_PROMPT_PATH.read_text(encoding="utf-8").strip()
