"""Серверные проверки анти-чита: идемпотентность наград и лимиты payload (e6)."""
import asyncio
import json
import sys
from pathlib import Path

import pytest

BOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BOT_DIR))

import database
import game_data
from db import achievements as db_achievements
from routes import api_meta, web_api


@pytest.fixture
def isolated_db(tmp_path):
    tmp = tmp_path / "security.db"
    orig = database.DB_PATH
    database.DB_PATH = tmp
    database.init_db()
    try:
        yield tmp
    finally:
        database.DB_PATH = orig


class _FakeReq:
    def __init__(self, payload=None, query=None, content_length=None):
        self._payload = payload or {}
        self.query = query or {}
        self.content_length = content_length

    async def json(self):
        return self._payload


def _fake_identity(uid):
    return {"uid": uid, "un": "auditor", "fn": "Аудитор"}


def _bal(uid):
    return database.get_or_create_meta_profile(uid)["tugriki"]


def _solo_proven(uid, event_id="vlad_husband"):
    """Легитимный пройденный забег: серверный чекпойнт с добитым боссом на фазе 5."""
    database.start_raid_solo_run(uid, event_id)
    database.save_raid_solo_progress(
        uid, event_id, {"kents_killed": 5, "phase_index": 5, "boss_hp": 0, "hero_hp": 25, "items": []}
    )


def test_solo_forged_finish_pays_nothing(isolated_db, monkeypatch):
    uid = 900005
    monkeypatch.setattr(web_api, "verify_game_token", lambda token: _fake_identity(uid))
    payload = {"token": "t", "event_id": "vlad_husband", "won": True, "damage": 1000}

    body = json.loads(asyncio.run(web_api.game_raid_solo_finish_api(_FakeReq(payload))).text)
    assert body["ok"] is True and body["rewards"] is None
    assert body["completions_count"] == 0
    assert _bal(uid) == 0


def test_solo_finish_rewards_only_once(isolated_db, monkeypatch):
    uid = 900001
    monkeypatch.setattr(web_api, "verify_game_token", lambda token: _fake_identity(uid))
    payload = {"token": "t", "event_id": "vlad_husband", "won": True, "damage": 1000}

    _solo_proven(uid)
    first = asyncio.run(web_api.game_raid_solo_finish_api(_FakeReq(payload)))
    body1 = json.loads(first.text)
    bal_after_first = _bal(uid)

    # 20 повторных finish в пределах rate-limit не должны ничего начислять.
    for _ in range(20):
        resp = asyncio.run(web_api.game_raid_solo_finish_api(_FakeReq(payload)))
        body2 = json.loads(resp.text)
        assert body2["ok"] is True and body2["rewards"] is None

    # Стресс на уровне БД: 200 закрытий подряд — награда только у первого.
    awarded = sum(
        1 for _ in range(200) if database.finish_raid_solo_run(uid, "vlad_husband", True)["awarded"]
    )
    assert awarded == 0

    assert body1["rewards"] is not None and body1["rewards"]["tugriki"] > 0
    assert body1["rewards"]["clear_bonus"] == 700
    assert body2["completions_count"] == 1
    assert _bal(uid) == bal_after_first


def test_solo_second_completion_same_day_is_daily_capped(isolated_db, monkeypatch):
    uid = 900006
    monkeypatch.setattr(web_api, "verify_game_token", lambda token: _fake_identity(uid))
    payload = {"token": "t", "event_id": "vlad_husband", "won": True, "damage": 1000}

    _solo_proven(uid)
    first = json.loads(asyncio.run(web_api.game_raid_solo_finish_api(_FakeReq(payload))).text)
    assert first["rewards"]["tugriki"] > 0 and first["completions_count"] == 1
    bal_after_first = _bal(uid)

    _solo_proven(uid)
    second = json.loads(asyncio.run(web_api.game_raid_solo_finish_api(_FakeReq(payload))).text)
    assert second["completions_count"] == 2, "Победа засчитывается даже под дневным капом"
    assert second["rewards"]["tugriki"] == 0 and second["rewards"]["xp"] == 0
    assert second["rewards"]["clear_bonus"] == 0 and second["rewards"]["daily_capped"] is True
    assert _bal(uid) == bal_after_first


def test_solo_progress_cannot_reopen_closed_run(isolated_db):
    uid = 900002
    _solo_proven(uid)
    assert database.finish_raid_solo_run(uid, "vlad_husband", True)["awarded"] is True
    database.save_raid_solo_progress(
        uid, "vlad_husband", {"kents_killed": 5, "phase_index": 3, "boss_hp": 0, "items": []}
    )
    res = database.finish_raid_solo_run(uid, "vlad_husband", True)
    assert res["awarded"] is False and res["completions_count"] == 1

    run = database.get_raid_solo_run(uid, "vlad_husband")
    assert run["run_state"]["closed"] is True and run["run_state"]["kents_killed"] == 0


def test_story_stage_tugriki_paid_per_battle_win(isolated_db):
    from game_data.story import STORY_TUGRIKI_BY_STAGE

    uid = 900007
    rew = database.award_run_rewards(
        uid, damage=100, mode="story", won=False, stage=3, battle_won=True, enemy_kind="boss"
    )
    assert rew["gained_tugriki"] == STORY_TUGRIKI_BY_STAGE[3], "Победа над боссом этапа платит его Тугрики"

    bal = _bal(uid)
    lost = database.award_run_rewards(uid, damage=100, mode="story", won=False, stage=3, battle_won=False)
    assert lost["gained_tugriki"] == 0, "Проигранный бой не платит"
    assert _bal(uid) == bal


def test_score_run_delta_awards_only_new_damage(isolated_db, monkeypatch):
    from game_data.skills_tree import damage_to_xp

    uid = 900008
    monkeypatch.setattr(web_api, "verify_game_token", lambda token: _fake_identity(uid))

    def post(damage, run_id=None):
        payload = {
            "token": "t", "score": 10, "stage": 1, "turns": 10,
            "damage": damage, "mode": "story",
        }
        if run_id is not None:
            payload["run_id"] = run_id
        return json.loads(asyncio.run(web_api.game_score_api(_FakeReq(payload))).text)

    assert post(100, "run-a")["meta_rewards"]["gained_xp"] == damage_to_xp(100, "story")
    # Накопленный total 250 → платим только за 150 нового урона.
    assert post(250, "run-a")["meta_rewards"]["gained_xp"] == damage_to_xp(150, "story")
    # Replay того же total → дельта 0, награды нет.
    assert post(250, "run-a")["meta_rewards"] is None
    # Новый забег → свежий baseline.
    assert post(120, "run-b")["meta_rewards"]["gained_xp"] == damage_to_xp(120, "story")
    # Без run_id — легаси-путь без изменений.
    assert post(100)["meta_rewards"]["gained_xp"] == damage_to_xp(100, "story")


def test_raid_sync_finished_without_new_damage_pays_nothing(isolated_db, monkeypatch):
    uid = 900003
    monkeypatch.setattr(web_api, "verify_game_token", lambda token: _fake_identity(uid))
    payload = {
        "token": "t", "event_id": "sonya_syphilis",
        "run_damage": 500, "kents_killed": 1, "run_finished": True,
    }
    first = asyncio.run(web_api.game_raid_sync_api(_FakeReq(payload)))
    bal_after_first = _bal(uid)
    assert json.loads(first.text)["meta_rewards"] is not None

    for _ in range(20):
        resp = asyncio.run(web_api.game_raid_sync_api(_FakeReq(payload)))
        body = json.loads(resp.text)
        assert body["delta"] == 0 and body["meta_rewards"] is None
    assert _bal(uid) == bal_after_first


def test_meta_payload_cap(isolated_db):
    req = _FakeReq({"token": "t", "hero_id": "artem"}, content_length=100000)
    resp = asyncio.run(api_meta.meta_hero_unlock_api(req))
    assert resp.status == 413


def test_achievement_claim_is_idempotent(isolated_db):
    uid = 900004
    ach = next(a for a in game_data.ACHIEVEMENTS if int(a.get("reward_tugriki", 0)) > 0)
    database._db_run(
        "INSERT INTO player_achievements (user_id, achievement_id, progress, claimed) VALUES (%s, %s, %s, 0);",
        "INSERT INTO player_achievements (user_id, achievement_id, progress, claimed) VALUES (?, ?, ?, 0);",
        (uid, ach["id"], int(ach["target"])),
    )
    first = db_achievements.claim_achievement(uid, ach["id"])
    bal = _bal(uid)
    second = db_achievements.claim_achievement(uid, ach["id"])
    assert first["ok"] is True and second["ok"] is False
    assert _bal(uid) == bal == int(ach["reward_tugriki"])
