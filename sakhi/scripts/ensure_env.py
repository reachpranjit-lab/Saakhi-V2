from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"
TEMPLATE_PATH = ROOT / ".env.example"


def _parse_env(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _set_key(text: str, key: str, value: str) -> str:
    lines = text.splitlines()
    for idx, raw in enumerate(lines):
        if raw.strip().startswith(f"{key}="):
            lines[idx] = f"{key}={value}"
            return "\n".join(lines) + "\n"
    return text.rstrip() + f"\n{key}={value}\n"


def main() -> int:
    if not ENV_PATH.exists():
        if TEMPLATE_PATH.exists():
            ENV_PATH.write_text(TEMPLATE_PATH.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            ENV_PATH.write_text("LLM_PROVIDER=gemini\nGEMINI_API_KEY=\n", encoding="utf-8")
        print("[OK] Created .env")

    text = ENV_PATH.read_text(encoding="utf-8")
    values = _parse_env(text)
    provider = (values.get("LLM_PROVIDER") or "gemini").lower()

    if provider in {"gemini", "auto"} and not values.get("GEMINI_API_KEY"):
        print()
        print("Sakhi needs your Gemini API key for the default voice brain.")
        print("Get one here: https://aistudio.google.com/apikey")
        key = input("Paste Gemini API key (leave blank to stop): ").strip()
        if not key:
            print("[X] Gemini key missing. Add GEMINI_API_KEY in .env, or set LLM_PROVIDER=ollama.")
            return 1
        ENV_PATH.write_text(_set_key(text, "GEMINI_API_KEY", key), encoding="utf-8")
        print("[OK] Gemini key saved in .env")

    if provider == "ollama":
        print("[OK] Ollama mode selected. Make sure Ollama is running and the model is pulled.")
        print("Recommended for 8GB RAM: ollama pull qwen2.5:3b")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
