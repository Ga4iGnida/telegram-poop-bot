"""Local dev server for Playwright checks (no bot, no secrets).

Run: python tests/dev_server.py [port]
Prints DEV_URL=<url> with a freshly signed token for a local test user,
then serves the WebApp + API on 127.0.0.1 using an isolated SQLite file.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("BOT_TOKEN", "dev-secret-key")
# aiohttp's native sendfile can stall static responses on Windows dev hosts.
os.environ["AIOHTTP_NOSENDFILE"] = "1"

import db  # noqa: E402
from db.core import init_db  # noqa: E402
from game_data import sign_game_token  # noqa: E402
from routes.web_api import register_web_routes  # noqa: E402
from aiohttp import web  # noqa: E402


def _is_admin_identity(uid, username) -> bool:
    return False


def is_maintenance_tester(uid, username) -> bool:
    return False


def has_maintenance_access(uid, username) -> bool:
    return False


_BOT_USERNAME = "local_dev"
LOG_BUFFER = []


def get_admin_data() -> dict:
    return {"id": 0, "username": ""}


class _OfflineBot:
    async def get_user_profile_photos(self, *args, **kwargs):
        return type("Photos", (), {"photos": []})()


bot = _OfflineBot()


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8123
    db_file = Path(os.environ.get("TEMP", "/tmp")) / "tanya_playwright.db"
    if db_file.exists():
        db_file.unlink()
    db.DB_PATH = db_file  # isolated from the real history.db
    init_db()
    app = web.Application()
    register_web_routes(app)
    token = sign_game_token(
        {"uid": 987654321, "un": "playwright", "fn": "PW Тест"}
    )
    print(f"DEV_URL=http://127.0.0.1:{port}/game/?token={token}", flush=True)
    web.run_app(app, host="127.0.0.1", port=port, print=None)


if __name__ == "__main__":
    main()
