# -*- coding: utf-8 -*-
"""Balance audit driver: runs tests/sim_balance.js scenarios, prints a compact report,
saves full JSON to tests/_balance_report.json. Read-only: changes nothing in the game."""
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

BOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BOT_DIR))

import game_data  # noqa: E402

NODE = shutil.which("node")
assert NODE, "node not found"

USER4 = {"cards": ["fact", "fact"], "legendary": None, "extraLegendary": None}
FACT2STEAL2 = {"cards": ["fact", "fact", "steal_plates", "steal_plates"], "legendary": None, "extraLegendary": None}
MID_TREE = {  # типичный прогресс дерева Тани середины игры
    "computed_stats": {"atk_pct": 0.10, "max_hp": 15, "crit_dmg": 0.15, "synergy_dmg_pct": 0.30, "vuln_bonus_dmg": 0.10}
}

SCENARIOS = [
    # id,                  scenario dict
    ("story-smart",        {"mode": "story", "policy": "smart", "runs": 60}),
    ("story-spam",         {"mode": "story", "policy": "spam", "runs": 60}),
    ("story-greedy",       {"mode": "story", "policy": "greedy", "runs": 60}),
    ("story-synbot",       {"mode": "story", "policy": "synergy", "runs": 60}),
    ("story-user4-smart",  {"mode": "story", "policy": "smart", "runs": 60, "deck": USER4}),
    ("story-user4-spam",   {"mode": "story", "policy": "spam", "runs": 60, "deck": USER4}),
    ("story-user4-greedy", {"mode": "story", "policy": "greedy", "runs": 60, "deck": USER4}),
    ("story-fs2-smart",    {"mode": "story", "policy": "smart", "runs": 60, "deck": FACT2STEAL2}),
    ("story-fs2-spam",     {"mode": "story", "policy": "spam", "runs": 60, "deck": FACT2STEAL2}),
    ("story-noitem-smart", {"mode": "story", "policy": "smart", "runs": 60, "noItems": True}),
    ("story-noitem-spam",  {"mode": "story", "policy": "spam", "runs": 60, "noItems": True}),
    ("story-user4-noitem", {"mode": "story", "policy": "smart", "runs": 60, "deck": USER4, "noItems": True}),
    ("story-lv10-smart",   {"mode": "story", "policy": "smart", "runs": 60, "cardLevel": 10}),
    ("story-tree-smart",   {"mode": "story", "policy": "smart", "runs": 40, "deck": USER4, "meta": MID_TREE}),
    ("endless-smart",      {"mode": "endless", "policy": "smart", "runs": 50, "waveCap": 30}),
    ("endless-spam",       {"mode": "endless", "policy": "spam", "runs": 50, "waveCap": 30}),
    ("endless-user4-smart", {"mode": "endless", "policy": "smart", "runs": 50, "waveCap": 30, "deck": USER4}),
    ("raid-fresh-smart",   {"mode": "raid", "policy": "smart", "runs": 50, "turnCap": 80}),
    ("raid-fresh-spam",    {"mode": "raid", "policy": "spam", "runs": 50, "turnCap": 80}),
    ("raid-fresh-fs2",     {"mode": "raid", "policy": "smart", "runs": 50, "turnCap": 80, "deck": FACT2STEAL2}),
    ("raid-mid-smart",     {"mode": "raid", "policy": "smart", "runs": 50, "turnCap": 80, "raidCurHp": 2500000}),
    ("raid-mid-spam",      {"mode": "raid", "policy": "spam", "runs": 50, "turnCap": 80, "raidCurHp": 2500000}),
]


def main():
    cfg = game_data.get_client_game_config()
    cfg_path = BOT_DIR / "tests" / "_cfg.json"
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")

    results = {}
    total_runs = 0
    t0 = time.time()
    for i, (sid, sc) in enumerate(SCENARIOS, 1):
        env = {"SIMB": json.dumps(sc, ensure_ascii=False), "SIM_SEED": str(1337 + i * 7919)}
        proc = subprocess.run(
            [NODE, str(BOT_DIR / "tests" / "sim_balance.js"), str(cfg_path)],
            cwd=str(BOT_DIR), capture_output=True, text=True, encoding="utf-8", errors="replace",
            env={**{k: v for k, v in __import__("os").environ.items()}, **env},
            timeout=900,
        )
        payload = None
        for line in proc.stdout.splitlines():
            if line.startswith("SIMB_RESULT:"):
                payload = json.loads(line[len("SIMB_RESULT:"):])
        if payload is None or "fatal" in payload:
            print(f"[{i}/{len(SCENARIOS)}] {sid}: FAILED\n  {str(payload)[:300]}")
            results[sid] = {"fatal": str(payload)[:500]}
            continue
        results[sid] = payload
        total_runs += payload["scenario"]["runs"]
        s = payload
        line = (f"[{i}/{len(SCENARIOS)}] {sid}: runs={s['scenario']['runs']} win={s['winrate']:.0%}"
                f" stage={s['avgStage']}")
        if s["scenario"]["mode"] == "endless":
            line = f"[{i}/{len(SCENARIOS)}] {sid}: runs={s['scenario']['runs']} wave={s['avgWave']} hpEnd={s['avgHpEnd']} turns={s['avgTurns']} items={s['avgItems']} deaths={sum(s['deathBosses'].values())}"
        if s["scenario"]["mode"] == "raid":
            line = (f"[{i}/{len(SCENARIOS)}] {sid}: runs={s['scenario']['runs']}"
                    f" dmg/run={s['avgRunDamage']:.0f} phase={s['avgPhase']} hpEnd={s['avgHpEnd']} turns={s['avgTurns']}")
        else:
            line += f" hpEnd={s['avgHpEnd']} turns={s['avgTurns']} items={s['avgItems']} syn={s['avgSynergies']} ults={s['avgUlts']}"
        if s.get("errors"):
            line += f" ERRORS={s['errors']}"
        print(line, flush=True)

    out_path = BOT_DIR / "tests" / "_balance_report.json"
    out_path.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nDone: {total_runs} runs in {time.time() - t0:.0f}s -> {out_path}")


if __name__ == "__main__":
    main()
