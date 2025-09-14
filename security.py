from scripts.recorder import MotionAudioRecorder
import json
import os
import logging as log
from getpass import getpass
from scripts.crypt import decrypt

CONFIG_DEFAULT = {
    "video_device": 0,
    "audio_device": None,
    "sensitivity": 700000,
    "timeout": 5,
    "output_dir": "./records",
    "ema_alpha": 0.8,
    "debug": False,
    "telegram": {
        "api_id": "",
        "api_hash": "",
        "bot_token": "",
        "username": ""
    }
}
CONFIG_PATH = 'config.json'
LOG_PATH = 'security.log'

def main():
    log.basicConfig(
        level=log.INFO,
        format='[%(asctime)s] %(levelname)s %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S',
        filename=LOG_PATH,
        filemode='a',
        encoding='utf-8',
    )
    if not os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
            json.dump(CONFIG_DEFAULT, f, ensure_ascii=False, indent=2)
            
        log.info('Created config.json. Please fill Telegram info and relaunch.')
        
        return

    with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
        cfg = json.load(f)

    tg = cfg.get('telegram', {})
    if not isinstance(tg, dict):
        log.error('Секция telegram в конфиге имеет неверный формат')
        raise SystemExit(1)

    # Запрос кода для расшифровки
    secret = getpass('Введите код для расшифровки: ')

    def _dec_required(key: str) -> str:
        val = tg.get(key)
        if val is None or val == "":
            log.error(f"Отсутствует telegram.{key} в config.json")
            raise SystemExit(1)
        try:
            return decrypt(secret, str(val))
        except Exception as e:
            log.error(f"Не удалось расшифровать telegram.{key}: {e}")
            raise SystemExit(1)

    api_id_str = _dec_required('api_id')
    api_hash = _dec_required('api_hash')
    bot_token = _dec_required('bot_token')
    username = tg.get('username') or ''
    if not username:
        log.error('Отсутствует telegram.username в config.json')
        raise SystemExit(1)

    recorder = MotionAudioRecorder(
        video_device=cfg.get('video_device', 0),
        audio_device=cfg.get('audio_device'),
        sensitivity=cfg.get('sensitivity', 700000),
        timeout=cfg.get('timeout', 5),
        output_dir=cfg.get('output_dir', './records'),
        ema_alpha=cfg.get('ema_alpha', 0.8),
        debug=cfg.get('debug', False),
        api_id=int(api_id_str),
        api_hash=api_hash,
        bot_token=bot_token,
        username=username,
    )

    recorder.run()

if __name__ == '__main__':
    main()
