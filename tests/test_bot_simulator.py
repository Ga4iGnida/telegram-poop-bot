"""Balance spec stage 3: starter deck (lv.1, no tree) vs story stages 1-8.

Runs the real JS battle modules headless in Node (tests/sim_bot.js) with a
SmartBot and a SpamBot, then checks the winrate gap. Fixed RNG seed for a
reproducible sample; override with SIM_SEED to resample.
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

BOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BOT_DIR))

import game_data  # noqa: E402


def test_starter_deck_balance_simulator():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is not installed")

    cfg = game_data.get_client_game_config()
    tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    try:
        json.dump(cfg, tmp, ensure_ascii=False)
        tmp.close()
        proc = subprocess.run(
            [node, str(BOT_DIR / "tests" / "sim_bot.js"), tmp.name],
            cwd=str(BOT_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
    except subprocess.TimeoutExpired:
        pytest.fail("tests/sim_bot.js timed out after 180s")
    finally:
        Path(tmp.name).unlink(missing_ok=True)

    payload = None
    for line in proc.stdout.splitlines():
        if line.startswith("SIM_RESULT:"):
            payload = json.loads(line[len("SIM_RESULT:"):])

    assert payload is not None, (
        "sim_bot.js produced no SIM_RESULT line\n"
        f"stdout tail:\n{proc.stdout[-2000:]}\nstderr tail:\n{proc.stderr[-2000:]}"
    )
    assert "fatal" not in payload, f"simulator crashed: {payload['fatal']}"
    assert proc.returncode == 0, f"sim_bot.js exited {proc.returncode}\n{proc.stderr[-2000:]}"

    smart = payload["smart"]
    spam = payload["spam"]
    print(
        f"\n[bot-sim] runs={payload['runs']} each | "
        f"smart winrate={smart['winrate']:.1%} avgStage={smart['avgStage']} | "
        f"spam winrate={spam['winrate']:.1%} avgStage={spam['avgStage']} | "
        f"errors={len(payload['errors'])}"
    )

    assert not payload["errors"], f"simulator run errors: {payload['errors']}"
    assert smart["winrate"] > spam["winrate"], "SmartBot must out-win SpamBot"
    assert smart["winrate"] >= 0.15, (
        f"starter-deck SmartBot winrate {smart['winrate']:.1%} is below the 15% floor "
        f"(spec target ~30%)"
    )
    assert spam["winrate"] <= 0.15, (
        f"SpamBot winrate {spam['winrate']:.1%} exceeds the 15% ceiling (spec target <=5%)"
    )
