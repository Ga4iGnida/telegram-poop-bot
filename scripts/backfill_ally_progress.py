"""One-time backfill for ally XP and story final-clear rewards missed before 2026-11-28.

Dry-run by default:
    python scripts/backfill_ally_progress.py --live
Apply:
    python scripts/backfill_ally_progress.py --live --apply

Only touches players whose best ally is still level 1-2 (the bug's victims),
plus players who reached stage 12 with a win but never got act2_cleared.
Idempotent via stats.ally_catchup_v1 / stats.act2_cleared.
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / ".env")

parser = argparse.ArgumentParser()
parser.add_argument("--live", action="store_true", help="use NEON_DATABASE_URL")
parser.add_argument("--apply", action="store_true", help="write changes (default: dry-run)")
args = parser.parse_args()

if args.live:
    live_url = os.environ.get("NEON_DATABASE_URL", "").strip()
    if not live_url:
        raise SystemExit("NEON_DATABASE_URL is empty")
    os.environ["DATABASE_URL"] = live_url

import database
from db.allies import award_ally_xp
from db.core import _db_run
from db.profiles import _save_meta_fields

STAGE12_TUGRIKI = 235
ACT1_CLEAR_BONUS = 600
ALLY_PAIRS = (("liza", "rita"), ("tanya", "artem"), ("jenya", "ruslan"))


def max_ally_level(uid: int) -> int:
    rows = _db_run(
        "SELECT MAX(level) FROM player_allies WHERE user_id=%s;",
        "SELECT MAX(level) FROM player_allies WHERE user_id=?;",
        (uid,),
        fetch=True,
    )
    return int(rows[0][0] or 1) if rows else 1


def process(uid: int, apply: bool) -> dict | None:
    prof = database.get_or_create_meta_profile(uid)
    stats = dict(prof.get("stats") or {})
    gs = database.get_player_game_stats(uid) or {}
    max_stage = int(gs.get("max_stage") or 0)
    wins = int(gs.get("wins_count") or 0)
    runs = int(gs.get("total_runs") or 0)
    total_damage = max(int(gs.get("total_damage") or 0), int(stats.get("total_damage") or 0))

    changed = False
    ally_xp = 0
    tugriki_bonus = 0

    # 1) Ally XP catch-up for players who were stuck at Lv.1-2.
    if not stats.get("ally_catchup_v1"):
        catchup = min(200, max(max_stage * 10 + wins * 20, total_damage // 1000))
        if catchup >= 5 and max_ally_level(uid) <= 2 and (runs >= 3 or total_damage >= 3000):
            ally_xp = catchup
            stats["ally_catchup_v1"] = 1
            changed = True
            if apply:
                for pair in ALLY_PAIRS:
                    award_ally_xp(uid, list(pair), catchup)

    # 2) Final story clear that was skipped on zero damage delta.
    if max_stage >= 12 and wins > 0 and not stats.get("act2_cleared"):
        stats["story_wins"] = max(int(stats.get("story_wins") or 0), wins)
        stats["act2_cleared"] = 1
        tugriki_bonus += STAGE12_TUGRIKI * wins
        if not prof.get("story_cleared_tanya"):
            prof = {**prof, "story_cleared_tanya": True}
            tugriki_bonus += ACT1_CLEAR_BONUS
        changed = True

    if not changed:
        return None

    ap_bonus = max(int(prof.get("ascendancy_points_bonus") or 0), 4) if max_stage >= 12 and wins > 0 else int(prof.get("ascendancy_points_bonus") or 0)
    if apply:
        _save_meta_fields(
            uid,
            prof["xp"],
            prof["level"],
            int(prof["tugriki"]) + tugriki_bonus,
            prof["unlocked_heroes"],
            bool(prof["story_cleared_tanya"]),
            prof["selected_cosmetics"],
            prof["owned_cosmetics"],
            stats,
            ap_bonus,
        )
    return {
        "uid": uid,
        "ally_xp_each": ally_xp,
        "tugriki": tugriki_bonus,
        "max_stage": max_stage,
        "wins": wins,
    }


def main() -> None:
    rows = _db_run("SELECT user_id FROM player_meta ORDER BY user_id;", "SELECT user_id FROM player_meta ORDER BY user_id;", fetch=True)
    total = 0
    affected = 0
    ally_total = 0
    tug_total = 0
    for (uid,) in rows:
        try:
            res = process(int(uid), args.apply)
        except Exception as exc:
            print(f"skip {uid}: {type(exc).__name__}: {str(exc)[:160]}")
            continue
        if res:
            affected += 1
            ally_total += res["ally_xp_each"] * 6
            tug_total += res["tugriki"]
            print(
                f"{res['uid']}: +{res['ally_xp_each']} XP x6, +{res['tugriki']} Tugriki, "
                f"max_stage={res['max_stage']} wins={res['wins']}"
            )
        total += 1
    mode = "APPLIED" if args.apply else "DRY-RUN"
    print(f"{mode}: users={total}, affected={affected}, ally_xp_total={ally_total}, tugriki_total={tug_total}")


if __name__ == "__main__":
    main()
