import argparse
import json
import logging as log
import os
from getpass import getpass
from typing import Any, Dict

from security import CONFIG_DEFAULT, CONFIG_PATH
from scripts.crypt import encrypt

def _load_config(path: str) -> Dict[str, Any]:
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    # Копия дефолта
    return json.loads(json.dumps(CONFIG_DEFAULT))


def _save_config(path: str, cfg: Dict[str, Any]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def main() -> None:
    log.basicConfig(level=log.INFO, format="%(levelname)s %(message)s")

    parser = argparse.ArgumentParser(description="Шифрует Telegram ключи в config.json")
    parser.add_argument("--api-id", dest="api_id", help="Telegram api_id (число)")
    parser.add_argument("--api-hash", dest="api_hash", help="Telegram api_hash")
    parser.add_argument("--bot-token", dest="bot_token", help="Telegram bot token")
    parser.add_argument(
        "-p",
        "--password",
        dest="password",
        help="Пароль/код для шифрования",
    )
    parser.add_argument(
        "-c",
        "--config",
        dest="config",
        default=CONFIG_PATH,
        help=f"Путь к config.json (default: {CONFIG_PATH})",
    )
    args = parser.parse_args()

    api_id = args.api_id or input("Введите Telegram api_id: ").strip()
    api_hash = args.api_hash or input("Введите Telegram api_hash: ").strip()
    bot_token = args.bot_token or input("Введите Telegram bot_token: ").strip()
    password = args.password or getpass("Введите пароль для шифрования: ")

    if not api_id or not api_hash or not bot_token or not password:
        log.error("Все значения обязательны: api_id, api_hash, bot_token, пароль")
        raise SystemExit(1)

    cfg = _load_config(args.config)
    if not isinstance(cfg.get("telegram"), dict):
        cfg["telegram"] = {}

    # Шифруем и сохраняем
    cfg["telegram"]["api_id"] = encrypt(password, str(api_id))
    cfg["telegram"]["api_hash"] = encrypt(password, api_hash)
    cfg["telegram"]["bot_token"] = encrypt(password, bot_token)

    _save_config(args.config, cfg)
    log.info(f"Обновлён {args.config}: поля telegram.api_id/api_hash/bot_token зашифрованы")


if __name__ == "__main__":
    main()

