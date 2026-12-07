import hashlib
import hmac
import json
import os
import sys
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("BOT_TOKEN", "123456:TEST_TOKEN_FOR_UNIT_TESTS")
os.environ.pop("DATABASE_URL", None)

from aiogram import types

import main
from routes.web_api import _verify_tg_webapp_init_data


def test_private_game_markup_opens_signed_webapp():
    user = types.User(id=42, is_bot=False, first_name="Tester")
    kb = main.build_game_reply_markup(user, private=True)
    game_btn = kb.inline_keyboard[0][0]
    browser_btn = kb.inline_keyboard[1][0]
    assert game_btn.web_app and game_btn.web_app.url.endswith("/game/")
    assert "token=" not in game_btn.web_app.url
    assert browser_btn.callback_data == "game_open_browser"


def test_group_game_markup_keeps_callback_game():
    kb = main.build_game_reply_markup()
    assert kb.inline_keyboard[0][0].callback_game is not None


def test_webapp_init_data_signature_roundtrip():
    bot_token = "123456:TEST_TOKEN_FOR_UNIT_TESTS"
    user = json.dumps({"id": 42, "first_name": "Tester"}, separators=(",", ":"))
    pairs = {"auth_date": str(int(time.time())), "user": user}
    check_str = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    pairs["hash"] = hmac.new(secret, check_str.encode(), hashlib.sha256).hexdigest()
    init_data = urllib.parse.urlencode(pairs)

    assert _verify_tg_webapp_init_data(init_data, bot_token)["id"] == 42
    assert _verify_tg_webapp_init_data(init_data, "bad-token") is None
