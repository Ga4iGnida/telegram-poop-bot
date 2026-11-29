"""Wave B2: карты Мороза/Молнии через playCard + хардмод-моды 3–10.

Раннер: реальный static/game/js/battle.js в Node VM с заглушками DOM/рейда.
Карта играется настоящим `playHandCard`, а не вручную собранными эффектами.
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

HARNESS = r"""
const fs = require('fs');
const vm = require('vm');

// Крит-рандом фиксирован (0.99 > любого шанса крита), иначе тесты флакают.
const MathStub = Object.assign(Object.create(Math), { random: () => 0.99 });
const ctx = { console, Math: MathStub, JSON, CARDS_JSON: __CARDS_JSON__,
  window: { GameSFX: { bossHit() {}, shield() {}, heal() {} } } };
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
  'var tutActive = false;',
  'function $(id){ return window.document.getElementById(id); }',
  'function spawnFloat(){} function playAnimeFX(){} function sfx(){} function logMsg(){}',
  'function triggerAnim(){} function shakeBoss(){} function shakeApp(){} function flashScreenOverlay(){}',
  'function maybeSpawnEnemyBark(){}',
  'function openSettingsModal(){} function closeSettingsModal(){} function syncSettingsUI(){} function startRaidRun(){} function saveCurrentDeckAsPreset(){} function cycleHandSort(){}',
  'function haptic(){ return false; }', // тильда вибрации: заглушка (используется applySynergyBonus)
  'function checkBattleOutcome(){ return false; }',
  'function escHtml(s){ return String(s == null ? "" : s); }',
  'function ico(){ return ""; }',
  'function applyBossDamageAndSync(b, dmg){ state.totalDamage = (state.totalDamage || 0) + dmg; b.hp = Math.max(0, b.hp - dmg); }',
  'function getBossMechVal(b, id){',
  '  if (!b) return null;',
  '  if (b.mechanic && b.mechanic.id === id) return b.mechanic.val === undefined ? true : b.mechanic.val;',
  '  if (Array.isArray(b.mechanics)) { const f = b.mechanics.find(function (m) { return m.id === id; }); if (f) return f.val === undefined ? true : f.val; }',
  '  return null;',
  '}',
  'CONFIG = { items: [], cards: {}, heroes: {}, summons: {}, synergies: [] };',
  'META = { talents: { computed_stats: {} } };'
].join('\n');
const battleSrc = fs.readFileSync('static/game/js/battle.js', 'utf8');
// Отрезаем хвост с DOM-wiring'ом (там нужны boot.js и живой document).
const cut = battleSrc.search(/^\$\("btn-help"\)/m);
vm.runInNewContext(prelude + '\n' + battleSrc.slice(0, cut > 0 ? cut : battleSrc.length), ctx);
// Внешние зависимости (deck.js/рейд/обучение) — заглушки, карта берётся из CARDS_JSON.
vm.runInNewContext([
  'CONFIG.cards = CARDS_JSON;',
  'getCardView = function (id) {',
  '  const c = CARDS_JSON[id];',
  '  const lv = c.levels[0];',
  '  return { id: c.id, name: c.name, displayName: c.name, cost: c.cost, cooldown: c.cooldown || 0,',
  '    rarity: c.rarity, type: c.type, stats: lv };',
  '};',
  'renderBattle = function () {};',
  'saveRunProgress = function () {};',
  'advanceTutorial = function () {};'
].join('\n'), ctx);

function reset(over) {
  ctx.state = Object.assign({
    mode: 'story', heroId: 'tanya', totalDamage: 0, battleTurn: 1,
    boss: { id: 'test_boss', name: 'B', hp: 10000, max_hp: 10000, block: 0, poison: 0, burn: 0, burnTurns: 0, frostTurns: 0, atkBonus: 0, phaseTurn: 0, vulnTurns: 0, evadeTurns: 0, stunned: false },
    hero: { hp: 100, maxHp: 100, block: 0, poison: 0, burn: 0, burnTurns: 0, frostTurns: 0, rage: 0, combo: 0, energy: 9, maxEnergy: 3, cardTax: 0, healCut: false },
    enemySummons: [], summons: [], hand: [], drawPile: [], discardPile: [],
    cardCooldowns: {}, costMods: {}, lockedCardIdx: -1
  }, over || {});
}
const run = (code) => vm.runInNewContext(code, ctx);
const play = (cardId) => { run('state.hand = ["' + cardId + '"]'); run('playHandCard(0)'); };
const out = {};

// 1. Карта с frost — настоящий Мороз на враге.
reset();
play('frost_kolotun');
out.frostCard = run('[state.boss.hp, state.boss.frostTurns]');

// 2. frost + хардмод-аура (мод 8): Мороз на 1 ход меньше.
reset();
run("state.boss.mechanics = [{ id: 'hm_dot_shrug', val: 0.25 }]");
play('frost_kolotun');
out.frostCardShrug = run('[state.boss.hp, state.boss.frostTurns]');

// 3. Карта с lightning — АоЕ по суммонам + пробой по щиту, щит цел.
reset();
run('state.boss.block = 200; state.boss.hp = 1000');
run("state.enemySummons = [{ id: 's1', name: 'S1', atk: 1, hp: 30, max_hp: 30 }, { id: 's2', name: 'S2', atk: 1, hp: 5, max_hp: 5 }]");
play('lightning_girlyanda');
out.lightningCard = run('[state.boss.hp, state.boss.block, state.enemySummons.map(function (s) { return s.hp; })]');

// 4. Касик: «если у врага щит — Ожог +2», щит читается ДО урона карты.
reset();
run('state.boss.block = 50; state.boss.hp = 1000');
play('kasik_ok_opta');
out.kasikShield = run('[state.boss.burn, state.boss.burnTurns, state.boss.hp]');
reset();
run('state.boss.hp = 1000');
play('kasik_ok_opta');
out.kasikNoShield = run('[state.boss.burn, state.boss.hp]');

// 5. Легенда Чумного Приговора: чистый ожог 14 + двойной тик, без яда.
reset();
run('state.boss.hp = 1000');
play('leg_chumnoy_prigovor');
out.chumnoy = run('[state.boss.burn, state.boss.poison, state.boss.hp]');

// 6. Ночная смена: 5 урона, Ожог 3, +2 щита.
reset();
run('state.boss.hp = 1000');
play('nochnaya_smena_12_chasov');
out.smena = run('[state.boss.hp, state.boss.burn, state.hero.block]');

// 7. hm_thorns: прямая атака по врагу ранит ГГ на 3.
reset();
run("state.boss.mechanics = [{ id: 'hm_thorns', val: 3 }]; state.boss.hp = 1000");
run('dealDamageToBoss(10, { pierce: true, canCrit: false })');
out.thorns = run('[state.boss.hp, state.hero.hp]');

// 8. hm_regen + hm_energy_drain + hm_enrage в конце хода врага.
reset();
run("state.boss.mechanics = [{ id: 'hm_regen', val: 4 }, { id: 'hm_energy_drain', val: 1 }, { id: 'hm_enrage', val: 0.3 }]");
run('state.boss.max_hp = 1000; state.boss.hp = 100; state.hero.energy = 4');
run('applyHardmodeEnemyTurnEnd(state.boss)');
out.enemyTurnEnd = run('[state.boss.block, state.hero.energy, state.boss.atkBonus]');

// 9. hm_enrage: у врага <20% HP — урон по ГГ +30%.
reset();
run("state.boss.mechanics = [{ id: 'hm_enrage', val: 0.3 }]");
run('state.boss.max_hp = 1000; state.boss.hp = 100');
out.enrageDmg = run('dealDamageToHero(20)');

// 10. hm_crit_resist: −10% к шансу крита.
reset();
out.critBase = run('getHeroCritChance(0.2)');
run("state.boss.mechanics = [{ id: 'hm_crit_resist', val: 0.1 }]");
out.critResist = run('getHeroCritChance(0.2)');

// 11. hm_summon: стартовый суммон-таунт.
reset();
run("state.boss.mechanics = [{ id: 'hm_summon', val: { atk: 3, hp: 10 } }]");
run('applyEnemyInitialMechanics(state.boss)');
out.startSummon = run('state.enemySummons.map(function (s) { return [s.name, s.atk, s.hp, !!summonTagVal(s, "taunt")]; })');
// повторный вызов не должен дублировать/усиливать суммона
run('applyEnemyInitialMechanics(state.boss)');
out.startSummonRepeat = run('state.enemySummons.map(function (s) { return [s.atk, s.hp]; })');

// 12. hm_dot_shrug: тики ДоТов по врагу −25%, округление вверх.
reset();
run("state.boss.mechanics = [{ id: 'hm_dot_shrug', val: 0.25 }]");
run('state.boss.poison = 10; state.boss.burn = 10; state.boss.burnTurns = 4; state.boss.hp = 1000');
out.shrugPoison = run('dotPoisonTick(state.boss)');
out.shrugBurn = run('dotBurnTick(state.boss)');

// 13. hm_punish_hand: 6+ карт в руке в конце хода ГГ.
reset();
run("state.boss.mechanics = [{ id: 'hm_punish_hand', val: 4 }]");
run("state.hand = ['a', 'b', 'c', 'd', 'e', 'f']; state.hero.hp = 100");
run('applyHardmodeHeroTurnEnd(state.boss)');
out.punishFull = run('state.hero.hp');
reset();
run("state.boss.mechanics = [{ id: 'hm_punish_hand', val: 4 }]");
run("state.hand = ['a', 'b', 'c', 'd', 'e']; state.hero.hp = 100");
run('applyHardmodeHeroTurnEnd(state.boss)');
out.punishShort = run('state.hero.hp');

// 14. hm_start_shield на старте боя.
reset();
run("state.boss.max_hp = 1000; state.boss.mechanics = [{ id: 'hm_start_shield', val: 0.12 }]");
run('applyEnemyInitialMechanics(state.boss)');
out.startShield = run('state.boss.block');

// 15. Синергия «Спизженный факт»: бонус урона не перекачивает АТК-таланты/крит повторно (direct:false).
reset();
run('state.boss.max_hp = 100000; state.boss.hp = 100000');
run('CONFIG.synergies = [{ a: "fact", b: "steal_plates", name: "Спизженный факт", bonus: { dmg_mult: 1.5, vuln: 2 } }]');
run('META.talents.computed_stats = { atk_pct: 9, synergy_dmg_pct: 1.0 }');
run('state.hero.energy = 9');
run('Math.random = function () { return 0.99; }'); // фиксируем: без критов и рандома
play('fact');
out.synBefore = run('state.totalDamage');
play('steal_plates');
out.synAfter = run('state.totalDamage');

// 16. Соня: уникальный «Пробив 60% Щита» — Щит ГГ держит только 40%.
reset();
run("state.boss.mechanics = [{ id: 'sonya_pierce_60', val: 0.6 }]");
run('state.hero.block = 100; state.hero.hp = 100');
run('Math.random = function () { return 0.99; }');
run('dealDamageToHero(30)');
out.pierce60 = run('[state.hero.block, state.hero.hp]');

// 16b. Старый p5_pierce_35 (другой ивент-босс) не сломан: щит держит 65%.
reset();
run("state.boss.mechanics = [{ id: 'p5_pierce_35', val: 0.35 }]");
run('state.hero.block = 100; state.hero.hp = 100');
run('dealDamageToHero(100)');
out.pierce35 = run('[state.hero.block, state.hero.hp]');

process.stdout.write('DOTCARD_RESULT:' + JSON.stringify(out) + '\n');
"""


def _cards_subset():
    from game_data.cards import CARDS

    wanted = [
        "frost_kolotun", "frost_balkon", "frost_holodilnik", "frost_dush", "moroz_v_lenske",
        "lightning_girlyanda", "lightning_probok", "lightning_fen",
        "lightning_perenapryazhenie", "lightning_chajnik",
        "kasik_ok_opta", "leg_chumnoy_prigovor", "nochnaya_smena_12_chasov",
        "fact", "steal_plates",
    ]
    return {
        cid: {
            "id": card["id"],
            "name": card["name"],
            "cost": card["cost"],
            "type": card["type"],
            "rarity": card.get("rarity"),
            "cooldown": card.get("cooldown", 0),
            "levels": card["levels"],
        }
        for cid, card in CARDS.items()
        if cid in wanted
    }


def _run_harness():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is not installed")
    src = HARNESS.replace("__CARDS_JSON__", json.dumps(_cards_subset(), ensure_ascii=False))
    tmp = tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8")
    try:
        tmp.write(src)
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
        if line.startswith("DOTCARD_RESULT:"):
            payload = json.loads(line[len("DOTCARD_RESULT:"):])
    assert payload is not None, (
        f"harness produced no result\nstdout:\n{proc.stdout[-2000:]}\nstderr:\n{proc.stderr[-2000:]}"
    )
    return payload


@pytest.fixture(scope="module")
def res():
    return _run_harness()


# --- Карты в бою ---

def test_frost_card_applies_frost(res):
    assert res["frostCard"] == [9992, 3], res["frostCard"]
    assert res["frostCardShrug"] == [9992, 2], res["frostCardShrug"]  # мод 8: −1 ход


def test_lightning_card_aoe_and_shield_pierce(res):
    hp, block, summons = res["lightningCard"]
    assert hp == 1000 - 4 - 200            # урон карты + пробой по щиту
    assert block == 200                    # щит не потрачен
    assert summons == [26, 1]              # суммоны получили 4


def test_kasik_burn_bonus_only_with_shield(res):
    assert res["kasikShield"] == [7, 3, 1000], res["kasikShield"]  # щит 50: 6 урона в щит, ожог 7
    assert res["kasikNoShield"] == [5, 994], res["kasikNoShield"]


def test_chumnoy_legend_is_pure_burn(res):
    burn, poison, hp = res["chumnoy"]
    assert burn == 14 and poison == 0
    assert hp == 1000 - 28, hp             # двойной тик ожога 14 x2


def test_nochnaya_smena_burn_and_block(res):
    assert res["smena"] == [995, 3, 2], res["smena"]


# --- Хардмод-моды 3–10 ---

def test_thorns_hurts_hero_on_direct_hit(res):
    assert res["thorns"] == [990, 97], res["thorns"]


def test_enemy_turn_end_mods(res):
    block, energy, atk = res["enemyTurnEnd"]
    assert block == 4, block               # hm_regen
    assert energy == 3, energy             # hm_energy_drain (было 4)
    assert atk == 1, atk                   # hm_enrage +1 АТК при <20% HP


def test_enrage_boosts_enemy_damage(res):
    assert res["enrageDmg"] == 26, res["enrageDmg"]  # 20 * 1.3


def test_crit_resist_lowers_chance(res):
    assert res["critBase"] == pytest.approx(0.28)
    assert res["critResist"] == pytest.approx(0.18)


def test_start_summon_once(res):
    assert res["startSummon"] == [["Шестёрка с района", 3, 10, True]], res["startSummon"]
    assert res["startSummonRepeat"] == [[3, 10]], res["startSummonRepeat"]


def test_dot_shrug_reduces_ticks(res):
    assert res["shrugPoison"] == 8, res["shrugPoison"]   # ceil(10 * 0.75)
    assert res["shrugBurn"] == 8, res["shrugBurn"]


def test_punish_full_hand(res):
    assert res["punishFull"] == 96, res["punishFull"]
    assert res["punishShort"] == 100, res["punishShort"]


def test_start_shield(res):
    assert res["startShield"] == 120, res["startShield"]


def test_synergy_bonus_not_double_dipped(res):
    # «Спизженный факт» (fact + steal_plates) при fat АТК-таланте: бонус синергии
    # не должен повторно умножать таланты/крит. Основной удар steal_plates:
    # round(9 * (1 + atk_pct 9)) = 90, комбо +5% → 95; бонус ≤ round(95 * 0.5 * 2) = 95.
    before, after = res["synBefore"], res["synAfter"]
    assert after - before <= 190, (before, after)


def test_sonya_pierce_60_shield_keep(res):
    # Уникальная механика Сони: пробивает 60% Щита → из 100 Щита работает 40.
    # Удар 30: блок съедает 30 (лимит 40), HP целы.
    assert res["pierce60"] == [70, 100], res["pierce60"]


def test_p5_pierce_35_other_boss_unbroken(res):
    # Пробив 35% (другой ивент-босс): удар 100 сквозь щит 100 → 65 в щит, 35 в HP.
    assert res["pierce35"] == [35, 65], res["pierce35"]


# --- Данные карт и модов ---

def test_new_cards_data():
    from game_data.cards import CARDS

    new_frost = ["frost_balkon", "frost_kolotun", "frost_holodilnik", "frost_dush"]
    new_lightning = ["lightning_girlyanda", "lightning_probok", "lightning_fen",
                     "lightning_perenapryazhenie", "lightning_chajnik"]
    for cid in new_frost + new_lightning:
        card = CARDS[cid]
        assert card["art"] == f"/game/assets/cards/card_{cid}.png"
    assert "dvoinik_spletnitsa" not in CARDS

    assert CARDS["frost_dush"]["levels"][0] == {"dmg": 6, "frost": 2}
    assert CARDS["frost_dush"]["levels"][1] == {"dmg": 12, "frost": 3}
    assert CARDS["frost_holodilnik"]["levels"][1] == {"block": 16, "frost": 2}
    assert CARDS["lightning_girlyanda"]["levels"][1]["dmg"] == 9
    assert all(c["levels"][0].get("lightning") for c in (CARDS[c] for c in new_lightning))

    kasik = CARDS["kasik_ok_opta"]["levels"][0]
    assert (kasik["dmg"], kasik["burn"], kasik["burn_bonus_if_shield"]) == (6, 5, 2)
    assert "poison" not in kasik
    chum = CARDS["leg_chumnoy_prigovor"]["levels"][0]
    assert (chum["burn"], chum["tick_dots"]) == (14, 2)
    assert "poison" not in chum
    assert CARDS["moroz_v_lenske"]["levels"][0]["frost"] == 2


def test_synergies_point_to_existing_cards():
    from game_data.cards import CARDS, SYNERGIES

    missing = [(s["a"], s["b"]) for s in SYNERGIES if s["a"] not in CARDS or s["b"] not in CARDS]
    assert not missing, missing


def test_hardmode_mod_list():
    from game_data import difficulty

    ids = [m["id"] for m in difficulty.TIER_MODIFIERS]
    assert ids == [
        "atk_growth", "hm_start_shield", "hm_thorns", "hm_regen", "hm_crit_resist",
        "hm_summon", "hm_punish_hand", "hm_dot_shrug", "hm_energy_drain", "hm_enrage",
    ]
    assert [m["tier"] for m in difficulty.TIER_MODIFIERS] == list(range(1, 11))
    assert all(m["status"] == "active" for m in difficulty.TIER_MODIFIERS)
    vals = {m["id"]: m["val"] for m in difficulty.TIER_MODIFIERS}
    assert vals["hm_thorns"] == 3
    assert vals["hm_regen"] == 4
    assert vals["hm_crit_resist"] == 0.10
    assert vals["hm_summon"] == {"atk": 3, "hp": 10}
    assert vals["hm_punish_hand"] == 4
    assert vals["hm_dot_shrug"] == 0.25
    assert vals["hm_energy_drain"] == 1
    assert vals["hm_enrage"] == 0.30
    assert len(difficulty.modifiers_for_tier(10)) == 10
