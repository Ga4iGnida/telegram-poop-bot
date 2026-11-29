"""Wave B: ДоТ-движок (Яд / Ожог / Мороз / Молния).

Раннер: реальный static/game/js/battle.js в Node VM с заглушками DOM/рейда.
Проверяем чистые правила движка, без UI и без сети.
"""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

BOT_DIR = Path(__file__).resolve().parent.parent

HARNESS = r"""
const fs = require('fs');
const vm = require('vm');

const ctx = { console, Math, JSON, window: { GameSFX: { bossHit() {}, shield() {}, heal() {} } } };
const el = () => ({
  classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
  style: {}, dataset: {}, children: [], innerHTML: '', textContent: '',
  addEventListener() {}, appendChild() {}, remove() {}, onclick: null, disabled: false
});
ctx.document = {
  getElementById: () => el(), createElement: () => el(), querySelectorAll: () => [],
  addEventListener() {}, body: el(), documentElement: el()
};
ctx.window.document = ctx.document;
ctx.window.addEventListener = () => {};
const prelude = [
  'function $(id){ return window.document.getElementById(id); }',
  'function spawnFloat(){} function playAnimeFX(){} function sfx(){} function logMsg(){}',
  'function triggerAnim(){} function shakeBoss(){} function shakeApp(){} function flashScreenOverlay(){}',
  'function openSettingsModal(){} function closeSettingsModal(){} function syncSettingsUI(){} function startRaidRun(){} function saveCurrentDeckAsPreset(){} function cycleHandSort(){}',
  'function checkBattleOutcome(){ return false; }',
  'function getItemEffect(){ return 0; }',
  'function getBossMechVal(){ return null; }',
  'function addHeroBlock(){}',
  'function escHtml(s){ return String(s == null ? "" : s); }',
  'function ico(){ return ""; }',
  'function applyBossDamageAndSync(b, dmg){ state.totalDamage = (state.totalDamage || 0) + dmg; b.hp = Math.max(0, b.hp - dmg); }',
  'CONFIG = { items: [], cards: {}, heroes: {}, summons: {} };',
  'META = { talents: { computed_stats: {} } };'
].join('\n');
const battleSrc = fs.readFileSync('static/game/js/battle.js', 'utf8');
// Отрезаем хвост с DOM-wiring'ом (там нужны boot.js и живой document).
const cut = battleSrc.search(/^\$\("btn-help"\)/m);
vm.runInNewContext(prelude + '\n' + battleSrc.slice(0, cut > 0 ? cut : battleSrc.length), ctx);

function reset(over) {
  ctx.state = Object.assign({
    mode: 'story', heroId: 'tanya', totalDamage: 0, battleTurn: 1,
    boss: { id: 'test_boss', name: 'B', hp: 10000, max_hp: 10000, block: 0, poison: 0, burn: 0, burnTurns: 0, frostTurns: 0, atkBonus: 0, phaseTurn: 0, vulnTurns: 0, evadeTurns: 0, stunned: false },
    hero: { hp: 100, maxHp: 100, block: 0, poison: 0, burn: 0, burnTurns: 0, frostTurns: 0, rage: 0, combo: 0, healCut: false },
    enemySummons: [], summons: []
  }, over || {});
}
const run = (code) => vm.runInNewContext(code, ctx);
const out = {};

// 1. Яд: сгорание половиной (ceil), 1 -> 0.
reset();
run('state.boss.poison = 100');
out.poisonSeq = [];
for (let i = 0; i < 7; i++) { run('dotPoisonTick(state.boss)'); out.poisonSeq.push(run('state.boss.poison')); }
out.poisonDamage = run('state.totalDamage');

// 2. Яд бьёт сквозь щит: щит цел, HP тает.
reset();
run('state.boss.block = 50; state.boss.poison = 10');
out.poisonPierceDmg = run('dotPoisonTick(state.boss)');
out.poisonPierceBlock = run('state.boss.block');

// 3. Ожог: не стакается (max), длительность от большего, выжигает щит.
reset();
run('applyBurn(state.boss, 10)');
out.burn10 = run('[state.boss.burn, state.boss.burnTurns]');
run('applyBurn(state.boss, 6)');
out.burnAfter6 = run('[state.boss.burn, state.boss.burnTurns]');
run('applyBurn(state.boss, 15)');
out.burnAfter15 = run('[state.boss.burn, state.boss.burnTurns]');
run('state.boss.block = 100; state.boss.hp = 1000');
out.burnTickDmg = run('dotBurnTick(state.boss)');
out.burnTickState = run('[state.boss.block, state.boss.hp, state.boss.burnTurns]');
out.burnTicksLeft = [];
for (let i = 0; i < 5; i++) { run('dotBurnTick(state.boss)'); out.burnTicksLeft.push(run('state.boss.burnTurns')); }
out.burnCleared = run('[state.boss.burn, state.boss.block, state.boss.hp]');

// 4. Мороз: -50% хил и Слабость -25%.
reset();
run('state.boss.hp = 100; state.boss.max_hp = 1000; state.boss.frostTurns = 1');
run('healBossHp(state.boss, 20)');
out.frostBossHeal = run('state.boss.hp');
run('state.hero.hp = 50; state.hero.frostTurns = 1');
run('healHero(20)');
out.frostHeroHeal = run('state.hero.hp');
reset();
run('state.boss.frostTurns = 1');
out.frostBossWeak = run('dealDamageToHero(20)');
reset();
run('state.hero.frostTurns = 1');
out.frostHeroWeak = run('dealDamageToBoss(40, { pierce: true, canCrit: false })');

// 5. Молния: АоЕ по суммонам + 1 ур. за каждую ед. щита, щит цел.
reset();
run('state.boss.block = 200; state.boss.hp = 1000');
run("state.enemySummons = [" +
    "{ id: 's1', name: 'S1', atk: 1, hp: 30, max_hp: 30 }," +
    "{ id: 's2', name: 'S2', atk: 1, hp: 5, max_hp: 5 }]");
out.lightningDealt = run('applyLightning(10)');
out.lightningState = run('[state.boss.hp, state.boss.block, state.enemySummons.map(function (s) { return s.hp; })]');

// 6. Яд героя: сквозь щит, сгорает вдвое.
reset();
run('state.hero.block = 40; state.hero.poison = 8; state.hero.hp = 100');
out.heroPoisonDmg = run('dotPoisonTick(state.hero)');
out.heroPoisonState = run('[state.hero.block, state.hero.hp, state.hero.poison]');

// 7. Ожог героя выжигает его щит.
reset();
run('state.hero.block = 12; state.hero.hp = 100; applyBurn(state.hero, 20)');
out.heroBurnDmg = run('dotBurnTick(state.hero)');
out.heroBurnState = run('[state.hero.block, state.hero.hp, state.hero.burnTurns]');

process.stdout.write('DOT_RESULT:' + JSON.stringify(out) + '\n');
"""


def _run_harness():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is not installed")
    tmp = tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8")
    try:
        tmp.write(HARNESS)
        tmp.close()
        proc = subprocess.run(
            [node, tmp.name],
            cwd=str(BOT_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    payload = None
    for line in proc.stdout.splitlines():
        if line.startswith("DOT_RESULT:"):
            payload = json.loads(line[len("DOT_RESULT:"):])
    assert payload is not None, (
        f"harness produced no result\nstdout:\n{proc.stdout[-2000:]}\nstderr:\n{proc.stderr[-2000:]}"
    )
    return payload


@pytest.fixture(scope="module")
def dot():
    return _run_harness()


def test_poison_decays_by_half(dot):
    # 100 -> 50 -> 25 -> 13 -> 7 -> 4 -> 2 -> 0; тик 1 стака не наносится (стак сгорает в 0)
    assert dot["poisonSeq"] == [50, 25, 13, 7, 4, 2, 0], dot["poisonSeq"]
    assert dot["poisonDamage"] == 201, dot["poisonDamage"]  # 100+50+25+13+7+4+2


def test_poison_pierces_shield(dot):
    assert dot["poisonPierceDmg"] == 10
    assert dot["poisonPierceBlock"] == 50


def test_burn_keeps_max_and_burns_shield(dot):
    assert dot["burn10"] == [10, 4]
    assert dot["burnAfter6"] == [10, 4]      # слабый каст не снижает
    assert dot["burnAfter15"] == [15, 5]     # сильный — обновил длительность
    assert dot["burnTickDmg"] == 15
    # щит 100 -> 85, HP цел, длительность 5 -> 4
    assert dot["burnTickState"] == [85, 1000, 4]
    # 4 полных тика сжигают 60 щита, затем ожог гаснет
    assert dot["burnTicksLeft"] == [3, 2, 1, 0, 0]
    assert dot["burnCleared"] == [0, 25, 1000]


def test_frost_halves_heals_and_weakens(dot):
    assert dot["frostBossHeal"] == 110  # 100 + 20/2
    assert dot["frostHeroHeal"] == 60   # 50 + 20/2
    assert dot["frostBossWeak"] == 15   # 20 * 0.75
    assert dot["frostHeroWeak"] == 30   # 40 * 0.75


def test_lightning_aoe_and_shield_pierce(dot):
    assert dot["lightningDealt"] == 210           # 10 + 200 за щит
    assert dot["lightningState"][0] == 790         # 1000 - 10 - 200
    assert dot["lightningState"][1] == 200         # щит не потрачен
    assert dot["lightningState"][2] == [20]        # суммон 30->20, второй (5 HP) умер и снят


def test_hero_dots_follow_same_rules(dot):
    assert dot["heroPoisonDmg"] == 8
    assert dot["heroPoisonState"] == [40, 92, 4]   # щит цел
    assert dot["heroBurnDmg"] == 20
    assert dot["heroBurnState"] == [0, 92, 5]      # щит 12 сгорел, 8 в HP


def test_story_bosses_have_new_dots():
    import sys

    sys.path.insert(0, str(BOT_DIR))
    import game_data

    types = set()
    for boss in game_data.get_client_game_config()["bosses"]:
        for move in boss.get("moves", []):
            types.add(move.get("type"))
        for creep in boss.get("creeps", []):
            for move in creep.get("moves", []):
                types.add(move.get("type"))
    assert "frost" in types, "No frost move on story enemies"
    assert "lightning" in types, "No lightning move on story enemies"
