import asyncio
import json
import os
import py_compile
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

# Native sendfile stalls aiohttp static responses on some Windows hosts.
os.environ.setdefault("AIOHTTP_NOSENDFILE", "1")
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

BOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BOT_DIR))
os.chdir(BOT_DIR)
os.environ.setdefault("ADMIN_ID", "999000111")
os.environ.setdefault("ADMIN_USERNAME", "test_admin")

# 1. Python syntax
for fpath in (
    list((BOT_DIR / "game_data").glob("*.py"))
    + list((BOT_DIR / "db").glob("*.py"))
    + list((BOT_DIR / "routes").glob("*.py"))
    + [BOT_DIR / "database.py", BOT_DIR / "main.py"]
):
    py_compile.compile(str(fpath), doraise=True)
print("[1/6] PY_COMPILE OK")

import database
import game_data
import main as bot_main

# 2. Verify all image assets + fonts exist
cfg = game_data.get_client_game_config()
paths_to_check = [cfg["hero"]["avatar"], "/game/assets/bg_panelka.jpg", "/game/assets/card_back.jpg", "/game/fonts/fonts.css"]
for ally in cfg["allies"].values():
    paths_to_check.append(ally["avatar"])
    for sk in ally["skills"]:
        paths_to_check.append(sk["art"])
    if "ult" in ally:
        paths_to_check.append(ally["ult"]["art"])
for card in cfg["cards"].values():
    paths_to_check.append(card["art"])
for boss in cfg["bosses"]:
    paths_to_check.append(boss["avatar"])
    for cr in boss.get("creeps", []):
        paths_to_check.append(cr["avatar"])
for ln in cfg["story"]["prologue"]["lines"] + cfg["story"]["epilogue"]["lines"]:
    paths_to_check.append(ln["avatar"])
for sc in list(cfg["story"]["chapters"].values()) + list(cfg["story"]["creeps"].values()):
    for ln in sc["lines"]:
        paths_to_check.append(ln["avatar"])
for st in cfg["tutorial"]:
    for ic in st.get("icons", []):
        if "avatar" in ic:
            paths_to_check.append(ic["avatar"])

fonts_css = (BOT_DIR / "static" / "game" / "fonts" / "fonts.css").read_text(encoding="utf-8")
font_urls = re.findall(r"url\((/game/fonts/[^)]+)\)", fonts_css)
assert len(font_urls) >= 4, f"Expected local font files, got {font_urls}"
paths_to_check.extend(font_urls)

icon_names = ["energy", "hp", "shield", "sword", "poison", "rage", "poop", "trophy", "crown", "bonuses", "sound", "sound_off", "home", "next", "lock", "settings", "music"]
icon_urls = [f"/game/assets/icons/icon_{n}.png" for n in icon_names] + ["/game/assets/raid_bonuses_banner.jpg"]
paths_to_check.extend(icon_urls)

for p in sorted(set(paths_to_check)):
    rel = p.removeprefix("/game/")
    full = BOT_DIR / "static" / "game" / rel
    assert full.exists() and full.stat().st_size > 0, f"Missing or empty asset: {full}"
print(f"[2/6] ASSETS & FONTS OK ({len(set(paths_to_check))} files)")

# 3. Verify UTF-8 Cyrillic integrity, zero Beko leftover, and all 16 creep story inserts
for fpath in list((BOT_DIR / "game_data").glob("*.py")) + list((BOT_DIR / "static" / "game" / "js").glob("*.js")) + [BOT_DIR / "static" / "game" / "index.html", BOT_DIR / "static" / "game" / "game.js", BOT_DIR / "static" / "game" / "style.css"]:
    txt = fpath.read_text(encoding="utf-8")
    assert "\ufffd" not in txt, f"Replacement character found in {fpath}"
    low = txt.lower()
    for banned in ("беко", "beko", "конференц"):
        assert banned not in low, f"Leftover banned word '{banned}' found in {fpath}"
assert len(cfg["bosses"]) == 12
assert len(cfg["cards"]) == 68, f"Expected 68 cards, got {len(cfg['cards'])}"
leg_cards = [c for c in cfg["cards"].values() if c.get("rarity") == "legendary"]
assert len(leg_cards) == 10 and all(c.get("cooldown") == 5 for c in leg_cards), "Expected 10 legendary cards with 5-turn CD"
assert all(len(c["levels"]) == 10 for c in cfg["cards"].values()), "Every card must have 10 levels"
assert {c["type"] for c in cfg["cards"].values()} == {"attack", "defense", "toxic", "control", "tactic", "support", "summon"}
assert len(cfg.get("synergies", [])) >= 16
assert len(cfg.get("items", [])) == 10
assert [b["rating"] for b in cfg["bosses"]] == [1, 3, 4, 5, 8, 8, 9, 10, 10, 10, 10, 10]
all_creep_ids = []
for b in cfg["bosses"]:
    assert len(b.get("trait", "").strip()) > 10
    p2 = b.get("phase2")
    assert isinstance(p2, dict), f"Missing phase2 on boss {b['id']}"
    assert p2.get("title") and p2.get("desc") and p2.get("extra_move"), f"Incomplete phase2 on boss {b['id']}"
    assert any(m.get("block", 0) > 0 for m in b.get("moves", [])), f"Boss {b['id']} has zero shield moves!"
    assert len(b.get("creeps", [])) == 2
    for cr in b["creeps"]:
        all_creep_ids.append(cr["id"])
        assert len(cr.get("trait", "").strip()) > 10, f"Missing trait on creep {cr['id']}"
        assert isinstance(cr.get("mechanic"), dict) and cr["mechanic"].get("id") and cr["mechanic"].get("label"), f"Missing unique mechanic on creep {cr['id']}"
        assert cr["id"] in cfg["story"]["creeps"], f"Missing story insert for creep {cr['id']}"
        assert len(cfg["story"]["creeps"][cr["id"]]["lines"]) >= 2
assert len(all_creep_ids) == 24 and len(cfg["story"]["creeps"]) == 24
creep_mechs = {cr["mechanic"]["id"] for b in cfg["bosses"] for cr in b["creeps"]}
assert len(creep_mechs) >= 16, f"Expected the 16-mechanic creep catalog, got {len(creep_mechs)}"
raid_boss = cfg["raid_event"]["boss"]
assert raid_boss.get("antistun") is True, "Expected Sonya antistun=True"
phase_mechs = []
for ph in raid_boss["phases"]:
    mechs = ph.get("mechanics", [])
    assert len(mechs) >= 2, f"Expected 2+ mechanics in raid phase {ph.get('phase')}, got {len(mechs)}"
    assert len(ph.get("barks", [])) >= 3, f"Expected barks in raid phase {ph.get('phase')}"
    phase_mechs.extend(m["id"] for m in mechs)
assert len(set(phase_mechs)) == 13, f"Expected 13 distinct Sonya phase mechanics across 5 phases, got {len(set(phase_mechs))}"
assert all(len(k.get("barks", [])) >= 3 for k in cfg["raid_event"]["kents"]), "Expected barks on all Sonya kents"
assert cfg["raid_event"].get("story_order") == ["intro", "phase_1", "phase_2", "phase_3", "phase_4", "phase_5"]
for sk in ["intro", "phase_1", "phase_2", "phase_3", "phase_4", "phase_5", "epilogue"]:
    assert len(cfg["raid_event"]["story"][sk]["lines"]) >= 2, f"Missing raid story lines for {sk}"
print("[3/6] UTF-8, NO BEKO, 24 CREEPS & 15 RAID MECHANICS + STORY OK")

# 4. Verify JavaScript syntax & E2E logic if Node is available
node_check = subprocess.run(["where", "node"], capture_output=True, text=True)
if node_check.returncode == 0:
    for jsf in ["static/game/sfx.js", "static/game/game.js"] + [f"static/game/js/{m}" for m in ["state_vfx.js", "story_dossier.js", "deck.js", "raid.js", "battle.js", "events_hub.js", "profile_tree.js", "shop_cases.js", "boot.js"]]:
        r = subprocess.run(["node", "--check", str(BOT_DIR / jsf)], capture_output=True, text=True)
        assert r.returncode == 0, f"JS syntax error in {jsf}: {r.stderr}"
    # Run headless simulation of game.js DOM interactions in Node
    node_e2e = r"""
const fs = require('fs');
const assert = require('assert');
const vm = require('vm');
const html = fs.readFileSync('static/game/index.html', 'utf8');
const ids = [...html.matchAll(/id="([^"]+)"/g)].map(m => m[1]);
const initClasses = {};
for (const tag of html.matchAll(/<[^>]+id="([^"]+)"[^>]*>/g)) {
  const cm = tag[0].match(/class="([^"]+)"/);
  if (cm) initClasses[tag[1]] = cm[1].split(/\s+/).filter(Boolean);
}
const elements = {};
function makeEl(id) {
  return {
    id,
    classList: {
      _set: new Set(initClasses[id] || []),
      add(...c){ c.forEach(x=>this._set.add(x)); },
      remove(...c){ c.forEach(x=>this._set.delete(x)); },
      toggle(x, force){ const on = force !== undefined ? Boolean(force) : !this._set.has(x); if (on) this._set.add(x); else this._set.delete(x); return on; },
      contains(x){ return this._set.has(x); }
    },
    style: {},
    dataset: {},
    children: [],
    _innerHTML: '',
    set innerHTML(v){ this._innerHTML = v; this.children = []; },
    get innerHTML(){ return this._innerHTML; },
    textContent: '',
    disabled: false,
    src: '',
    value: '',
    offsetWidth: 100,
    getBoundingClientRect(){ return { left: 40, top: 320, width: 112, height: 146, bottom: 466, right: 152 }; },
    appendChild(c){ this.children.push(c); return c; },
    remove(){},
    querySelector: () => null,
    querySelectorAll: () => [],
    onclick: null
  };
}
ids.forEach(id => elements[id] = makeEl(id));
const listeners = {};
const timers = [];
const cfgJson = JSON.parse(fs.readFileSync(process.argv[2] || process.argv[1], 'utf8'));
const context = {
  console, setTimeout: (fn, ms) => { timers.push(ms); if (typeof fn === 'function') fn(); return 1; }, clearTimeout: () => {},
  setInterval: () => 1, clearInterval: () => {},
  URLSearchParams: class { get(){ return 'tok'; } },
  fetch: async (url) => {
    if (url.includes('/api/game/config')) return { json: async () => ({ ok: true, player: { user_id: 1, username: 'u', display_name: 'Руся', stats: null }, game: cfgJson, leaderboard: [] }) };
    if (url.includes('/api/game/score')) return { json: async () => ({ ok: true, stats: { best_score: 500, wins_count: 1 }, leaderboard: [] }) };
    return { json: async () => ({ ok: true, leaderboard: [] }) };
  },
  document: {
    getElementById: (id) => elements[id] || (elements[id] = makeEl(id)),
    createElement: (tag) => makeEl(tag),
    querySelectorAll: () => [],
    hidden: false,
    body: { classList: makeEl('body').classList },
    documentElement: { style: { _vars: {}, setProperty(k, v){ this._vars[k] = v; } } },
    addEventListener: () => {}
  },
  window: {
    location: { search: '?token=tok' },
    innerWidth: 360,
    innerHeight: 680,
    addEventListener: (ev, fn) => { listeners[ev] = fn; }
  }
};
context.window.document = context.document;
context.globalThis = context;
// Execute real sfx.js in Node VM first!
vm.runInNewContext(fs.readFileSync('static/game/sfx.js', 'utf8'), context);
assert.ok(context.window.GameSFX && typeof context.window.GameSFX.setMusicVolume === 'function');
assert.strictEqual(context.window.GameSFX.setSfxVolume(0.8), 0.8);
assert.strictEqual(context.window.GameSFX.setMusicVolume(0.6), 0.6);
['click','cardSelect','cardCancel','deal','hit','heavyHit','shield','heal','poison','debuff','energy','stun','ult','bossHit','bossBuff','endTurn','storyNext','win','lose','ally','allyUlt'].forEach(fn => context.window.GameSFX[fn]());
for (const mf of ['state_vfx.js', 'story_dossier.js', 'deck.js', 'raid.js', 'battle.js', 'events_hub.js', 'profile_tree.js', 'shop_cases.js', 'boot.js']) { vm.runInNewContext(fs.readFileSync('static/game/js/' + mf, 'utf8'), context); }
(async () => {
  await listeners['DOMContentLoaded']();
  // Stage 2: meta profile is absent in the mocked /config; inject it so Liza is Lv.5 (team ult unlocked).
  vm.runInNewContext(`META = {
    profile: { active_hero: 'tanya', active_allies: ['liza', 'rita'], unlocked_heroes: ['tanya'], story_cleared_tanya: true },
    allies: { liza: { level: 5 }, rita: { level: 2 } },
    talents: { computed_stats: {} }
  };`, context);
  assert.strictEqual(elements['dossier-list'].children.length, 12);
  // Stage 3 progressive disclosure: for a newbie with 0 wins (stats=null in the mock) only available chapters are rendered (prologue + first boss), not all 14.
  assert.strictEqual(elements['story-chronicle-list'].children.length, 2);

  // Settings modal: open, test font switch (Пиксельный / Обычный), font scale & screen scaling info
  elements['btn-settings'].onclick();
  assert.ok(!elements['modal-settings'].classList.contains('hidden'));
  assert.ok(elements['settings-screen-info'].textContent.includes('360x680'));
  elements['btn-font-normal'].onclick();
  assert.ok(context.document.body.classList.contains('font-normal'));
  assert.strictEqual(elements['val-font-mode'].textContent, 'Обычный');
  elements['btn-font-larger'].onclick();
  assert.strictEqual(elements['val-font-scale'].textContent, '105%');
  assert.strictEqual(context.document.documentElement.style._vars['--ui-font-scale'], '1.05');
  elements['set-music-vol'].oninput({ target: { value: '30' } });
  assert.strictEqual(elements['val-music-vol'].textContent, '30%');
  elements['btn-reset-settings'].onclick();
  assert.ok(!context.document.body.classList.contains('font-normal'));
  assert.strictEqual(elements['val-font-scale'].textContent, '100%');
  elements['btn-close-settings-done'].onclick();
  assert.ok(elements['modal-settings'].classList.contains('hidden'));

  // Check story screen from menu («НАЧАТЬ ЗАБЕГ» открывает хронику с хардмод-пикером)
  elements['btn-start-run'].onclick();
  assert.ok(elements['screen-story'].classList.contains('active'));
  elements['btn-home'].onclick();
  assert.ok(elements['screen-menu'].classList.contains('active'));

  // Check Deck Builder button opens screen-deckbuilder with all 68 cards
  vm.runInNewContext(`META.cards = Object.fromEntries(Object.keys(CONFIG.cards).map((id) => [id, 1]));`, context);
  elements['btn-deckbuilder'].onclick();
  assert.ok(elements['screen-deckbuilder'].classList.contains('active'));
  assert.strictEqual(elements['deckbuilder-list'].children.length, 68);
  elements['btn-home'].onclick();
  assert.ok(elements['screen-menu'].classList.contains('active'));

  // 1) Click PLAY ("btn-start-run"): story screen + hardmode picker, then «В БОЙ» starts the run
  elements['btn-start-run'].onclick();
  assert.ok(elements['screen-story'].classList.contains('active'));
  elements['btn-hardmode-start'].onclick();
  assert.ok(elements['screen-battle'].classList.contains('active'));
  assert.ok(!elements['modal-story'].classList.contains('hidden'));
  assert.strictEqual(elements['story-speaker-name'].textContent, 'Таня');
  elements['btn-story-next'].onclick();
  assert.strictEqual(elements['story-speaker-name'].textContent, 'Лиза');
  elements['btn-story-skip'].onclick();
  assert.ok(elements['modal-story'].classList.contains('hidden'));

  // 2) Live interactive tutorial with coach marks ("tut-coach" + "tut-pointer") starts on Stage 1 (Vanya)
  assert.ok(!elements['tut-coach'].classList.contains('hidden'));
  assert.ok(elements['tut-title'].textContent.includes('ВЫБЕРИ КАРТУ'));
  assert.ok(!elements['tut-pointer'].classList.contains('hidden'));
  assert.strictEqual(elements['hand-cards'].children.length, 4);

  // Step 1 -> click an affordable card in hand -> auto-advances to Step 2 ("play_card")
  for (let i = 0; i < elements['hand-cards'].children.length; i++) {
    elements['hand-cards'].children[i].onclick();
    if (!elements['btn-play-selected'].disabled) break;
  }
  assert.ok(elements['tut-title'].textContent.includes('ПРИМЕНИ КАРТУ'));

  // Step 2 -> click PLAY card -> auto-advances to Step 3 ("boss_intent"), spawns anime pixel VFX!
  elements['btn-play-selected'].onclick();
  assert.ok(elements['tut-title'].textContent.includes('НАМЕРЕНИЕ'));
  assert.ok(!elements['btn-tut-next'].classList.contains('hidden'));
  assert.ok(elements['hero-portrait-box'].classList.contains('anime-hero-dash') || timers.includes(760) || timers.includes(920) || timers.includes(1160) || timers.includes(1200), 'Expected anime pixel combat VFX');

  // Step 3 -> click Next -> Step 4 ("end_turn")
  elements['btn-tut-next'].onclick();
  assert.ok(elements['tut-title'].textContent.includes('ПЕРЕДАЙ ХОД'));

  // Step 4 -> End Turn -> Turn 2 begins, Allies ready, auto-advances to Step 5 ("call_ally")
  await elements['btn-end-turn'].onclick();
  assert.ok(elements['tut-title'].textContent.includes('ЛИЗА И РИТА'));

  // Step 5 -> Call Liza -> cut-in plays for 1900ms -> auto-advances to Step 6 ("rage_ult")
  elements['btn-ally-liza'].onclick();
  assert.ok(!elements['modal-ally'].classList.contains('hidden'));
  elements['modal-ally-skills'].children[0].onclick();
  assert.ok(timers.includes(3800), 'Expected 3800ms ally cut-in timer');
  assert.ok(elements['tut-title'].textContent.includes('УЛЬТА И ПРОКАЧКА'));

  // Step 6 -> Finish tutorial
  elements['btn-tut-next'].onclick();
  assert.ok(elements['tut-coach'].classList.contains('hidden'));
  assert.ok(elements['tut-pointer'].classList.contains('hidden'));

  // Clicking Ult while rage < 100 must show Ult description preview without firing Ult
  assert.ok(!elements['btn-ult'].disabled);
  elements['btn-ult'].onclick();
  assert.ok(!elements['card-preview'].classList.contains('hidden'));
  assert.ok(elements['preview-title'].innerHTML.includes('БИЙСКИЙ РАЗНОС'));
  assert.ok(elements['preview-desc'].textContent.includes('54'));
  assert.ok(elements['btn-play-selected'].disabled);
  elements['btn-cancel-selected'].onclick();
  assert.ok(elements['card-preview'].classList.contains('hidden'));

  // Stage 2: unique hero cards resolve through the data-driven default branch
  vm.runInNewContext('state.hero.energy = 10; state.hand[0] = "u_tanya_chair"; renderBattle();', context);
  const bossHpBeforeUnique = vm.runInNewContext('state.boss.hp', context);
  elements['hand-cards'].children[0].onclick();
  elements['btn-play-selected'].onclick();
  const bossHpAfterUnique = vm.runInNewContext('state.boss.hp', context);
  assert.ok(bossHpAfterUnique < bossHpBeforeUnique, 'Expected unique card u_tanya_chair to deal damage');
  vm.runInNewContext(`state.boss.hp = ${bossHpBeforeUnique}; renderBattle();`, context);

  // Stage 2 self-check: passives and Ruslan's second legendary slot (RNG forced, state restored)
  const stage2 = vm.runInNewContext(`(() => {
    const out = {};
    const saved = {
      hid: state.heroId, rage: state.hero.rage, block: state.hero.block,
      bossHp: state.boss.hp, poison: state.boss.poison, vuln: state.boss.vulnTurns,
      rand: Math.random, hero: META.profile.active_hero
    };
    state.boss.hp = 100000; state.boss.block = 0; state.boss.poison = 0; state.boss.vulnTurns = 0;
    state.heroId = 'tanya'; state.hero.rage = 0;
    Math.random = () => 0.01;
    dealDamageToBoss(1, { canCrit: true });
    out.tanyaRage = state.hero.rage;
    state.heroId = 'liza';
    applyBossPoison(3);
    out.lizaPoison = state.boss.poison;
    state.heroId = 'artem'; state.hero.block = 0; state.boss.hp = 100;
    Math.random = () => 0.1;
    let applied = false;
    tryArtemCounter(() => { applied = true; });
    out.artemBlock = state.hero.block;
    out.artemCounterDmg = 100 - state.boss.hp;
    out.artemDebuffApplied = applied;
    Math.random = saved.rand;
    const ten = Object.keys(CONFIG.cards).filter((id) => CONFIG.cards[id].rarity !== 'legendary').slice(0, 10);
    META.profile.active_hero = 'ruslan';
    const two = normalizeCustomDeck({ cards: ten, legendary: 'leg_biysk_queen', extraLegendary: 'leg_vhs_glitch' });
    META.profile.active_hero = 'tanya';
    const one = normalizeCustomDeck({ cards: ten, legendary: 'leg_biysk_queen', extraLegendary: 'leg_vhs_glitch' });
    META.profile.active_hero = saved.hero;
    out.twoLegs = [two.legendary, two.extraLegendary];
    out.oneExtra = one.extraLegendary;
    state.heroId = saved.hid; state.hero.rage = saved.rage; state.hero.block = saved.block;
    state.boss.hp = saved.bossHp; state.boss.poison = saved.poison; state.boss.vulnTurns = saved.vuln;
    return out;
  })()`, context);
  assert.strictEqual(stage2.tanyaRage, 6, 'Tanya crit must grant +6 rage');
  assert.strictEqual(stage2.lizaPoison, 5, 'Liza poison application must add +2 stacks');
  assert.strictEqual(stage2.artemBlock, 6, 'Artem conversion must grant +6 block');
  assert.strictEqual(stage2.artemCounterDmg, 4, 'Artem conversion must counter for 4');
  assert.strictEqual(stage2.artemDebuffApplied, false, 'Artem conversion must cancel the debuff');
  assert.strictEqual(stage2.twoLegs.slice().sort().join(','), 'leg_biysk_queen,leg_vhs_glitch');
  assert.strictEqual(stage2.oneExtra, null, 'Non-Ruslan hero must drop the second legendary');

  // Stage 3: pair synergy + summon core + boss summons + talent/cost hooks
  const stage3 = vm.runInNewContext(`(() => {
    const out = {};
    const saved = {
      summons: state.summons, enemySummons: state.enemySummons || [],
      block: state.hero.block, hp: state.hero.hp, bossHp: state.boss.hp,
      bossBlock: state.boss.block, bossVuln: state.boss.vulnTurns, bossPoison: state.boss.poison,
      costMods: state.costMods || {}, stats: (META.talents && META.talents.computed_stats) || {},
      combo: state.hero.combo, berserk: state.hero.berserkReady
    };
    out.synPair = !!getSynergyPair('fact', 'steal_plates');
    state.summons = []; state.hero.block = 0;
    applySynergyBonus({ block: 5 });
    out.synBlock = state.hero.block;
    spawnSummon({ id: 'tmp_sum', name: 'T', atk: 3, hp: 5, tags: [] });
    spawnSummon({ id: 'tmp_sum', name: 'T', atk: 3, hp: 5, tags: [] });
    out.summonCopy = state.summons[0].atk + '/' + state.summons[0].hp;

    state.enemySummons = [];
    spawnEnemySummon({ id: 'tmp_enemy', name: 'E', atk: 3, hp: 5, tags: ['taunt'] });
    spawnEnemySummon({ id: 'tmp_enemy', name: 'E', atk: 3, hp: 5, tags: ['taunt'] });
    out.enemyCopy = state.enemySummons[0].atk + '/' + state.enemySummons[0].hp;
    state.boss.hp = 1000; state.boss.block = 0;
    out.tauntRedirect = dealDamageToBoss(10, { direct: true });
    out.bossHpAfterTaunt = state.boss.hp;
    state.enemySummons = [];
    state.hero.block = 0; state.hero.hp = 100;
    state.hero.evadeTurns = 0;
    state.hero.vulnerableTurns = 0;
    state.boss.atkBonus = 0; state.boss.tempAtkBonus = 0; state.boss.penalty = 0;
    state.boss.weakTurns = 0; state.boss.frostTurns = 0;
    // Deteministic hit: kill evade talent and debuff leftovers from earlier stages
    META.talents.computed_stats = { atk_pct: 0, evade_chance: 0 };
    spawnEnemySummon({ id: 'tmp_hitter', name: 'H', atk: 4, hp: 5, tags: [] });
    attackWithEnemySummons();
    out.heroAfterEnemyHit = state.hero.hp;

    META.talents.computed_stats = { atk_pct: 0.5 };
    state.boss.hp = 1000; state.boss.block = 0; state.boss.vulnTurns = 0; state.boss.poison = 0;
    state.hero.combo = 0; state.hero.berserkReady = false;
    dealDamageToBoss(10, { direct: true, canCrit: false });
    out.talentDmg = 1000 - state.boss.hp;

    state.costMods = { chair_pgvgv: 1 };
    out.discount = getCardCost(CONFIG.cards.chair_pgvgv) === Math.max(0, CONFIG.cards.chair_pgvgv.cost - 1);

    state.summons = saved.summons; state.enemySummons = saved.enemySummons;
    state.hero.block = saved.block; state.hero.hp = saved.hp;
    state.boss.hp = saved.bossHp; state.boss.block = saved.bossBlock;
    state.boss.vulnTurns = saved.bossVuln; state.boss.poison = saved.bossPoison;
    state.costMods = saved.costMods; META.talents.computed_stats = saved.stats;
    state.hero.combo = saved.combo; state.hero.berserkReady = saved.berserk;
    renderSummons();
    return out;
  })()`, context);
  assert.strictEqual(stage3.synPair, true, 'fact + steal_plates synergy must exist');
  assert.strictEqual(stage3.synBlock, 5, 'Synergy block bonus must apply');
  assert.strictEqual(stage3.summonCopy, '6/10', 'Same-name summon must upgrade the existing copy');
  assert.strictEqual(stage3.enemyCopy, '6/10', 'Same-name boss summon must upgrade the existing copy');
  assert.strictEqual(stage3.tauntRedirect, 0, 'Direct hit must be soaked by taunt');
  assert.strictEqual(stage3.bossHpAfterTaunt, 1000, 'Taunt must prevent boss damage');
  assert.strictEqual(stage3.heroAfterEnemyHit, 96, 'Boss summon must auto-hit the hero');
  assert.strictEqual(stage3.talentDmg, 15, 'Talent atk_pct must scale direct damage');
  assert.strictEqual(stage3.discount, true, 'u_ruslan_exam cost mod must discount the card');

  // Stage 3b: ascendancy stat hooks (fines, cost discount, poison tick, stun dmg, crit heal)
  const stage3b = vm.runInNewContext(`(() => {
    const out = {};
    const saved = {
      stats: (META.talents && META.talents.computed_stats) || {},
      penalty: state.boss.penalty || 0, bossHp: state.boss.hp, bossBlock: state.boss.block,
      bossPoison: state.boss.poison, stunned: state.boss.stunned, vuln: state.boss.vulnTurns,
      combo: state.hero.combo, berserk: state.hero.berserkReady, heroHp: state.hero.hp,
      heroMax: state.hero.maxHp, heroBlock: state.hero.block, hid: state.heroId,
      discount: state.cost2DiscountUsed, syn: state.synergiesTriggered || 0, tax: state.hero.cardTax || 0,
      rand: Math.random
    };
    state.boss.hp = 100000; state.boss.block = 0; state.boss.poison = 0; state.boss.vulnTurns = 0;
    state.boss.stunned = false; state.hero.combo = 0; state.hero.berserkReady = false;

    META.talents.computed_stats = { bonus_fine: 2 };
    state.boss.penalty = 0; state.heroId = 'ruslan';
    tryArtemCounter(() => {});
    out.fineCounter = state.boss.penalty;
    applySynergyBonus({ penalty: 3 });
    out.fineSynergy = state.boss.penalty;

    META.talents.computed_stats = { cost2_discount: 1 };
    state.cost2DiscountUsed = false; state.hero.cardTax = 0;
    out.costFirst = getCardCost({ id: '__probe', cost: 2 });
    state.cost2DiscountUsed = true;
    out.costSecond = getCardCost({ id: '__probe', cost: 2 });

    META.talents.computed_stats = { poison_instant_tick: 0.5 };
    state.heroId = 'tanya'; state.boss.poison = 0; state.boss.hp = 1000;
    applyBossPoison(10);
    out.instantDmg = 1000 - state.boss.hp;
    out.poisonStacks = state.boss.poison;

    META.talents.computed_stats = { stunned_bonus_dmg: 0.3 };
    state.boss.hp = 1000; state.boss.poison = 0; state.boss.stunned = true;
    dealDamageToBoss(10, { direct: true, canCrit: false });
    out.stunDmg = 1000 - state.boss.hp;

    META.talents.computed_stats = { crit_heal: 5 };
    state.boss.stunned = false; state.boss.hp = 1000;
    state.hero.hp = 50; state.hero.maxHp = 100; Math.random = () => 0;
    dealDamageToBoss(10, { direct: true, canCrit: true });
    out.critHeal = state.hero.hp;

    Math.random = saved.rand;
    META.talents.computed_stats = saved.stats;
    state.boss.penalty = saved.penalty; state.boss.hp = saved.bossHp; state.boss.block = saved.bossBlock;
    state.boss.poison = saved.bossPoison; state.boss.stunned = saved.stunned; state.boss.vulnTurns = saved.vuln;
    state.hero.combo = saved.combo; state.hero.berserkReady = saved.berserk;
    state.hero.hp = saved.heroHp; state.hero.maxHp = saved.heroMax; state.hero.block = saved.heroBlock;
    state.hero.cardTax = saved.tax; state.heroId = saved.hid;
    state.cost2DiscountUsed = saved.discount; state.synergiesTriggered = saved.syn;
    return out;
  })()`, context);
  assert.strictEqual(stage3b.fineCounter, 5, 'bonus_fine must add +2 to the Ruslan counter fine');
  assert.strictEqual(stage3b.fineSynergy, 10, 'bonus_fine must add +2 to a synergy fine');
  assert.strictEqual(stage3b.costFirst, 1, 'cost2_discount must cheapen the first 2+ cost card');
  assert.strictEqual(stage3b.costSecond, 2, 'cost2_discount must apply only once per turn');
  assert.strictEqual(stage3b.instantDmg, 5, 'poison_instant_tick must tick 50% on application');
  assert.strictEqual(stage3b.poisonStacks, 10, 'poison_instant_tick must still add the stacks');
  assert.strictEqual(stage3b.stunDmg, 13, 'stunned_bonus_dmg must boost damage on a stunned boss');
  assert.strictEqual(stage3b.critHeal, 55, 'crit_heal must heal on crit');

  // Stage 3c: every3_energy on a real endTurn (whole turn state snapshotted & restored)
  const every3 = await vm.runInNewContext(`(async () => {
    const snap = {
      turn: state.battleTurn, energy: state.hero.energy, hp: state.hero.hp, block: state.hero.block,
      bossHp: state.boss.hp, hand: state.hand.slice(), draw: state.drawPile.slice(), disc: state.discardPile.slice(),
      moveIdx: state.boss.moveIndex, nextMove: state.boss.nextMove, stunned: state.boss.stunned,
      locked: state.lockedCardIdx, cooldowns: JSON.parse(JSON.stringify(state.cardCooldowns || {})),
      stats: (META.talents && META.talents.computed_stats) || {}, discount: state.cost2DiscountUsed,
      penaltyNext: state.hero.energyPenaltyNext, bonusNext: state.hero.bonusEnergyNext
    };
    META.talents.computed_stats = { every3_energy: 1 };
    state.battleTurn = 2;
    state.boss.hp = 100000; state.boss.stunned = true;
    state.hero.energyPenaltyNext = 0; state.hero.bonusEnergyNext = 0;
    state.hero.poison = 0; state.hero.burn = 0; state.hero.hp = Math.max(1, state.hero.hp);
    state.cost2DiscountUsed = true;
    state.busy = false;
    await endTurn();
    const out = { energy: state.hero.energy - state.hero.maxEnergy, discountReset: state.cost2DiscountUsed };
    state.battleTurn = snap.turn; state.hero.energy = snap.energy; state.hero.hp = snap.hp; state.hero.block = snap.block;
    state.boss.hp = snap.bossHp; state.hand = snap.hand; state.drawPile = snap.draw; state.discardPile = snap.disc;
    state.boss.moveIndex = snap.moveIdx; state.boss.nextMove = snap.nextMove; state.boss.stunned = snap.stunned;
    state.lockedCardIdx = snap.locked; state.cardCooldowns = snap.cooldowns;
    META.talents.computed_stats = snap.stats;
    state.cost2DiscountUsed = snap.discount;
    state.hero.energyPenaltyNext = snap.penaltyNext; state.hero.bonusEnergyNext = snap.bonusNext;
    return out;
  })()`, context);
  assert.strictEqual(every3.energy, 1, 'every3_energy must add +1 on the 3rd turn');
  assert.strictEqual(every3.discountReset, false, 'cost2_discount flag must reset next turn');

  // Clicking on enemy portrait opens inspect modal with trait, mechanic & moves
  elements['boss-portrait-box'].onclick();
  assert.ok(!elements['modal-enemy'].classList.contains('hidden'));
  assert.ok(elements['enemy-modal-trait'].textContent.length > 10);
  assert.ok(elements['enemy-modal-moves'].children.length >= 2);
  assert.ok(elements['enemy-modal-moves'].children.some(c => (c.innerHTML || '').includes('ОСОБАЯ МЕХАНИКА')), 'Expected creep mechanic in modal');
  elements['btn-close-enemy'].onclick();
  assert.ok(elements['modal-enemy'].classList.contains('hidden'));
  assert.ok(elements['stat-dmg-mult'].textContent.includes('УРОН:'));
  assert.ok(elements['stat-crit-chance'].textContent.includes('КРИТ:'));
  assert.ok(elements['hero-synergies'].innerHTML.includes('ЯД') && elements['hero-synergies'].innerHTML.includes('АТК') && elements['hero-synergies'].innerHTML.includes('ЩИТ'));

  elements['btn-ally-rita'].onclick();
  elements['modal-ally-skills'].children[0].onclick();

  // Toggle help button in battle
  elements['btn-help'].onclick();
  assert.ok(!elements['tut-coach'].classList.contains('hidden'));
  elements['btn-help'].onclick();
  assert.ok(elements['tut-coach'].classList.contains('hidden'));

  // 1) Defeat Creep 1 (Душнила) → reward → STORY FORK (шаг 2: А элита / Б событие / В лагерь)
  for (let t = 0; t < 10 && !elements['screen-reward'].classList.contains('active'); t++) {
    for (let i = 0; i < elements['hand-cards'].children.length; i++) {
      elements['hand-cards'].children[i].onclick();
      if (!elements['btn-play-selected'].disabled) elements['btn-play-selected'].onclick();
      if (elements['screen-reward'].classList.contains('active')) break;
    }
    if (!elements['screen-reward'].classList.contains('active')) await elements['btn-end-turn'].onclick();
  }
  assert.ok(elements['screen-reward'].classList.contains('active'), 'Expected reward screen after Creep 1');
  assert.ok(elements['reward-stamp'].innerHTML.includes('ШЕСТЁРКА ВЫНЕСЕНА'));
  elements['reward-options'].children[0].onclick();
  assert.ok(elements['screen-battle'].classList.contains('active'));
  assert.ok(!elements['modal-fork'].classList.contains('hidden'), 'Expected fork modal on step 2');
  const forkBtns = elements['fork-options'].children;
  assert.deepStrictEqual(forkBtns.map((b) => b.dataset.fork), ['a', 'b', 'v'], 'Fork must offer А/Б/В');
  assert.ok(String(forkBtns[0].innerHTML).includes('Элитная бригада'));
  assert.ok(String(forkBtns[1].innerHTML).includes('Дым'));
  assert.ok(String(forkBtns[2].innerHTML).includes('Лагерь'));

  // Fork state must survive save/resume and reopen the right node
  const savedFork = vm.runInNewContext('SERVER_SAVED_RUN && SERVER_SAVED_RUN.fork', context);
  assert.ok(savedFork && savedFork.st === 0 && savedFork.done === false && savedFork.path === null, 'Fork must persist in the run save');
  vm.runInNewContext('state = null', context);
  await vm.runInNewContext('resumeSavedRun()', context);
  assert.ok(!elements['modal-fork'].classList.contains('hidden'), 'Resume must reopen the fork modal');
  assert.ok(elements['screen-battle'].classList.contains('active'));

  // 2) Path А: elite brigade with 1-2 summons, reward floor Rare+
  vm.runInNewContext('state.hero.hp = state.hero.maxHp;', context);
  elements['fork-options'].children.find((b) => b.dataset.fork === 'a').onclick();
  assert.ok(elements['boss-name'].textContent.includes('Бригада подъезда'), 'Path А must start the stage elite');
  assert.strictEqual(vm.runInNewContext('(state.enemySummons || []).length', context), 2, 'Elite must summon its squad');
  assert.ok(elements['stage-badge'].textContent.includes('ЭЛИТА'));
  for (let t = 0; t < 10 && !elements['screen-reward'].classList.contains('active'); t++) {
    for (let i = 0; i < elements['hand-cards'].children.length; i++) {
      elements['hand-cards'].children[i].onclick();
      if (!elements['btn-play-selected'].disabled) elements['btn-play-selected'].onclick();
      if (elements['screen-reward'].classList.contains('active')) break;
    }
    if (!elements['screen-reward'].classList.contains('active')) await elements['btn-end-turn'].onclick();
  }
  assert.ok(elements['screen-reward'].classList.contains('active'), 'Expected reward after the elite');
  assert.ok(elements['reward-stamp'].innerHTML.includes('ЭЛИТА'));
  const rarePlusNames = (cfgJson.items || []).filter((it) => ['rare', 'epic', 'legendary'].includes(it.rarity)).map((it) => it.name);
  const eliteItemBtns = elements['reward-options'].children.filter((b) => String(b.className || '').includes('item-choice'));
  assert.strictEqual(eliteItemBtns.length, 3, 'Elite must offer 3 relics');
  eliteItemBtns.forEach((b) => assert.ok(rarePlusNames.some((n) => String(b.innerHTML).includes(n)), 'Elite relics must be Rare+'));
  elements['reward-options'].children[0].onclick();
  assert.ok(elements['boss-name'].textContent.includes('Адвокат'), 'After the elite comes Creep 2');
  assert.ok(!elements['modal-story'].classList.contains('hidden'), 'Expected story modal for Creep 2!');
  assert.ok(elements['story-modal-title'].textContent.includes('Адвокат'));
  elements['btn-story-skip'].onclick();
  assert.ok(elements['modal-story'].classList.contains('hidden'));

  // 3) Path Б: event with 2-3 choices, consequence applied, then on to Creep 2
  vm.runInNewContext('state.waveIndex = 1; state.fork = null; openForkScreen();', context);
  elements['fork-options'].children.find((b) => b.dataset.fork === 'b').onclick();
  assert.ok(elements['fork-title'].textContent.length > 3, 'Event must render a title');
  assert.ok(elements['fork-desc'].textContent.length > 15, 'Event must render its story text');
  const evBtns = elements['fork-options'].children;
  assert.ok(evBtns.length >= 2 && evBtns.length <= 3, 'Event must offer 2-3 choices');
  assert.ok(vm.runInNewContext('state.fork.ev', context), 'Chosen event id must be stored');
  const evHpBefore = vm.runInNewContext('state.hero.hp', context);
  const evItemsBefore = vm.runInNewContext('(state.items || []).length', context);
  evBtns[0].onclick();
  assert.strictEqual(vm.runInNewContext('state.fork.done', context), true, 'Event choice must resolve the fork');
  const evChanged = vm.runInNewContext('state.hero.hp', context) !== evHpBefore
    || vm.runInNewContext('(state.items || []).length', context) !== evItemsBefore
    || vm.runInNewContext('(state.fork.tug || 0) + (state.fork.atk || 0)', context) > 0;
  assert.ok(evChanged, 'Event must apply its consequence');
  assert.ok(vm.runInNewContext('(state.fork.seen || []).length', context) >= 1, 'Used event must be remembered (no instant repeat)');
  assert.ok(elements['screen-battle'].classList.contains('active'));

  // 4) Path В: camp renders heal / deck-thin / ally-charge and heals 35%
  vm.runInNewContext('state.waveIndex = 1; state.fork = null; state.hero.hp = Math.max(1, state.hero.maxHp - 30); openForkScreen();', context);
  elements['fork-options'].children.find((b) => b.dataset.fork === 'v').onclick();
  const campBtns = elements['fork-options'].children;
  assert.deepStrictEqual(campBtns.map((b) => b.dataset.fork), ['heal', 'remove', 'ally'], 'Camp must offer 3 options');
  const campHpBefore = vm.runInNewContext('state.hero.hp', context);
  campBtns[0].onclick();
  assert.ok(vm.runInNewContext('state.hero.hp', context) > campHpBefore, 'Camp heal must add 35% HP');
  assert.strictEqual(vm.runInNewContext('state.waveIndex', context), 2, 'Camp leads to Creep 2');
  const campSave = vm.runInNewContext('SERVER_SAVED_RUN && SERVER_SAVED_RUN.fork', context);
  assert.ok(campSave && campSave.path === 'v' && campSave.done === true, 'Chosen fork path must persist in the run save');

  // 2) Defeat Creep 2 -> reward -> Stage 1 Boss (Ваня)
  for (let t = 0; t < 12 && !elements['screen-reward'].classList.contains('active'); t++) {
    for (let i = 0; i < elements['hand-cards'].children.length; i++) {
      elements['hand-cards'].children[i].onclick();
      if (!elements['btn-play-selected'].disabled) elements['btn-play-selected'].onclick();
      if (elements['screen-reward'].classList.contains('active')) break;
    }
    if (!elements['screen-reward'].classList.contains('active')) await elements['btn-end-turn'].onclick();
  }
  assert.ok(elements['screen-reward'].classList.contains('active'), 'Expected reward screen after Creep 2');
  elements['reward-options'].children[elements['reward-options'].children.length - 1].onclick();
  assert.ok(elements['boss-name'].textContent.includes('Ваня'));
  assert.ok(!elements['modal-story'].classList.contains('hidden'), 'Expected boss arrival story for Vanya!');
  assert.ok(elements['story-modal-title'].textContent.includes('Ваня'));
  elements['btn-story-skip'].onclick();

  // Inspect Boss Vanya modal -> verify Phase 2 section is displayed
  elements['boss-portrait-box'].onclick();
  assert.ok(elements['enemy-modal-moves'].children.some(c => (c.innerHTML || '').includes('ФАЗА 2')), 'Expected Phase 2 info in boss modal');
  elements['btn-close-enemy'].onclick();

  // 3) On Boss Vanya: test Liza 3/3 Ult trigger ("Снова дать Кириллу" -> Депрессия -25%) and Tanya 100% Rage Ult!
  // Keep this probe deterministic: random card crits/stuns can otherwise kill the boss or hero before 3 Liza uses.
  const lizaProbe = vm.runInNewContext(`(() => {
    const s = { heroHp: state.hero.hp, heroMax: state.hero.maxHp, bossHp: state.boss.hp, bossMax: state.boss.max_hp };
    state.hero.maxHp = 9999; state.hero.hp = 9999;
    state.boss.max_hp = 100000; state.boss.hp = 100000;
    return s;
  })()`, context);
  let lizaUltTriggered = false;
  let vanyaPhase2Seen = false;
  let comboSeen = false;
  for (let t = 0; t < 25; t++) {
    if (elements['btn-ally-rita'].disabled === false) {
      elements['btn-ally-rita'].onclick();
      elements['modal-ally-skills'].children[elements['modal-ally-skills'].children.length - 1].onclick();
    }
    if (elements['btn-ally-liza'].disabled === false) {
      elements['btn-ally-liza'].onclick();
      const firstChoice = elements['modal-ally-skills'].children[0];
      if (firstChoice && String(firstChoice.className || '').includes('ally-ult-choice')) {
        // 3/3 Ult unlocked! First option in modal is ally ult
        elements['modal-ally-skills'].children[0].onclick();
        lizaUltTriggered = true;
        assert.ok(vm.runInNewContext('state.hero.reviveCharge', context) === 1, 'Liza ult must arm the once-per-battle revive');
      } else {
        elements['modal-ally-skills'].children[0].onclick();
      }
    }
    if (elements['btn-ult'].classList.contains('ult-ready') && lizaUltTriggered) break;
    if (!elements['screen-reward'].classList.contains('active')) await elements['btn-end-turn'].onclick();
    if (elements['screen-reward'].classList.contains('active')) break;
  }
  assert.ok(lizaUltTriggered, 'Expected Liza 3/3 ult "Снова дать Кириллу" to unlock & trigger');
  vm.runInNewContext(`state.hero.hp = ${lizaProbe.heroHp}; state.hero.maxHp = ${lizaProbe.heroMax}; state.boss.hp = ${lizaProbe.bossHp}; state.boss.max_hp = ${lizaProbe.bossMax};`, context);
  if (!elements['screen-reward'].classList.contains('active')) {
    if (elements['btn-ult'].classList.contains('ult-ready')) {
      elements['btn-ult'].onclick();
      assert.ok(elements['ult-fx-desc'].textContent.includes('сквозь броню'));
      assert.ok(timers.includes(2300), 'Expected 2300ms Ult FX timer');
    }
    for (let t = 0; t < 15 && !elements['screen-reward'].classList.contains('active'); t++) {
      for (let i = 0; i < elements['hand-cards'].children.length; i++) {
        elements['hand-cards'].children[i].onclick();
        if (!elements['btn-play-selected'].disabled) elements['btn-play-selected'].onclick();
        if (elements['hero-statuses'].innerHTML.includes('Комбо x')) comboSeen = true;
        if (elements['boss-statuses'].innerHTML.includes('ФАЗА 2')) vanyaPhase2Seen = true;
        if (elements['screen-reward'].classList.contains('active')) break;
      }
      if (!elements['screen-reward'].classList.contains('active')) await elements['btn-end-turn'].onclick();
      if (elements['boss-statuses'].innerHTML.includes('ФАЗА 2')) vanyaPhase2Seen = true;
    }
  }
  assert.ok(comboSeen || elements['screen-reward'].classList.contains('active'), 'Expected Combo counter when chaining cards');
  assert.ok(vanyaPhase2Seen || elements['screen-reward'].classList.contains('active'), 'Expected Boss Phase 2 or boss kill');
  assert.ok(elements['screen-reward'].classList.contains('active'), 'Expected reward screen after defeating Vanya');
  elements['reward-options'].children[0].onclick();
  assert.ok(elements['screen-battle'].classList.contains('active'));
  assert.ok(elements['boss-name'].textContent.includes('Сквозняк'));
  assert.ok(!elements['modal-story'].classList.contains('hidden'), 'Expected story dialogue for Stage 2 Creep 1 after defeating Boss 1!');
  assert.ok(elements['story-modal-title'].textContent.includes('Сквозняк'));
  elements['btn-story-skip'].onclick();
  // Stage 3: chapter 8 is not rendered for a newbie (0 wins).
  // const stage8Chronicle = elements['story-chronicle-list'].children[8].innerHTML;
  // assert.ok(stage8Chronicle && stage8Chronicle.includes('chapter'));

  // АКТ II: этап 8 открывает любого ГГ, этапы 9-12 с развилками, финал 2+2
  const act2Hero = vm.runInNewContext(`(() => {
    const saved = META.profile.story_cleared_tanya;
    META.profile.active_hero = 'liza';
    META.profile.story_cleared_tanya = false;
    const locked = getActiveHeroId('story');
    META.profile.story_cleared_tanya = true;
    const open = getActiveHeroId('story');
    META.profile.story_cleared_tanya = saved;
    META.profile.active_hero = 'tanya';
    return { locked, open };
  })()`, context);
  assert.strictEqual(act2Hero.locked, 'tanya', 'Act II must stay locked for other heroes before stage 8');
  assert.strictEqual(act2Hero.open, 'liza', 'Stage 8 clear must unlock any bought hero');
  const act2 = vm.runInNewContext(`(() => {
    const out = { bosses: CONFIG.bosses.length };
    startEncounter(8, 0);
    out.creep9 = state.boss.id;
    startEncounter(8, 1, getForkElite(8));
    out.elite9 = state.boss.name + '|' + (state.enemySummons || []).length;
    startEncounter(9, 0);
    out.creep10 = state.boss.id;
    startEncounter(11, 3);
    out.final = state.boss.id + '|' + (state.boss.startSummons || []).length + '|' + ((state.boss.phase2Cfg && state.boss.phase2Cfg.summons) || []).length;
    return out;
  })()`, context);
  assert.strictEqual(act2.bosses, 12);
  assert.strictEqual(act2.creep9, 'creep_kidala_1', 'Stage 9 starts with its first creep');
  assert.strictEqual(act2.elite9, 'Долговая бригада|2', 'Stage 9 fork elite brings 2 summons');
  assert.strictEqual(act2.creep10, 'creep_alena_1', 'Stage 10 opens with Alena arc');
  assert.strictEqual(act2.final, 'pyatiletnyaya|2|2', 'Act II finale must use the 2+2 shadow system');
  const finaleP2 = vm.runInNewContext(`(() => {
    const b = state.boss;
    b.hp = Math.floor(b.max_hp * 0.49);
    maybeTriggerPhase2(b);
    return { n: (state.enemySummons || []).length, names: (state.enemySummons || []).map((s) => s.name).join(',') };
  })()`, context);
  assert.strictEqual(finaleP2.n, 2, 'Phase 2 must keep the 2-summon cap');
  assert.ok(finaleP2.names.includes('Тень Толи') && finaleP2.names.includes('Тень Никиты'), 'Phase 2 must summon its own 2 shadows');

  // БЕСКОНЕЧНЫЙ РОГАЛИК: круг из 5 узлов, торговец на талонах, костёр, мутатор, сейв/резюм
  vm.runInNewContext('startNewRun(false, "endless");', context);
  assert.strictEqual(vm.runInNewContext('state.mode', context), 'endless');
  assert.ok(!elements['modal-fork'].classList.contains('hidden'), 'Endless must open the branch choice');
  assert.strictEqual(elements['fork-options'].children.length, 3, 'Node must offer 3 branches');
  const e0 = vm.runInNewContext('({ cycle: state.endless.cycle, node: state.endless.node, wave: state.endlessWave, mutator: state.endless.mutator })', context);
  assert.strictEqual(e0.cycle, 1);
  assert.strictEqual(e0.node, 0);
  assert.strictEqual(e0.wave, 1);
  assert.strictEqual(e0.mutator, 'ice_kiosk');

  const savedEndless = vm.runInNewContext('SERVER_SAVED_RUN && SERVER_SAVED_RUN.endless', context);
  assert.ok(savedEndless && savedEndless.cycle === 1 && savedEndless.node === 0 && savedEndless.pending === 'branch', 'Endless state must persist in the run save');
  vm.runInNewContext('state = null', context);
  await vm.runInNewContext('resumeSavedRun()', context);
  assert.ok(!elements['modal-fork'].classList.contains('hidden'), 'Resume must reopen the branch choice');
  assert.strictEqual(vm.runInNewContext('state.endless.node', context), 0);

  // Торговец: покупка за талоны, мета-Тугрики не трогаются
  vm.runInNewContext('state.endless.tokens = 6; state.endless.offers = ["trader"]; openEndlessBranchScreen();', context);
  elements['fork-options'].children.find((b) => b.dataset.endless === 'trader').onclick();
  assert.ok(elements['fork-title'].textContent.includes('торговец'));
  const itemsBefore = vm.runInNewContext('(state.items || []).length', context);
  const buyRelic = elements['fork-options'].children.find((b) => b.dataset.buy === 'relic');
  assert.ok(buyRelic, 'Trader must stock the relic');
  buyRelic.onclick();
  assert.strictEqual(vm.runInNewContext('state.endless.tokens', context), 1, 'Relic must cost 5 tokens');
  assert.ok(vm.runInNewContext('(state.items || []).length', context) > itemsBefore, 'Trader relic must be granted');
  elements['fork-options'].children[elements['fork-options'].children.length - 1].onclick();
  assert.strictEqual(vm.runInNewContext('state.endless.node', context), 1, 'Leaving the trader advances the node');

  // Костёр: 3 варианта, бафф суммонов на 3 боя
  vm.runInNewContext('state.endless.offers = ["camp"]; openEndlessBranchScreen();', context);
  elements['fork-options'].children.find((b) => b.dataset.endless === 'camp').onclick();
  assert.deepStrictEqual(elements['fork-options'].children.map((b) => b.dataset.fork), ['heal', 'remove', 'summon'], 'Camp must offer 3 options');
  elements['fork-options'].children[2].onclick();
  assert.strictEqual(vm.runInNewContext('state.endless.buffs.summon', context), 3, 'Camp must grant +30% summon damage for 3 fights');
  assert.strictEqual(vm.runInNewContext('state.endless.node', context), 2);

  // Длинный забег: сейв посреди круга восстанавливает узел, талоны и баффы
  vm.runInNewContext('state = null', context);
  await vm.runInNewContext('resumeSavedRun()', context);
  assert.strictEqual(vm.runInNewContext('state.endless.node', context), 2, 'Mid-run save must restore the node');
  assert.strictEqual(vm.runInNewContext('state.endless.tokens', context), 1, 'Tokens must survive resume');
  assert.strictEqual(vm.runInNewContext('(state.endless.buffs || {}).summon', context), 3, 'Buffs must survive resume');
  assert.ok(!elements['modal-fork'].classList.contains('hidden'), 'Resume mid-circle must reopen the branch choice');

  // Обычная волна: бой -> +2 талона, узел 4
  vm.runInNewContext('state.endless.offers = ["wave"]; openEndlessBranchScreen();', context);
  elements['fork-options'].children.find((b) => b.dataset.endless === 'wave').onclick();
  assert.ok(elements['screen-battle'].classList.contains('active'));
  assert.strictEqual(vm.runInNewContext('state.endless.kind', context), 'wave');
  const tokensBefore = vm.runInNewContext('state.endless.tokens', context);
  vm.runInNewContext('state.hero.hp = state.hero.maxHp = 999; state.boss.hp = 0; checkBattleOutcome(0);', context);
  assert.ok(elements['screen-reward'].classList.contains('active'), 'Wave win must open the reward screen');
  elements['reward-options'].children[elements['reward-options'].children.length - 1].onclick();
  assert.strictEqual(vm.runInNewContext('state.endless.tokens', context), tokensBefore + 2, 'Wave must pay 2 tokens');
  assert.strictEqual(vm.runInNewContext('state.endless.node', context), 3);

  // Элитная волна: 2 суммона и Редкий+ награда
  vm.runInNewContext('state.endless.offers = ["elite"]; openEndlessBranchScreen();', context);
  elements['fork-options'].children.find((b) => b.dataset.endless === 'elite').onclick();
  assert.strictEqual(vm.runInNewContext('(state.enemySummons || []).length', context), 2, 'Endless elite must bring 2 summons');
  assert.strictEqual(vm.runInNewContext('!!state.boss.isElite', context), true);
  vm.runInNewContext('state.boss.hp = 0; checkBattleOutcome(0);', context);
  const endlessEliteItems = elements['reward-options'].children.filter((b) => String(b.className || '').includes('item-choice'));
  assert.ok(endlessEliteItems.length === 3 && rarePlusNames.some((n) => String(endlessEliteItems[0].innerHTML).includes(n)), 'Endless elite must pay a Rare+ relic');
  elements['reward-options'].children[0].onclick();
  assert.strictEqual(vm.runInNewContext('state.endless.node', context), 4, 'Elite win advances to the boss node');

  // Узел 5: босс с мутатором круга 1 («Ледяной киоск»), сундук и следующий цикл
  assert.strictEqual(vm.runInNewContext('state.endless.kind', context), 'boss');
  assert.ok(String(elements['boss-name'].textContent).length > 2, 'Mutator boss must start');
  assert.strictEqual(vm.runInNewContext('state.hero.healCutPct', context), 0.4, 'Ice kiosk must cut healing by 40%');
  const bossTokens = vm.runInNewContext('state.endless.tokens', context);
  vm.runInNewContext('state.boss.hp = 0; checkBattleOutcome(0);', context);
  elements['reward-options'].children[elements['reward-options'].children.length - 1].onclick();
  assert.strictEqual(vm.runInNewContext('state.endless.tokens', context), bossTokens + 6, 'Boss must pay 6 tokens');
  const nextCycle = vm.runInNewContext('({ cycle: state.endless.cycle, node: state.endless.node, mutator: state.endless.mutator })', context);
  assert.strictEqual(nextCycle.cycle, 2, 'Boss must close the cycle');
  assert.strictEqual(nextCycle.node, 0, 'New cycle starts at node 1');
  assert.strictEqual(nextCycle.mutator, 'tax_audit', 'Next cycle rolls the next mutator');
  assert.ok(!elements['modal-fork'].classList.contains('hidden'), 'Next cycle starts at a branch node');
  console.log('NODE_E2E_OK');
})();
"""
    cfg_tmp = Path(r"C:\Users\Rusla\.gemini\antigravity\brain\beb8f421-af4c-4786-96fa-96c617f04260\scratch\_e2e_cfg.json")
    cfg_tmp.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    # Скрипт вырос за лимит длины командной строки Windows (WinError 206) — кладём его в файл.
    e2e_js = cfg_tmp.with_suffix(".e2e.js")
    e2e_js.write_text(node_e2e, encoding="utf-8")
    e2e = subprocess.run(["node", str(e2e_js), str(cfg_tmp)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    e2e_js.unlink(missing_ok=True)
    assert e2e.returncode == 0 and "NODE_E2E_OK" in e2e.stdout, f"Node E2E failed: {e2e.stdout} {e2e.stderr}"

    # Raid E2E: behind 5% global kents catchup, roulette+card reward, 5 turns Vlad, ally idle 0% reset, card->drawPile, world 5% sync, 0% victory crowns!
    node_raid_e2e = r"""
const fs = require('fs');
const assert = require('assert');
const vm = require('vm');
const html = fs.readFileSync('static/game/index.html', 'utf8');
const ids = [...html.matchAll(/id="([^"]+)"/g)].map(m => m[1]);
const initClasses = {};
for (const tag of html.matchAll(/<[^>]+id="([^"]+)"[^>]*>/g)) {
  const cm = tag[0].match(/class="([^"]+)"/);
  if (cm) initClasses[tag[1]] = cm[1].split(/\s+/).filter(Boolean);
}
const elements = {};
function makeEl(id) {
  return {
    id,
    classList: {
      _set: new Set(initClasses[id] || []),
      add(...c){ c.forEach(x=>this._set.add(x)); },
      remove(...c){ c.forEach(x=>this._set.delete(x)); },
      toggle(x, force){ const on = force !== undefined ? Boolean(force) : !this._set.has(x); if (on) this._set.add(x); else this._set.delete(x); return on; },
      contains(x){ return this._set.has(x); }
    },
    style: {},
    dataset: {},
    children: [],
    _innerHTML: '',
    set innerHTML(v){ this._innerHTML = v; this.children = []; },
    get innerHTML(){ return this._innerHTML; },
    textContent: '',
    disabled: false,
    src: '',
    value: '',
    offsetWidth: 100,
    getBoundingClientRect(){ return { left: 40, top: 320, width: 112, height: 146, bottom: 466, right: 152 }; },
    appendChild(c){ this.children.push(c); return c; },
    remove(){},
    querySelector: () => null,
    querySelectorAll: () => [],
    onclick: null
  };
}
ids.forEach(id => elements[id] = makeEl(id));
const listeners = {};
const cfgJson = JSON.parse(fs.readFileSync(process.argv[2] || process.argv[1], 'utf8'));
let serverRaid = { event_id: 'sonya_syphilis', active: true, title: 'Бывшая Артёма', boss_name: 'Соня Сифилисная', max_hp: 600000, current_hp: 540000 }; // 10% down -> bracket 2!
let serverPart = { user_id: 1, kents_killed: 0, best_run_damage: 0, total_damage: 0, kent_order: [1, 3, 0, 2, 4, 1, 3, 0, 2, 4, 1, 3, 0, 2, 4, 1, 3, 0, 2, 4] };
let serverLb = [
  { rank: 1, user_id: 10, display_name: 'Топ1', username: 't1', total_damage: 120000, best_run_damage: 60000, kents_killed: 8 },
  { rank: 2, user_id: 20, display_name: 'Топ2', username: 't2', total_damage: 80000, best_run_damage: 45000, kents_killed: 5 },
  { rank: 3, user_id: 30, display_name: 'Топ3', username: 't3', total_damage: 50000, best_run_damage: 25000, kents_killed: 3 }
];
const context = {
  console, setTimeout: (fn) => { if (typeof fn === 'function') fn(); return 1; }, clearTimeout: () => {},
  setInterval: () => 1, clearInterval: () => {},
  URLSearchParams: class { get(){ return 'tok'; } },
  _hitCalls: 0,
  _rouletteCalls: 0,
  _savePosts: 0,
  localStorage: {
    _s: {},
    getItem(k) { return Object.prototype.hasOwnProperty.call(this._s, k) ? this._s[k] : null; },
    setItem(k, v) { this._s[k] = String(v); },
    removeItem(k) { delete this._s[k]; }
  },
  fetch: async (url, opts) => {
    if (url.includes('/api/game/save')) { context._savePosts += 1; return { json: async () => ({ ok: true }) }; }
    if (url.includes('/api/game/config')) return { json: async () => ({ ok: true, player: { user_id: 1, username: 'u', display_name: 'Руся', stats: null }, raid: { ...serverRaid }, raid_participant: { ...serverPart }, raid_leaderboard: serverLb, game: cfgJson, leaderboard: [] }) };
    if (url.includes('/api/game/raid/state')) return { json: async () => ({ ok: true, raid: { ...serverRaid }, participant: { ...serverPart }, leaderboard: serverLb }) };
    if (url.includes('/api/game/raid/roulette')) {
      context._rouletteCalls += 1;
      const body = JSON.parse(opts.body);
      if (!serverPart.raid_progress) serverPart.raid_progress = { roulette_history: [], bonuses: {}, card_levels: {}, extra_cards: [] };
      if (body.bonus_id) serverPart.raid_progress.roulette_history.push(body.bonus_id);
      if (body.card_levels) serverPart.raid_progress.card_levels = body.card_levels;
      if (body.extra_cards) serverPart.raid_progress.extra_cards = body.extra_cards;
      return { json: async () => ({ ok: true, participant: { ...serverPart } }) };
    }
    if (url.includes('/api/game/raid/hit')) {
      context._hitCalls += 1;
      return { json: async () => ({ ok: true, seq: context._hitCalls }) };
    }
    if (url.includes('/api/game/raid/feed')) {
      return { json: async () => ({ ok: true, raid: { ...serverRaid }, hits: [{ seq: 1, user_id: 777, display_name: 'Напарник', dmg: 350, is_crit: true, is_ult: false, card_name: 'Стул', has_avatar: false }], latest_seq: 1 }) };
    }
    if (url.includes('/api/game/raid/sync')) {
      const body = JSON.parse(opts.body);
      serverPart.kents_killed = Math.max(serverPart.kents_killed, body.kents_killed || 0);
      return { json: async () => ({ ok: true, raid: { ...serverRaid }, participant: { ...serverPart }, best_run_damage: Math.max(serverPart.best_run_damage, body.run_damage || 0), today_best_damage: Math.max(serverPart.best_run_damage, body.run_damage || 0), delta: 0, leaderboard: serverLb }) };
    }
    return { json: async () => ({ ok: true, leaderboard: [] }) };
  },
  document: {
    getElementById: (id) => elements[id] || (elements[id] = makeEl(id)),
    createElement: (tag) => makeEl(tag),
    querySelectorAll: () => [],
    hidden: false,
    body: { classList: makeEl('body').classList },
    documentElement: { style: { _vars: {}, setProperty(k, v){ this._vars[k] = v; } } },
    addEventListener: () => {}
  },
  window: {
    location: { search: '?token=tok' },
    innerWidth: 360, innerHeight: 680,
    addEventListener: (ev, fn) => { listeners[ev] = fn; }
  }
};
context.window.document = context.document;
context.globalThis = context;
vm.runInNewContext(fs.readFileSync('static/game/sfx.js', 'utf8'), context);
for (const mf of ['state_vfx.js', 'story_dossier.js', 'deck.js', 'raid.js', 'battle.js', 'events_hub.js', 'profile_tree.js', 'shop_cases.js', 'boot.js']) { vm.runInNewContext(fs.readFileSync('static/game/js/' + mf, 'utf8'), context); }
(async () => {
  await listeners['DOMContentLoaded']();
  // 1) Behind player (kents_killed=0 vs bracket 2) enters Raid -> shows intro story -> tutorial -> immediately faces kent_order[0] (index 1 = Лёша)!
  await elements['btn-raid-event'].onclick();
  assert.ok(!elements['modal-story'].classList.contains('hidden'), 'Expected Raid intro story on first entry');
  assert.ok(elements['story-modal-title'].textContent.includes('венерическ'), 'Expected Sonya in Raid intro title');
  elements['btn-story-skip'].onclick();
  if (!elements['modal-raid-tut'].classList.contains('hidden')) elements['btn-raid-tut-go'].onclick();
  assert.ok(elements['screen-battle'].classList.contains('active'));
  assert.strictEqual(elements['boss-name'].textContent, 'Секретарь Инфекционки');

  // Stage 2 / Sonya raid: hero is always Artem, allies are any two non-Artem characters
  assert.strictEqual(vm.runInNewContext('state.heroId', context), 'artem', 'Sonya raid must run as Artem');
  assert.strictEqual(vm.runInNewContext('state.hero.maxHp', context), vm.runInNewContext('CONFIG.heroes.artem.max_hp', context));
  assert.strictEqual(vm.runInNewContext('state.hero.energy', context), vm.runInNewContext('CONFIG.heroes.artem.energy_per_turn', context));
  assert.ok(!vm.runInNewContext('state.activeAllies.includes("artem")', context), 'Artem cannot also be a support ally');
  assert.strictEqual(vm.runInNewContext('state.activeAllies.length', context), 2);
  assert.strictEqual(vm.runInNewContext('state.deck.filter((id) => id === "u_artem_hookah" || id === "u_artem_101k").length', context), 2, 'Artem unique cards must be in the raid deck');
  assert.ok(vm.runInNewContext('getUltInfo().name', context) === 'МНЕ СУПЕР ПОХУЙ', 'Raid ult must resolve to Artem');

  // 2) Turn 1 without allies -> ally idle bonus rises to +2%! Calling Rita drops it to 0%!
  await elements['btn-end-turn'].onclick();
  assert.ok(elements['hero-statuses'].innerHTML.includes('Без подруг +2%'), 'Expected +2% idle bonus after unused turn');
  elements['btn-ally-rita'].onclick();
  elements['modal-ally-skills'].children[0].onclick();
  assert.ok(!elements['hero-statuses'].innerHTML.includes('Без подруг'), 'Expected ally idle bonus reset to 0% after calling Rita');

  // 3) Defeat Kent #1 (Лёша, 220 HP) -> triggers Roulette -> claim -> Reward screen -> pick card -> Vlad battle!
  // Deterministic: tank RNG boss crits during the grind.
  vm.runInNewContext('state.hero.hp = state.hero.maxHp = 999', context);
  for (let t = 0; t < 40 && elements['roulette-modal'].classList.contains('hidden'); t++) {
    if (!elements['btn-ally-rita'].disabled) {
      elements['btn-ally-rita'].onclick();
      const idx = t % 2 === 0 ? 1 : 0;
      const skBtn = elements['modal-ally-skills'].children[idx] || elements['modal-ally-skills'].children[0];
      if (skBtn && !skBtn.disabled) skBtn.onclick(); else elements['btn-close-ally'].onclick();
    }
    if (!elements['btn-ally-liza'].disabled && elements['roulette-modal'].classList.contains('hidden')) {
      elements['btn-ally-liza'].onclick();
      const skBtn = elements['modal-ally-skills'].children[0];
      if (skBtn && !skBtn.disabled) skBtn.onclick(); else elements['btn-close-ally'].onclick();
    }
    if (elements['btn-ult'].classList.contains('ult-ready') && elements['roulette-modal'].classList.contains('hidden')) {
      elements['btn-ult'].onclick();
    }
    for (let pass = 0; pass < 6 && elements['roulette-modal'].classList.contains('hidden'); pass++) {
      let played = false;
      for (let i = 0; i < elements['hand-cards'].children.length; i++) {
        elements['hand-cards'].children[i].onclick();
        if (!elements['btn-play-selected'].disabled) {
          elements['btn-play-selected'].onclick();
          played = true;
          break;
        }
      }
      if (!played) break;
    }
    if (elements['roulette-modal'].classList.contains('hidden')) await elements['btn-end-turn'].onclick();
    if (elements['screen-end'].classList.contains('active')) throw new Error('Hero died on Kent #1: ' + elements['end-title'].textContent);
  }
  assert.ok(!elements['roulette-modal'].classList.contains('hidden'), 'Expected roulette after Kent defeat');
  elements['btn-roulette-claim'].onclick();
  assert.ok(elements['screen-reward'].classList.contains('active'), 'Expected card choice screen after Roulette');
  // Heal after Kent #1 so Tanya enters 5 Vlad turns healthy, and dismiss Phase 1 story scene!
  elements['reward-options'].children[elements['reward-options'].children.length - 1].onclick();
  assert.ok(!elements['modal-story'].classList.contains('hidden'), 'Expected Phase 1 story when entering Vlad');
  elements['btn-story-skip'].onclick();
  assert.strictEqual(elements['boss-name'].textContent, 'Соня Сифилисная');
  assert.strictEqual(serverPart.kents_killed, 1);

  // 4) 5 turns on Vlad (still behind bracket 2, playing cards & using allies) -> Reward screen -> pick card -> Kent #2 (kent_order[1] = index 3 = Женя)!
  for (let r = 0; r < 5; r++) {
    if (!elements['btn-ally-rita'].disabled) {
      elements['btn-ally-rita'].onclick();
      const skBtn = elements['modal-ally-skills'].children[elements['modal-ally-skills'].children.length - 1];
      if (skBtn && !skBtn.disabled) skBtn.onclick(); else elements['btn-close-ally'].onclick();
    }
    for (let pass = 0; pass < 6; pass++) {
      let played = false;
      for (let i = 0; i < elements['hand-cards'].children.length; i++) {
        elements['hand-cards'].children[i].onclick();
        if (!elements['btn-play-selected'].disabled) { elements['btn-play-selected'].onclick(); played = true; break; }
      }
      if (!played) break;
    }
    await elements['btn-end-turn'].onclick();
  }
  assert.ok(elements['screen-reward'].classList.contains('active'), 'Expected 5-turn reward screen on Vlad');
  // Stage 3: reward screen offers 3 run items; rest stays the last button (used here to heal before Kent #2)
  assert.strictEqual(elements['reward-options'].children.filter((b) => String(b.className || '').includes('item-choice')).length, 3, 'Expected 1-of-3 item choices');
  elements['reward-options'].children[elements['reward-options'].children.length - 1].onclick();
  assert.strictEqual(elements['boss-name'].textContent, 'Тень Бывшей в Ленте', 'Expected Kent #2 after 5 Vlad turns + reward choice');

  // 5) Defeat Kent #2 -> Roulette -> Reward -> Vlad (now caught up: 2 == bracket 2!)
  vm.runInNewContext('state.hero.hp = state.hero.maxHp = 999', context);
  for (let t = 0; t < 40 && elements['roulette-modal'].classList.contains('hidden'); t++) {
    if (!elements['btn-ally-rita'].disabled) {
      elements['btn-ally-rita'].onclick();
      const idx = t % 2 === 0 ? 1 : 0;
      const skBtn = elements['modal-ally-skills'].children[idx] || elements['modal-ally-skills'].children[0];
      if (skBtn && !skBtn.disabled) skBtn.onclick(); else elements['btn-close-ally'].onclick();
    }
    if (!elements['btn-ally-liza'].disabled && elements['roulette-modal'].classList.contains('hidden')) {
      elements['btn-ally-liza'].onclick();
      const skBtn = elements['modal-ally-skills'].children[0];
      if (skBtn && !skBtn.disabled) skBtn.onclick(); else elements['btn-close-ally'].onclick();
    }
    if (elements['btn-ult'].classList.contains('ult-ready') && elements['roulette-modal'].classList.contains('hidden')) {
      elements['btn-ult'].onclick();
    }
    for (let pass = 0; pass < 6 && elements['roulette-modal'].classList.contains('hidden'); pass++) {
      let played = false;
      for (let i = 0; i < elements['hand-cards'].children.length; i++) {
        elements['hand-cards'].children[i].onclick();
        if (!elements['btn-play-selected'].disabled) {
          elements['btn-play-selected'].onclick();
          played = true;
          break;
        }
      }
      if (!played) break;
    }
    if (elements['roulette-modal'].classList.contains('hidden')) await elements['btn-end-turn'].onclick();
    if (elements['screen-end'].classList.contains('active')) throw new Error('Hero died on Kent #2: ' + elements['end-title'].textContent);
  }
  assert.ok(!elements['roulette-modal'].classList.contains('hidden'));
  elements['btn-roulette-claim'].onclick();
  assert.ok(elements['screen-reward'].classList.contains('active'));
  elements['reward-options'].children[elements['reward-options'].children.length - 1].onclick();
  assert.strictEqual(elements['boss-name'].textContent, 'Соня Сифилисная');
  assert.strictEqual(serverPart.kents_killed, 2);

  // 6) Verify the caught-up 5-turn reward grants a run item (spec 5.6)
  for (let r = 0; r < 5; r++) {
    if (!elements['btn-ally-rita'].disabled) {
      elements['btn-ally-rita'].onclick();
      const skBtn = elements['modal-ally-skills'].children[elements['modal-ally-skills'].children.length - 1];
      if (skBtn && !skBtn.disabled) skBtn.onclick(); else elements['btn-close-ally'].onclick();
    }
    for (let pass = 0; pass < 6; pass++) {
      let played = false;
      for (let i = 0; i < elements['hand-cards'].children.length; i++) {
        elements['hand-cards'].children[i].onclick();
        if (!elements['btn-play-selected'].disabled) { elements['btn-play-selected'].onclick(); played = true; break; }
      }
      if (!played) break;
    }
    await elements['btn-end-turn'].onclick();
    if (elements['screen-end'].classList.contains('active')) throw new Error('Hero died on Vlad step 6: ' + elements['end-title'].textContent);
  }
  assert.ok(elements['screen-reward'].classList.contains('active'));
  const itemsBefore = vm.runInNewContext('(state.items || []).length', context);
  const itemOpt = elements['reward-options'].children.find((b) => String(b.className || '').includes('item-choice'));
  assert.ok(itemOpt, 'Expected item choices instead of card upgrades');
  itemOpt.onclick();
  assert.strictEqual(elements['boss-name'].textContent, 'Соня Сифилисная');
  assert.strictEqual(vm.runInNewContext('(state.items || []).length', context), itemsBefore + 1, 'Expected run item added to state.items');

  // 7) Caught-up: another player drops Vlad 5% mid-run -> after end of turn Kent #3 (kent_order[2] = index 0 = Жора) spawns!
  serverRaid.current_hp = 510000; // 15% lost -> bracket 3!
  await elements['btn-end-turn'].onclick();
  assert.strictEqual(elements['boss-name'].textContent, 'Касса с Непробитым Тайсоном', 'Expected world 5% drop to spawn Kent at end of turn');

  // 8) Test "Мои бонусы" modal + live hit feed calls in Vlad battle, then Top-3 Victory at 0% HP, then catch-up roulette on entry!
  assert.ok(!elements['raid-battle-bar'].classList.contains('hidden'), 'Expected raid battle bar visible');
  elements['btn-raid-bonuses'].onclick();
  assert.ok(!elements['modal-raid-bonuses'].classList.contains('hidden'), 'Expected Мои бонусы modal open');
  elements['btn-close-raid-bonuses-ok'].onclick();
  assert.ok(elements['modal-raid-bonuses'].classList.contains('hidden'), 'Expected Мои бонусы modal closed');
  assert.ok(context._hitCalls > 0, 'Expected hits posted to /api/game/raid/hit');

  elements['btn-home'].onclick();
  serverRaid.current_hp = 0;
  await elements['btn-raid-event'].onclick();
  assert.ok(!elements['modal-story'].classList.contains('hidden'), 'Expected Raid epilogue story before victory podium');
  elements['btn-story-skip'].onclick();
  assert.ok(!elements['modal-raid-victory'].classList.contains('hidden'), 'Expected Top-3 victory modal at 0% Vlad HP');
  assert.ok(elements['raid-victory-top3'].innerHTML.includes('Топ1') && elements['raid-victory-top3'].innerHTML.includes('Топ3'));
  assert.strictEqual(elements['crown-burst-layer'].children.length, 28, 'Expected 28 flying crowns spawned');
  elements['btn-close-raid-victory'].onclick();
  assert.ok(elements['modal-raid-victory'].classList.contains('hidden'));
  assert.ok(elements['screen-menu'].classList.contains('active'));

  // 9) Catch-up roulette queue (kents_killed=2 vs 0 spins saved) + persistent upgrades/extra cards
  serverRaid.current_hp = 540000;
  serverPart.kents_killed = 2;
  serverPart.raid_progress = { roulette_history: [], bonuses: { atk: 0, shield: 0, max_hp: 0, heal_turn: 0, crit: 0, lifesteal: 0, start_shield: 0, energy_2: 0 }, card_levels: { chair_pgvgv: 2 }, extra_cards: ['vape_poison'], seen_story: ['intro', 'phase_1'] };
  context._rouletteCalls = 0;
  await elements['btn-raid-event'].onclick();
  for (let m = 0; m < 4; m++) await Promise.resolve();
  assert.ok(!elements['roulette-modal'].classList.contains('hidden'), 'Expected catch-up roulette (1/2) on entry');
  assert.ok(elements['roulette-title'].textContent.includes('1/2'), 'Expected (1/2) title');
  assert.strictEqual(context._rouletteCalls, 1, 'Expected first catch-up roulette spin saved');
  elements['btn-roulette-claim'].onclick();
  for (let m = 0; m < 4; m++) await Promise.resolve();
  assert.ok(!elements['roulette-modal'].classList.contains('hidden'), 'Expected catch-up roulette (2/2) immediately after');
  assert.ok(elements['roulette-title'].textContent.includes('2/2'), 'Expected (2/2) title');
  assert.strictEqual(context._rouletteCalls, 2, 'Expected second catch-up roulette spin saved');
  elements['btn-roulette-claim'].onclick();
  for (let m = 0; m < 4; m++) await Promise.resolve();
  assert.ok(elements['screen-battle'].classList.contains('active') && elements['boss-name'].textContent === 'Соня Сифилисная', 'Expected Vlad battle after catch-up spins complete');

  // 10) Mid-battle raid save/resume: own storage key, restored raid state, UTC+7 day guard
  const raidKey = vm.runInNewContext('getRaidSaveKey()', context);
  const savePostsBefore = context._savePosts;
  vm.runInNewContext('state.hero.hp = state.hero.maxHp = 999; state.summons = [{ name: "Тот", atk: 1, hp: 1 }];', context);
  for (let i = 0; i < elements['hand-cards'].children.length; i++) {
    elements['hand-cards'].children[i].onclick();
    if (!elements['btn-play-selected'].disabled) { elements['btn-play-selected'].onclick(); break; }
  }
  vm.runInNewContext('state.raid.runDamage = 5', context);
  const snap = vm.runInNewContext('({ hp: state.hero.hp, runDamage: state.raid.runDamage, kents: state.raid.kentsKilled })', context);
  vm.runInNewContext('saveRunProgress()', context);
  const savedRaid = JSON.parse(context.localStorage.getItem(raidKey));
  assert.ok(savedRaid && savedRaid.mode === 'raid' && savedRaid.raid && savedRaid.raid.bonuses, 'Raid save must persist raid state under its own key');
  assert.strictEqual(savedRaid.raid.eventId, 'sonya_syphilis', 'Raid save must remember event id');
  assert.ok(savedRaid.dayKey, 'Raid save must carry UTC+7 day key');
  assert.strictEqual(savedRaid.raid.runDamage, snap.runDamage);
  assert.strictEqual(context._savePosts, savePostsBefore, 'Raid save must not POST /api/game/save');
  assert.strictEqual(context.localStorage.getItem('tanya_saved_run_1'), null, 'Raid save must not shadow the story key');

  vm.runInNewContext('state = null', context);
  await vm.runInNewContext('resumeSavedRun()', context);
  assert.strictEqual(vm.runInNewContext('state.mode', context), 'raid');
  assert.strictEqual(vm.runInNewContext('state.raid.runDamage', context), snap.runDamage, 'run damage must survive resume');
  assert.strictEqual(vm.runInNewContext('state.raid.kentsKilled', context), snap.kents, 'kents killed must survive resume');
  assert.ok(vm.runInNewContext('state.raid.bonuses', context), 'bonuses must survive resume');
  assert.strictEqual(vm.runInNewContext('state.hero.hp', context), snap.hp, 'hero hp must survive resume');
  assert.strictEqual(vm.runInNewContext('(state.summons || []).length', context), 1, 'Saved summons must survive the first render after resume');
  assert.ok(elements['screen-battle'].classList.contains('active'), 'Resume must land on the battle screen');
  vm.runInNewContext('updateContinueButton()', context);
  assert.ok(elements['btn-continue-label'].textContent.includes('РЕЙД'), 'Continue button must offer the raid save');

  const staleSave = JSON.parse(context.localStorage.getItem(raidKey));
  staleSave.dayKey = '2000-01-01';
  staleSave.raid.runDamage = 777;
  context.localStorage.setItem(raidKey, JSON.stringify(staleSave));
  vm.runInNewContext('state = null', context);
  await vm.runInNewContext('resumeSavedRun()', context);
  assert.strictEqual(vm.runInNewContext('state.raid.runDamage', context), 0, 'Stale UTC+7 day must reset run damage to 0');
  console.log('RAID_E2E_OK');
})();
"""
    e2e_raid = subprocess.run(["node", "-e", node_raid_e2e, str(cfg_tmp)], capture_output=True, text=True)
    cfg_tmp.unlink(missing_ok=True)
    assert e2e_raid.returncode == 0 and "RAID_E2E_OK" in e2e_raid.stdout, f"Node Raid E2E failed: {e2e_raid.stdout} {e2e_raid.stderr}"

    # Solo archive E2E: events hub (both tabs), solo start, kent checkpoint + campfire,
    # boss finish with rewards, and resume restoring kents/items/hero HP.
    node_solo_e2e = r"""
const fs = require('fs');
const assert = require('assert');
const vm = require('vm');
const html = fs.readFileSync('static/game/index.html', 'utf8');
const ids = [...html.matchAll(/id="([^"]+)"/g)].map(m => m[1]);
const initClasses = {};
for (const tag of html.matchAll(/<[^>]+id="([^"]+)"[^>]*>/g)) {
  const cm = tag[0].match(/class="([^"]+)"/);
  if (cm) initClasses[tag[1]] = cm[1].split(/\s+/).filter(Boolean);
}
const elements = {};
function makeEl(id) {
  return {
    id, classList: { _set: new Set(initClasses[id] || []),
      add(...c){ c.forEach(x=>this._set.add(x)); }, remove(...c){ c.forEach(x=>this._set.delete(x)); },
      toggle(x, force){ const on = force !== undefined ? Boolean(force) : !this._set.has(x); if (on) this._set.add(x); else this._set.delete(x); return on; },
      contains(x){ return this._set.has(x); } },
    style: {}, dataset: {}, children: [], _innerHTML: '',
    set innerHTML(v){ this._innerHTML = v; this.children = []; }, get innerHTML(){ return this._innerHTML; },
    textContent: '', disabled: false, src: '', value: '', offsetWidth: 100,
    getBoundingClientRect(){ return { left: 40, top: 320, width: 112, height: 146, bottom: 466, right: 152 }; },
    appendChild(c){ this.children.push(c); return c; }, remove(){}, onclick: null
  };
}
ids.forEach(id => elements[id] = makeEl(id));
const listeners = {};
const cfgJson = JSON.parse(fs.readFileSync(process.argv[2] || process.argv[1], 'utf8'));
const vladCfg = (cfgJson.raid_events || []).find(e => e.id === 'vlad_husband');
const itemId = cfgJson.items[0].id;
let soloRunState = { kents_killed: 0, phase_index: 0, boss_hp: null, hero_hp: null, items: [] };
let progressCalls = 0, finishCalls = 0, lastProgress = null, lastFinish = null;
const hubPayload = {
  ok: true,
  active: [{ event_id: 'sonya_syphilis', title: 'Бывшая Артёма', boss_name: 'Соня Сифилисная', max_hp: 600000, current_hp: 600000, status: 'active', kent_count: 4, solo_config: { hp: 1800, kent_count: 5, clear_tugriki: 700 }, leaderboard: [{ rank: 1, user_id: 10, display_name: 'Топ1', username: 't1', total_damage: 120000, kents_killed: 8 }], my: { completions_count: 1, run_state: null } }],
  archive: [{ event_id: 'vlad_husband', title: 'Бывший Муж Риты', boss_name: 'Владосос', max_hp: 500000, current_hp: 0, status: 'archived', kent_count: 5, solo_config: { hp: 1800, kent_count: 5, clear_tugriki: 700 }, hall_of_fame: [{ rank: 1, user_id: 10, display_name: 'Топ1', username: 't1', total_damage: 120000 }, { rank: 2, user_id: 20, display_name: 'Топ2', username: 't2', total_damage: 80000 }, { rank: 3, user_id: 30, display_name: 'Топ3', username: 't3', total_damage: 50000 }], my: { completions_count: 1, run_state: null } }]
};
const context = {
  console, setTimeout: (fn) => { if (typeof fn === 'function') fn(); return 1; }, clearTimeout: () => {},
  setInterval: () => 1, clearInterval: () => {},
  URLSearchParams: class { get(){ return 'tok'; } },
  localStorage: { _s: {}, getItem(k){ return Object.prototype.hasOwnProperty.call(this._s,k)?this._s[k]:null; }, setItem(k,v){ this._s[k]=String(v); }, removeItem(k){ delete this._s[k]; } },
  fetch: async (url, opts) => {
    if (url.includes('/api/game/config')) return { json: async () => ({ ok: true, player: { user_id: 1, username: 'u', display_name: 'Руся', stats: null }, raid: null, raid_participant: null, raid_leaderboard: [], game: cfgJson, leaderboard: [] }) };
    if (url.includes('/api/game/events/hub')) return { json: async () => hubPayload };
    if (url.includes('/api/game/raid/solo/start')) return { json: async () => ({ ok: true, run: { run_state: { ...soloRunState }, completions_count: 0 } }) };
    if (url.includes('/api/game/raid/solo/progress')) {
      progressCalls += 1; lastProgress = JSON.parse(opts.body);
      soloRunState = { kents_killed: lastProgress.kents_killed, phase_index: lastProgress.phase_index, boss_hp: lastProgress.boss_hp, hero_hp: lastProgress.hero_hp, items: lastProgress.items };
      return { json: async () => ({ ok: true, run: { run_state: { ...soloRunState }, completions_count: 0 } }) };
    }
    if (url.includes('/api/game/raid/solo/finish')) {
      finishCalls += 1; lastFinish = JSON.parse(opts.body);
      return { json: async () => ({ ok: true, rewards: { xp: 120, tugriki: 800, clear_bonus: 700 }, completions_count: 1 }) };
    }
    return { json: async () => ({ ok: true, leaderboard: [] }) };
  },
  document: {
    getElementById: (id) => elements[id] || (elements[id] = makeEl(id)),
    createElement: (tag) => makeEl(tag),
    querySelectorAll: () => [],
    hidden: false,
    body: { classList: makeEl('body').classList },
    documentElement: { style: { _vars: {}, setProperty(k,v){ this._vars[k]=v; } } },
    addEventListener: () => {}
  },
  window: { location: { search: '?token=tok' }, innerWidth: 360, innerHeight: 680, addEventListener: (ev, fn) => { listeners[ev] = fn; } }
};
context.window.document = context.document;
context.globalThis = context;
vm.runInNewContext(fs.readFileSync('static/game/sfx.js', 'utf8'), context);
for (const mf of ['state_vfx.js', 'story_dossier.js', 'deck.js', 'raid.js', 'battle.js', 'events_hub.js', 'profile_tree.js', 'shop_cases.js', 'boot.js']) { vm.runInNewContext(fs.readFileSync('static/game/js/' + mf, 'utf8'), context); }
const flush = async () => { for (let i = 0; i < 30; i++) await Promise.resolve(); };
(async () => {
  await listeners['DOMContentLoaded']();

  // 1) Hub renders both tabs (active Sonya + archive Vlad frozen Top-3).
  await vm.runInNewContext('showEventsHub()', context);
  assert.ok(elements['screen-events'].classList.contains('active'), 'Expected events screen');
  assert.ok(elements['events-hub-body'].innerHTML.includes('Соня Сифилисная'), 'Active tab must show Sonya');
  vm.runInNewContext('setEventsHubTab("archive")', context);
  assert.ok(elements['events-hub-body'].innerHTML.includes('Владосос'), 'Archive tab must show Vlad');
  assert.ok(elements['events-hub-body'].innerHTML.includes('Топ-3 первого закрытия — навсегда'), 'Archive must show frozen Top-3 caption');
  assert.ok(elements['events-hub-body'].innerHTML.includes('ПЕРЕПРОЙТИ В СОЛО'), 'Archive must offer solo replay');

  // 2) Start solo run from hub: Artem, vlad roster, 1800 HP pool.
  await vm.runInNewContext('startSoloFromHub("vlad_husband")', context);
  assert.strictEqual(vm.runInNewContext('state.mode', context), 'raid');
  assert.strictEqual(vm.runInNewContext('!!state.raid.isSolo', context), true, 'Solo flag must be set');
  assert.strictEqual(vm.runInNewContext('state.heroId', context), 'artem');
  assert.strictEqual(vm.runInNewContext('state.raid.kentsKilled', context), 0);
  assert.strictEqual(vm.runInNewContext('state.raid.soloCfg.hp', context), 1800);
  assert.strictEqual(elements['boss-name'].textContent, 'Жора', 'Solo uses fixed vlad roster order');

  // 3) Force-kill a kent -> checkpoint POST + item/campfire reward screen.
  vm.runInNewContext('state.hero.hp = state.hero.maxHp = 999; state.boss.hp = 0; checkBattleOutcome(0);', context);
  await flush();
  assert.ok(progressCalls >= 1, 'Kent death must POST solo progress checkpoint');
  assert.strictEqual(lastProgress.kents_killed, 1);
  assert.strictEqual(lastProgress.boss_hp, null, 'Kent checkpoint has no boss hp');
  assert.ok(elements['screen-reward'].classList.contains('active'), 'Expected item reward screen after kent');
  const rewardText = elements['reward-options'].children.map((c) => String(c.innerHTML || '')).join(' ');
  assert.ok(rewardText.includes('Костёр'), 'Solo reward must offer campfire');
  assert.ok(rewardText.includes('Убрать слабую карту'), 'Solo reward must offer deck thinning');

  // 4) Campfire returns to battle and next kent spawns.
  const campBtn = elements['reward-options'].children.find((c) => String(c.innerHTML || '').includes('Костёр'));
  campBtn.onclick();
  assert.ok(elements['screen-battle'].classList.contains('active'), 'Campfire must return to battle');
  assert.strictEqual(elements['boss-name'].textContent, 'Лёша', 'Next vlad kent after reward');

  // 5) Force boss phase and win -> finish POST won:true + rewards + completions.
  vm.runInNewContext('state.raid.kentsKilled = state.raid.soloCfg.kent_count; startRaidEncounter(false); state.boss.hp = 0; checkBattleOutcome(0);', context);
  await flush();
  assert.ok(finishCalls >= 1, 'Boss death must POST solo finish');
  assert.strictEqual(lastFinish.won, true, 'Finish must report won:true');
  assert.ok(elements['screen-end'].classList.contains('active'), 'Expected end screen after solo win');
  assert.ok(elements['end-desc'].textContent.includes('XP') && elements['end-desc'].textContent.includes('Тугр'), 'End screen must show rewards');
  assert.ok(elements['end-desc'].textContent.includes('Закрытий: 1'), 'End screen must show completions count');

  // 6) Resume restores kents, items and hero HP from server run_state.
  soloRunState = { kents_killed: 2, phase_index: 0, boss_hp: null, hero_hp: 42, items: [itemId] };
  await vm.runInNewContext('startSoloFromHub("vlad_husband")', context);
  assert.strictEqual(vm.runInNewContext('state.raid.kentsKilled', context), 2, 'Resume must restore kents killed');
  assert.strictEqual(vm.runInNewContext('state.hero.hp', context), 42, 'Resume must restore hero HP');
  assert.ok(vm.runInNewContext('(state.items || []).includes(' + JSON.stringify(itemId) + ')', context), 'Resume must restore run items');
  console.log('SOLO_E2E_OK');
})();
"""
    cfg_tmp.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    e2e_solo = subprocess.run(["node", "-e", node_solo_e2e, str(cfg_tmp)], capture_output=True, text=True)
    cfg_tmp.unlink(missing_ok=True)
    assert e2e_solo.returncode == 0 and "SOLO_E2E_OK" in e2e_solo.stdout, f"Node Solo E2E failed: {e2e_solo.stdout} {e2e_solo.stderr}"
    print("[4/6] NODE JS SYNTAX & HEADLESS E2E OK")
else:
    print("[4/6] SKIP NODE (not installed)")

# 5. Token & HTTP/DB integration roundtrip
tok = game_data.sign_game_token({"uid": 999000222, "un": "testuser2", "fn": "Тест Игрок"})
assert game_data.verify_game_token(tok)["uid"] == 999000222
assert game_data.verify_game_token(tok + "x") is None

database.init_db()
orig_raid_hp = database.get_raid_event("vlad_husband")["current_hp"]
with sqlite3.connect(database.DB_PATH) as conn:
    conn.execute("DELETE FROM game_scores WHERE user_id = 999000222;")
    conn.execute("DELETE FROM raid_participants WHERE user_id = 999000222;")
    conn.commit()

async def run_http():
    app = web.Application()
    app.router.add_get("/game", bot_main.game_redirect_slash)
    app.router.add_get("/game/", bot_main.game_index_handler)
    app.router.add_get("/logs", bot_main.logs_endpoint)
    app.router.add_get("/debug", bot_main.debug_endpoint)
    app.router.add_get("/api/game/config", bot_main.game_config_api)
    app.router.add_get("/api/game/leaderboard", bot_main.game_leaderboard_api)
    app.router.add_post("/api/game/score", bot_main.game_score_api)
    app.router.add_post("/api/game/save", bot_main.game_save_api)
    app.router.add_get("/api/game/raid/state", bot_main.game_raid_state_api)
    app.router.add_post("/api/game/raid/sync", bot_main.game_raid_sync_api)
    app.router.add_post("/api/game/raid/roulette", bot_main.game_raid_roulette_api)
    app.router.add_post("/api/game/raid/hit", bot_main.game_raid_hit_api)
    app.router.add_get("/api/game/raid/feed", bot_main.game_raid_feed_api)
    app.router.add_get("/api/game/avatar/{uid}", bot_main.game_avatar_api)
    app.router.add_static("/game/", path=str(bot_main.STATIC_GAME_DIR), show_index=False)

    async with TestClient(TestServer(app)) as client:
        for route in ["/game/", "/game/style.css", "/game/game.js", "/game/sfx.js"] + sorted(set(paths_to_check)):
            r = await client.get(route)
            assert r.status == 200, f"GET {route} -> {r.status}"

        r = await client.get(f"/api/game/config?token={tok}")
        assert r.status == 200
        d = await r.json()
        assert d["ok"] and d["player"]["authorized"] is True
        assert d["game"]["hero"]["max_hp"] == 84
        assert len(d["game"]["bosses"]) == 12

        bad = await client.post("/api/game/score", json={"token": "bad", "score": 9999})
        assert bad.status == 403

        bad_json = await client.post("/api/game/score", data="not json")
        assert bad_json.status == 400

        ok_r = await client.post("/api/game/score", json={"token": tok, "score": 2500, "stage": 8, "won": True, "turns": 35, "damage": 1200})
        assert ok_r.status == 200
        ok_d = await ok_r.json()
        assert ok_d["ok"] and ok_d["stats"]["best_score"] == 2500 and ok_d["stats"]["wins_count"] == 1

        # Fork Tugriki bonus is server-authoritative: client pct is clamped to +20%
        fork_low = await client.post("/api/game/score", json={"token": tok, "score": 10, "stage": 2, "won": True, "turns": 20, "damage": 100, "fork_tug_pct": 0})
        fork_high = await client.post("/api/game/score", json={"token": tok, "score": 10, "stage": 2, "won": True, "turns": 20, "damage": 100, "fork_tug_pct": 9})
        low_tug = (await fork_low.json())["meta_rewards"]["gained_tugriki"]
        high_tug = (await fork_high.json())["meta_rewards"]["gained_tugriki"]
        assert high_tug > low_tug, f"fork_tug_pct must add Tugriki: {low_tug} -> {high_tug}"
        assert high_tug <= round(low_tug * 1.2), f"fork_tug_pct must clamp to +20%: {low_tug} -> {high_tug}"

        lb = await client.get("/api/game/leaderboard")
        assert lb.status == 200
        assert any(x["user_id"] == 999000222 for x in (await lb.json())["leaderboard"])

        # Raid endpoints roundtrip
        rs = await client.get(f"/api/game/raid/state?token={tok}")
        assert rs.status == 200 and (await rs.json())["ok"]

        bad_sync = await client.post("/api/game/raid/sync", json={"token": "bad", "run_damage": 100})
        assert bad_sync.status == 403

        ok_sync = await client.post("/api/game/raid/sync", json={
            "token": tok, "run_damage": 12000, "kents_killed": 2,
            "card_levels": {"chair_pgvgv": 2}, "extra_cards": ["coffee_energy"],
        })
        assert ok_sync.status == 200
        sd = await ok_sync.json()
        assert sd["ok"] and sd["today_best_damage"] == 12000
        assert sd["participant"]["raid_progress"]["card_levels"]["chair_pgvgv"] == 2
        assert "coffee_energy" in sd["participant"]["raid_progress"]["extra_cards"]

        first_bonus = game_data.RAID_EVENT["roulette_bonuses"][0]["id"]
        roul1 = await client.post("/api/game/raid/roulette", json={"token": tok, "bonus_id": first_bonus})
        roul2 = await client.post("/api/game/raid/roulette", json={"token": tok, "bonus_id": first_bonus})
        roul3_excess = await client.post("/api/game/raid/roulette", json={"token": tok, "bonus_id": first_bonus})
        assert roul1.status == 200 and roul2.status == 200 and roul3_excess.status == 200
        r3_prog = (await roul3_excess.json())["participant"]["raid_progress"]
        assert len(r3_prog["roulette_history"]) == 2, f"Expected roulette capped at kents_killed=2, got {r3_prog['roulette_history']}"

        tok_other = game_data.sign_game_token({"uid": 999000333, "un": "otheru", "fn": "Напарник"})
        hit_r = await client.post("/api/game/raid/hit", json={"token": tok_other, "dmg": 450, "is_crit": True, "card_name": "Стул ПГВГВ"})
        assert hit_r.status == 200
        feed_r = await client.get(f"/api/game/raid/feed?token={tok}&since=0")
        assert feed_r.status == 200
        fd = await feed_r.json()
        assert any(h["user_id"] == 999000333 and h["dmg"] == 450 for h in fd["hits"]), f"Expected teammate hit in feed: {fd}"

        av_no_tok = await client.get("/api/game/avatar/bad")
        assert av_no_tok.status == 403
        av_bad = await client.get(f"/api/game/avatar/bad?token={tok}")
        assert av_bad.status == 404

        assert (await client.get("/logs")).status == 403
        assert (await client.get("/debug")).status == 403
        assert (await client.get(f"/logs?token={tok}")).status == 403
        admin_tok = game_data.sign_game_token({"uid": bot_main.DEFAULT_ADMIN_ID, "un": bot_main.DEFAULT_ADMIN_USERNAME, "fn": "Admin"})
        assert (await client.get(f"/logs?token={admin_tok}")).status == 200
        assert (await client.get(f"/debug?token={admin_tok}")).status == 200

        big_save = await client.post("/api/game/save", json={"token": tok, "save": {"blob": "x" * 35000}})
        assert big_save.status == 413

asyncio.run(run_http())
print("[5/7] HTTP & DB INTEGRATION TESTS OK")

# 6. Inline query game buttons, inline callback alert, refresh edit & length limits
from types import SimpleNamespace
from unittest.mock import AsyncMock

kb = bot_main.build_game_reply_markup()
_mirror = bot_main.get_mirror_url()
_have_mirror = bool(_mirror) and _mirror != bot_main.get_public_url().rstrip("/")
assert len(kb.inline_keyboard) == (4 if _have_mirror else 3)
assert kb.inline_keyboard[0][0].callback_game is not None, "Row 0 col 0 must be callback_game per Telegram spec"
assert kb.inline_keyboard[1][0].url is not None
if _have_mirror:
    assert kb.inline_keyboard[2][0].url is not None and "зеркало" in kb.inline_keyboard[2][0].text.lower()
assert kb.inline_keyboard[-1][0].callback_data == "game_leaderboard"

sample_rows = [
    {"rank": 1, "user_id": 10, "display_name": "ОченьДлинноеИмя<script>", "username": "long_user&x", "best_score": 19999, "max_stage": 8, "wins_count": 3, "best_turns": 22},
    {"rank": 2, "user_id": 20, "display_name": "Таня", "username": "", "best_score": 1500, "max_stage": 5, "wins_count": 0, "best_turns": 18},
    {"rank": 3, "user_id": 30, "display_name": "Лиза", "username": "liza", "best_score": 900, "max_stage": 3, "wins_count": 0, "best_turns": 14},
    {"rank": 4, "user_id": 40, "display_name": "Рита", "username": "rita", "best_score": 600, "max_stage": 2, "wins_count": 0, "best_turns": 10},
]
sample_meta = {"total_players": 25, "player_rank": 19}
alert_txt = bot_main.format_leaderboard_alert(sample_rows, requester_id=999, meta=sample_meta)
assert len(alert_txt) <= 200 and "#19" in alert_txt and "(25)" in alert_txt, f"Bad alert: {len(alert_txt)} {alert_txt!r}"

full_txt = bot_main.format_leaderboard_text(sample_rows, requester_id=999, meta=sample_meta)
assert "&lt;script&gt;" in full_txt and "&amp;x" in full_txt and "#19" in full_txt, "Expected escaped HTML and out-of-top rank"

async def run_inline_and_callback_tests():
    # Inline query default order: Game (with 2 buttons) + Leaderboard article
    ans_default = AsyncMock()
    iq_default = SimpleNamespace(from_user=SimpleNamespace(id=999000222, username="inline_u", first_name="Инлайн", full_name="Инлайн Тест"), query="", answer=ans_default)
    await bot_main.inline_game_query(iq_default)
    ans_default.assert_awaited_once()
    kw = ans_default.await_args.kwargs
    assert kw["results"][0].type == "game"
    assert len(kw["results"][0].reply_markup.inline_keyboard) == (4 if _have_mirror else 3)
    assert kw["results"][0].reply_markup.inline_keyboard[1][0].url is not None
    if _have_mirror:
        assert kw["results"][0].reply_markup.inline_keyboard[2][0].url is not None
    assert kw["results"][0].reply_markup.inline_keyboard[-1][0].callback_data == "game_leaderboard"
    assert kw["results"][1].type == "article"
    assert kw["results"][1].reply_markup.inline_keyboard[0][0].callback_data == "game_leaderboard_tab:global"
    assert kw["results"][1].reply_markup.inline_keyboard[0][1].callback_data == "game_leaderboard_tab:endless"
    assert kw["results"][1].reply_markup.inline_keyboard[0][2].callback_data == "game_leaderboard_tab:raid"
    assert kw["results"][1].reply_markup.inline_keyboard[1][0].callback_data == "game_leaderboard_refresh:global"
    assert kw["is_personal"] is True

    # Inline query "топ" order: Leaderboard article first
    ans_top = AsyncMock()
    iq_top = SimpleNamespace(from_user=SimpleNamespace(id=999000222, username="inline_u", first_name="Инлайн", full_name="Инлайн Тест"), query="топ", answer=ans_top)
    await bot_main.inline_game_query(iq_top)
    assert ans_top.await_args.kwargs["results"][0].type == "article"

    # Inline card callback (callback.message is None) -> show_alert=True, no crash!
    cb_ans_inline = AsyncMock()
    cb_inline = SimpleNamespace(
        from_user=SimpleNamespace(id=999000222, username="inline_u", first_name="Инлайн", full_name="Инлайн Тест"),
        message=None,
        inline_message_id="INLINE123",
        answer=cb_ans_inline,
    )
    await bot_main.cb_game_leaderboard(cb_inline)
    cb_ans_inline.assert_awaited_once()
    assert cb_ans_inline.await_args.kwargs.get("show_alert") is True
    assert len(cb_ans_inline.await_args.args[0]) <= 200

    # Regular /game card callback (callback.message present) -> sends full message + answers
    msg_answer = AsyncMock()
    cb_ans_msg = AsyncMock()
    cb_msg = SimpleNamespace(
        from_user=SimpleNamespace(id=999000222, username="inline_u", first_name="Инлайн", full_name="Инлайн Тест"),
        message=SimpleNamespace(answer=msg_answer),
        inline_message_id=None,
        answer=cb_ans_msg,
    )
    await bot_main.cb_game_leaderboard(cb_msg)
    msg_answer.assert_awaited_once()
    assert "ГЛОБАЛЬНЫЙ РЕЙТИНГ" in msg_answer.await_args.args[0]
    cb_ans_msg.assert_awaited_once()

    # Switch chat leaderboard tab to raid event
    msg_edit = AsyncMock()
    cb_ans_tab = AsyncMock()
    cb_tab = SimpleNamespace(
        from_user=SimpleNamespace(id=999000222, username="inline_u", first_name="Инлайн", full_name="Инлайн Тест"),
        data="game_leaderboard_tab:raid",
        message=SimpleNamespace(edit_text=msg_edit),
        inline_message_id=None,
        answer=cb_ans_tab,
    )
    await bot_main.cb_game_leaderboard_refresh(cb_tab)
    msg_edit.assert_awaited_once()
    assert "РЕЙТИНГ ИВЕНТА" in msg_edit.await_args.args[0]
    assert msg_edit.await_args.kwargs["reply_markup"].inline_keyboard[1][0].callback_data == "game_leaderboard_refresh:raid"

    # Refresh inline article callback -> edits inline_message_id via bot.edit_message_text
    orig_edit = bot_main.bot.edit_message_text
    bot_main.bot.edit_message_text = AsyncMock()
    try:
        cb_ans_ref = AsyncMock()
        cb_ref = SimpleNamespace(
            from_user=SimpleNamespace(id=999000222, username="inline_u", first_name="Инлайн", full_name="Инлайн Тест"),
            message=None,
            inline_message_id="INLINE123",
            answer=cb_ans_ref,
        )
        await bot_main.cb_game_leaderboard_refresh(cb_ref)
        bot_main.bot.edit_message_text.assert_awaited_once()
        assert bot_main.bot.edit_message_text.await_args.kwargs["inline_message_id"] == "INLINE123"
        cb_ans_ref.assert_awaited_once()
    finally:
        bot_main.bot.edit_message_text = orig_edit

asyncio.run(run_inline_and_callback_tests())
print("[6/8] INLINE QUERY & LEADERBOARD CALLBACK TESTS OK")

# 7. Bot mode selector, Game Admin DB overrides, score reset keeping names & emoji audit
emoji_rx = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
for fpath in list((BOT_DIR / "game_data").glob("*.py")) + list((BOT_DIR / "static" / "game" / "js").glob("*.js")) + [BOT_DIR / "static" / "game" / "index.html", BOT_DIR / "static" / "game" / "game.js", BOT_DIR / "static" / "game" / "style.css"]:
    txt = fpath.read_text(encoding="utf-8")
    matches = emoji_rx.findall(txt)
    assert not matches, f"System emoji found in {fpath}: {matches[:5]}"

root_kb = bot_main.get_root_reply_keyboard()
root_texts = [b.text for row in root_kb.keyboard for b in row]
assert "💩 Реакции" in root_texts and "🎮 Игры" in root_texts

# Verify callback_data byte length <= 64 across all gadmin screens
for fn in [
    bot_main._render_gadmin_home,
    bot_main._render_gadmin_balance,
    bot_main._render_gadmin_hero,
    bot_main._render_gadmin_stages,
    lambda: bot_main._render_gadmin_stage_detail(7),
    lambda: bot_main._render_gadmin_enemy("creep_nikita_2"),
    lambda: bot_main._render_gadmin_move("nikita", 0),
    lambda: bot_main._render_gadmin_cards(0),
    lambda: bot_main._render_gadmin_cards(1),
    lambda: bot_main._render_gadmin_card_detail("threat_contract"),
    bot_main._render_gadmin_allies,
    lambda: bot_main._render_gadmin_ally_detail("rita"),
    bot_main._render_gadmin_multipliers,
    bot_main._render_gadmin_settings,
    bot_main._render_gadmin_stats,
    bot_main._render_gadmin_reset_scores_prompt,
]:
    _, mk = fn()
    for row in mk.inline_keyboard:
        for btn in row:
            if btn.callback_data:
                assert len(btn.callback_data.encode("utf-8")) <= 64, f"callback_data too long: {btn.callback_data}"

# Test DB balance overrides live propagation
orig_ov = database.get_game_overrides()
try:
    ok_h, _ = bot_main._write_spec_value("hero:max_hp", 135)
    assert ok_h
    ok_c, _ = bot_main._write_spec_value("cd:chair_pgvgv:dmg", 25)
    assert ok_c
    ok_e, _ = bot_main._write_spec_value("ehp:creep_nikita_2", 222)
    assert ok_e
    ok_m, _ = bot_main._write_spec_value("mv:vanya:0:dmg", 14)
    assert ok_m
    ok_x, _ = bot_main._write_spec_value("mult:score", 2.0)
    assert ok_x
    live_cfg = game_data.get_client_game_config()
    assert live_cfg["hero"]["max_hp"] == 135
    assert live_cfg["cards"]["chair_pgvgv"]["levels"][0]["dmg"] == 25
    assert "25 ур." in live_cfg["cards"]["chair_pgvgv"]["short_desc"]
    assert "25 урона" in live_cfg["cards"]["chair_pgvgv"]["desc"]
    assert live_cfg["bosses"][7]["creeps"][1]["max_hp"] == 222
    assert live_cfg["bosses"][0]["moves"][0]["dmg"] == 14
    assert live_cfg["multipliers"]["score"] == 2.0
    assert len(game_data.summarize_game_overrides(database.get_game_overrides())) >= 5

    # Test single-player edit & freeze & reset-all-keeping-names in isolated SQLite snapshot
    st_upd = database.admin_update_player_score(999000222, "best_score", 7777)
    assert st_upd and st_upd["best_score"] == 7777
    st_zero = database.admin_reset_single_player_keep_name(999000222)
    assert st_zero and st_zero["best_score"] == 0 and st_zero["display_name"] == "Тест Игрок"

    # Non-admin blocked from gadmin callback
    non_admin_cb = SimpleNamespace(
        from_user=SimpleNamespace(id=123456, username="stranger"),
        data="gadmin:reset_confirm",
        answer=AsyncMock(),
    )
    asyncio.run(bot_main.cb_game_admin(non_admin_cb, state=SimpleNamespace(clear=AsyncMock())))
    assert non_admin_cb.answer.await_args.kwargs.get("show_alert") is True

    # Test bump callback ("gadmin:bp:hero:max_hp:10") and FSM numeric input ("process_game_admin_value")
    admin_user = SimpleNamespace(id=bot_main.DEFAULT_ADMIN_ID, username=bot_main.DEFAULT_ADMIN_USERNAME)
    edit_msg = AsyncMock()
    bp_cb = SimpleNamespace(
        from_user=admin_user,
        data="gadmin:bp:hero:max_hp:10",
        message=SimpleNamespace(edit_text=edit_msg),
        answer=AsyncMock(),
    )
    asyncio.run(bot_main.cb_game_admin(bp_cb, state=SimpleNamespace(clear=AsyncMock())))
    assert game_data.get_client_game_config()["hero"]["max_hp"] == 145

    fsm_state = SimpleNamespace(
        get_data=AsyncMock(return_value={"spec": "cd:balms_6:poison", "back": "gadmin:cd:balms_6"}),
        clear=AsyncMock(),
    )
    fsm_msg = SimpleNamespace(from_user=admin_user, text="12", reply=AsyncMock())
    asyncio.run(bot_main.process_game_admin_value(fsm_msg, fsm_state))
    assert game_data.get_client_game_config()["cards"]["balms_6"]["levels"][0]["poison"] == 12
finally:
    database.save_game_overrides(orig_ov)

# Test reset_all_game_scores_keep_names on temporary isolated SQLite DB so existing players aren't wiped
import tempfile
tmp_db = Path(tempfile.gettempdir()) / f"test_reset_keep_names_{os.getpid()}.db"
tmp_db.unlink(missing_ok=True)
orig_db_path = database.DB_PATH
orig_profiles_cache = dict(database._PROFILES_CACHE)
orig_settings_cache = dict(database._SETTINGS_CACHE)
try:
    database.DB_PATH = tmp_db
    database.init_db()
    database.submit_game_run(111, "u1", "Таня Тест", 1800, 7, True, 24, 900)
    database.submit_game_run(222, "u2", "Лиза Тест", 950, 4, False, 15, 400)
    cnt = database.reset_all_game_scores_keep_names()
    assert cnt == 2
    lb_after = database.get_game_leaderboard(limit=10)
    assert len(lb_after) == 2
    assert {r["display_name"] for r in lb_after} == {"Таня Тест", "Лиза Тест"}
    assert all(r["best_score"] == 0 and r["wins_count"] == 0 and r["max_stage"] == 0 for r in lb_after)

    # Test Raid participant persistence (kent_order bound per player, cumulative kents_killed, get_all_game_player_ids, broadcast fallback)
    database.save_game_deck(333, '{"cards":[],"legendary":null}')
    assert database.get_game_deck(333) == '{"cards":[],"legendary":null}'
    assert database.get_game_run(-333) is None, "Decks must live in player_decks, not game_saves"
    rp_1 = database.get_raid_participant("sonya_syphilis", 444, create_if_missing=True, username="p4", display_name="Игрок 4")
    assert rp_1 and len(rp_1["kent_order"]) >= 15 and rp_1["kents_killed"] == 0
    rp_1_again = database.get_raid_participant("sonya_syphilis", 444)
    assert rp_1_again["kent_order"] == rp_1["kent_order"], "Player kent_order must persist identically in DB"
    sync_1 = database.sync_raid_damage("sonya_syphilis", 444, "p4", "Игрок 4", run_damage=30000, kents_killed=2, card_levels={"chair_pgvgv": 3}, extra_cards=["coffee_energy"])
    assert sync_1["kents_killed"] == 2 and sync_1["participant"]["kent_order"] == rp_1["kent_order"]
    assert sync_1["participant"]["raid_progress"]["card_levels"]["chair_pgvgv"] == 3
    sync_2 = database.sync_raid_damage("sonya_syphilis", 444, "p4", "Игрок 4", run_damage=1000, kents_killed=0)
    assert sync_2["kents_killed"] == 2, "Cumulative kents_killed must not regress when new run starts"
    assert sync_2["participant"]["raid_progress"]["card_levels"]["chair_pgvgv"] == 3, "Saved card upgrades must survive new runs"
    with sqlite3.connect(database.DB_PATH) as conn_t:
        excess_prog = json.dumps({"roulette_history": ["max_hp_15", "dmg_pct_20", "dmg_pct_20", "crit_15"], "bonuses": {}, "card_levels": {}, "extra_cards": []})
        conn_t.execute("UPDATE raid_participants SET raid_state_json = ? WHERE event_id = 'sonya_syphilis' AND user_id = 444;", (excess_prog,))
        conn_t.commit()
    rp_trimmed = database.get_raid_participant("sonya_syphilis", 444)
    assert rp_trimmed["trimmed_roulettes"] == 2 and len(rp_trimmed["raid_progress"]["roulette_history"]) == 2
    assert sum(rp_trimmed["raid_progress"]["bonuses"].values()) > 0, "Expected bonuses recomputed after excess roulette trim"
    all_uids = database.get_all_game_player_ids()
    assert set(all_uids) == {111, 222, 333, 444}, f"Expected all game UIDs merged across tables, got {all_uids}"

    database.save_message(-100999111, 1, 111, "u1")
    assert -100999111 in database.get_all_group_chat_ids()

    from aiogram.exceptions import TelegramBadRequest
    sent_calls = []
    async def mock_send(uid, txt, **kwargs):
        if kwargs.get("parse_mode", "HTML") != None and "<bad" in txt:
            raise TelegramBadRequest(method=None, message="Bad Request: can't parse entities: Unsupported start tag")
        if uid == 333:
            raise RuntimeError("Forbidden: bot blocked")
        sent_calls.append((uid, txt, kwargs.get("parse_mode", "HTML"), bool(kwargs.get("reply_markup"))))
    orig_send = bot_main.bot.send_message
    bot_main.bot.send_message = mock_send
    try:
        # Шаг 1: текст рассылки показывает ПРЕДПРОСМОТР и ждёт подтверждения (никто не получает сообщения)
        bcast_state = SimpleNamespace(
            get_data=AsyncMock(return_value={"spec": "broadcast:all", "back": "gadmin:home"}),
            update_data=AsyncMock(),
            clear=AsyncMock(),
        )
        bcast_msg = SimpleNamespace(from_user=admin_user, text="Обнова v2: урон <bad> всех!", reply=AsyncMock())
        asyncio.run(bot_main.process_game_admin_value(bcast_msg, bcast_state))
        preview_txt = bcast_msg.reply.await_args.args[0]
        assert "ПРЕДПРОСМОТР" in preview_txt, f"Expected broadcast preview, got: {preview_txt}"
        assert not sent_calls, "Broadcast must not send anything before confirmation"
        bcast_state.update_data.assert_awaited_once()
        upd_kwargs = bcast_state.update_data.await_args.kwargs
        assert upd_kwargs.get("bcast_mode") == "all" and "Обнова v2" in upd_kwargs.get("bcast_text", "")

        # Шаг 2: подтверждение (gadmin:bcast_go) запускает отправку с прогрессом
        bcast_cb = SimpleNamespace(
            data="gadmin:bcast_go",
            from_user=admin_user,
            message=SimpleNamespace(edit_text=AsyncMock()),
            answer=AsyncMock(),
        )
        bcast_state2 = SimpleNamespace(
            get_data=AsyncMock(return_value={"bcast_text": "Обнова v2: урон <bad> всех!", "bcast_mode": "all"}),
            clear=AsyncMock(),
        )
        asyncio.run(bot_main.cb_game_admin(bcast_cb, bcast_state2))
        reply_txt = "".join(
            str(c.args[0]) for c in bcast_cb.message.edit_text.await_args_list if c.args
        )
        assert "доставлено <b>3</b>" in reply_txt and "<b>1</b>" in reply_txt, f"Unexpected broadcast report: {reply_txt}"
        assert "Группы: отправлено <b>1</b>" in reply_txt, f"Expected group send count in report: {reply_txt}"
        assert any(c[0] == -100999111 and c[3] is True for c in sent_calls), "Expected group broadcast with game reply markup"
        assert any(c[2] is None for c in sent_calls), "Expected HTML parse fallback to parse_mode=None"
        assert 333 in database.get_dm_blocked_uids(), "Expected unreachable uid tracked in dm_blocked_uids"
        database.mark_dm_reachable(333)
        assert 333 not in database.get_dm_blocked_uids(), "Expected mark_dm_reachable to clear uid"
        live_st = game_data.get_client_game_config()["admin_settings"]
        assert live_st["patch_note_id"] and "Обнова v2" in live_st["patch_note_text"]
    finally:
        bot_main.bot.send_message = orig_send
finally:
    database.DB_PATH = orig_db_path
    database._PROFILES_CACHE.clear()
    database._PROFILES_CACHE.update(orig_profiles_cache)
    database._SETTINGS_CACHE.clear()
    database._SETTINGS_CACHE.update(orig_settings_cache)
    import gc
    gc.collect()
    try:
        tmp_db.unlink(missing_ok=True)
    except PermissionError:
        pass

print("[7/8] GAME ADMIN PANEL, OVERRIDES & RESET-KEEP-NAMES TESTS OK")

with sqlite3.connect(database.DB_PATH) as conn:
    conn.execute("DELETE FROM game_scores WHERE user_id = 999000222;")
    conn.execute("DELETE FROM raid_participants WHERE user_id = 999000222;")
    conn.execute("UPDATE raid_events SET current_hp = ? WHERE event_id = 'vlad_husband';", (orig_raid_hp,))
    conn.commit()
print("[8/8] DB CLEANUP OK")


# =====================================================================
# Pytest regression suite (Block 5)
# =====================================================================

def test_non_admin_rejected_on_all_callbacks_and_fsm():
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    stranger = SimpleNamespace(id=777888999, username="stranger_user")
    state_mock = SimpleNamespace(clear=AsyncMock(), set_state=AsyncMock(), update_data=AsyncMock(), get_data=AsyncMock(return_value={"target": "durman_zxz"}))

    async def _run():
        for handler, cb_data in [
            (bot_main.cb_prompt_poop_n, "prof_poop_n:durman_zxz"),
            (bot_main.cb_prompt_unpoop_n, "prof_unpoop_n:durman_zxz"),
            (bot_main.cb_preset_liza, "trg_preset_liza:durman_zxz"),
            (bot_main.cb_preset_tanya, "trg_preset_tanya:durman_zxz"),
            (bot_main.cb_bind_sticker, "bind_stk:durman_zxz"),
        ]:
            cb = SimpleNamespace(from_user=stranger, data=cb_data, message=SimpleNamespace(chat=SimpleNamespace(id=1, type="private")), answer=AsyncMock())
            await handler(cb)
            assert cb.answer.await_count == 1
            assert cb.answer.await_args.kwargs.get("show_alert") is True

        for handler, cb_data in [
            (bot_main.cb_prompt_add_trigger, "trg_add:durman_zxz"),
            (bot_main.cb_custom_count_prompt, "custom_count:poop:durman_zxz"),
            (bot_main.cb_cancel_all, "btn_cancel"),
        ]:
            cb = SimpleNamespace(from_user=stranger, data=cb_data, message=SimpleNamespace(chat=SimpleNamespace(id=1, type="private")), answer=AsyncMock())
            await handler(cb, state_mock)
            assert cb.answer.await_count == 1
            assert cb.answer.await_args.kwargs.get("show_alert") is True

        msg = SimpleNamespace(from_user=stranger, text="злобный_триггер", reply=AsyncMock())
        await bot_main.process_trigger_input(msg, state_mock)
        state_mock.clear.assert_awaited()
        msg.reply.assert_not_awaited()

    asyncio.run(_run())


def test_group_media_bypasses_handle_incoming_sticker_or_media():
    from types import SimpleNamespace

    target_handlers = [
        h for h in bot_main.dp.message.handlers
        if h.callback is bot_main.handle_incoming_sticker_or_media
    ]
    assert len(target_handlers) == 1
    handler_obj = target_handlers[0]
    group_msg = SimpleNamespace(
        chat=SimpleNamespace(id=-10012345, type="group"),
        photo=[SimpleNamespace(file_id="ph1")],
        sticker=None,
        document=None,
        animation=None,
        video_note=None,
        video=None,
    )
    private_msg = SimpleNamespace(
        chat=SimpleNamespace(id=12345, type="private"),
        photo=[SimpleNamespace(file_id="ph1")],
        sticker=None,
        document=None,
        animation=None,
        video_note=None,
        video=None,
    )

    async def _check():
        res_group, _ = await handler_obj.check(group_msg)
        res_priv, _ = await handler_obj.check(private_msg)
        assert not res_group, "Group media must NOT match handle_incoming_sticker_or_media"
        assert res_priv, "Private media must match handle_incoming_sticker_or_media"

    asyncio.run(_check())


def test_poop_and_unpoop_reply_without_username():
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    admin_user = SimpleNamespace(id=bot_main._env_admin_id(), username=bot_main._env_admin_username())
    no_un_user = SimpleNamespace(id=555666777, username=None, full_name="Без Ника")
    calls = []

    orig_get_msgs = bot_main.get_user_messages
    orig_apply = bot_main.apply_reactions
    orig_create = bot_main.create_target_profile
    created_profiles = []
    bot_main.get_user_messages = lambda chat_id, username=None, user_id=None, limit=100: (calls.append((chat_id, username, user_id, limit)) or [101, 102])
    bot_main.apply_reactions = AsyncMock(return_value=2)
    bot_main.create_target_profile = lambda u, **kw: created_profiles.append(u)
    try:
        async def _run():
            state = SimpleNamespace(clear=AsyncMock())
            status_msg = SimpleNamespace(edit_text=AsyncMock(), chat=SimpleNamespace(id=-1001, type="private"), message_id=99)
            msg = SimpleNamespace(
                from_user=admin_user,
                chat=SimpleNamespace(id=-1001, type="group"),
                text="/poop 5",
                reply_to_message=SimpleNamespace(from_user=no_un_user),
                reply=AsyncMock(return_value=status_msg),
            )
            await bot_main.cmd_poop_shortcut(msg, state)
            msg2 = SimpleNamespace(
                from_user=admin_user,
                chat=SimpleNamespace(id=-1001, type="group"),
                text="/unpoop 5",
                reply_to_message=SimpleNamespace(from_user=no_un_user),
                reply=AsyncMock(return_value=status_msg),
            )
            await bot_main.cmd_unpoop_shortcut(msg2, state)

        asyncio.run(_run())
        assert created_profiles == [], "Should not create target profile with str(user_id)"
        assert calls == [(-1001, None, 555666777, 5), (-1001, None, 555666777, 5)]
    finally:
        bot_main.get_user_messages = orig_get_msgs
        bot_main.apply_reactions = orig_apply
        bot_main.create_target_profile = orig_create


def test_matches_profile_triggers_emoji_and_laughter():
    assert bot_main.matches_profile_triggers("ого 🔥🔥🔥", ["🔥"]) is True
    assert bot_main.matches_profile_triggers("ну 💀", ["💀"]) is True
    assert bot_main.matches_profile_triggers("ахаха ну ты даешь", ["ахах"]) is True
    assert bot_main.matches_profile_triggers("хахах смешно", ["хаха"]) is True
    assert bot_main.matches_profile_triggers("ахахаха", ["хаха"]) is True
    assert bot_main.matches_profile_triggers("сахар", ["хаха"]) is False


def test_get_last_chat_for_user_ignores_dm_and_picks_latest_group():
    import tempfile

    tmp_db = Path(tempfile.gettempdir()) / f"test_last_chat_{os.getpid()}.db"
    tmp_db.unlink(missing_ok=True)
    orig_db_path = database.DB_PATH
    try:
        database.DB_PATH = tmp_db
        database.init_db()
        with sqlite3.connect(tmp_db) as conn:
            conn.execute(
                "INSERT INTO messages (chat_id, message_id, user_id, username, created_at) VALUES (?, ?, ?, ?, ?);",
                (-100111, 10, 42, "alice", "2026-01-01 10:00:00"),
            )
            conn.execute(
                "INSERT INTO messages (chat_id, message_id, user_id, username, created_at) VALUES (?, ?, ?, ?, ?);",
                (-100222, 5, 42, "alice", "2026-01-02 10:00:00"),
            )
            conn.execute(
                "INSERT INTO messages (chat_id, message_id, user_id, username, created_at) VALUES (?, ?, ?, ?, ?);",
                (42, 999, 42, "alice", "2026-01-03 10:00:00"),
            )
            conn.commit()
        assert database.get_last_chat_for_user(username="alice") == -100222
        assert database.get_last_chat_for_user(user_id=42) == -100222
    finally:
        database.DB_PATH = orig_db_path
        import gc
        gc.collect()
        try:
            tmp_db.unlink(missing_ok=True)
        except PermissionError:
            pass


def test_reset_all_game_scores_resets_endless():
    import tempfile

    tmp_db = Path(tempfile.gettempdir()) / f"test_endless_reset_{os.getpid()}.db"
    tmp_db.unlink(missing_ok=True)
    orig_db_path = database.DB_PATH
    try:
        database.DB_PATH = tmp_db
        database.init_db()
        database.submit_game_run(808, "endless_u", "Бесконечный", 3400, 0, False, 12, 1200, mode="endless", endless_wave=14)
        st = database.get_player_game_stats(808)
        assert st["endless_best_score"] == 3400 and st["endless_best_wave"] == 14
        database.reset_all_game_scores_keep_names()
        st_after = database.get_player_game_stats(808)
        assert st_after["endless_best_score"] == 0 and st_after["endless_best_wave"] == 0
    finally:
        database.DB_PATH = orig_db_path
        import gc
        gc.collect()
        try:
            tmp_db.unlink(missing_ok=True)
        except PermissionError:
            pass


def test_raid_admin_damage_and_inactive_sync():
    import tempfile

    tmp_db = Path(tempfile.gettempdir()) / f"test_raid_inactive_{os.getpid()}.db"
    tmp_db.unlink(missing_ok=True)
    orig_db_path = database.DB_PATH
    try:
        database.DB_PATH = tmp_db
        database.init_db()
        # Архивный Владосос: для проверки админ-урона временно возвращаем ивент в активные.
        database.set_event_status("vlad_husband", "active")
        database.sync_raid_damage("vlad_husband", 701, "r1", "Рейдер", run_damage=5000, kents_killed=1)
        database.admin_set_raid_participant_damage("vlad_husband", 701, 12345)
        part = database.get_raid_participant("vlad_husband", 701)
        assert part["best_run_damage"] == 12345 and part["total_damage"] == 12345

        database.update_raid_event("vlad_husband", active=False)
        res = database.sync_raid_damage("vlad_husband", 701, "r1", "Рейдер", run_damage=99999, kents_killed=3)
        assert res["delta"] == 0
        part_after = database.get_raid_participant("vlad_husband", 701)
        assert part_after["total_damage"] == 12345 and part_after["kents_killed"] == 1
    finally:
        database.DB_PATH = orig_db_path
        import gc
        gc.collect()
        try:
            tmp_db.unlink(missing_ok=True)
        except PermissionError:
            pass


def test_all_cards_rebuild_texts_and_crit_turns():
    cfg_scaled = game_data.get_client_game_config({"multipliers": {"player_dmg": 1.5}})
    assert len(cfg_scaled["cards"]) == 68
    assert "crit_turns" in cfg_scaled["cards"]["true_crime"]["levels"][0]
    assert "crit_buff" not in cfg_scaled["cards"]["true_crime"]["levels"][0]
    assert "1/бой" in cfg_scaled["cards"]["biysk_bar"]["short_desc"]
    assert "(1 раз за бой)" in cfg_scaled["cards"]["biysk_bar"]["desc"]
    assert "20% крит" in cfg_scaled["cards"]["cassette_rewind"]["short_desc"]
    assert "дебаффы" in cfg_scaled["cards"]["leg_iron_sisterhood"]["desc"]
    assert "дебаффов" not in cfg_scaled["cards"]["leg_iron_sisterhood"]["desc"]
    # Kitchen knife scaled by 1.5x (9 -> 14)
    expected_kk = game_data._scale_stat_positive(game_data.CARDS["kitchen_knife"]["levels"][0]["dmg"], 1.5)
    assert cfg_scaled["cards"]["kitchen_knife"]["levels"][0]["dmg"] == expected_kk
    assert f"{expected_kk} пробив" in cfg_scaled["cards"]["kitchen_knife"]["short_desc"]


def test_http_api_anticheat_xss_and_maintenance():
    async def _run():
        app = web.Application()
        app.router.add_get("/logs", bot_main.logs_endpoint)
        app.router.add_post("/api/game/score", bot_main.game_score_api)
        app.router.add_post("/api/game/raid/hit", bot_main.game_raid_hit_api)
        async with TestClient(TestServer(app)) as client:
            tok = game_data.sign_game_token({"uid": 999000333, "un": "u333", "fn": "<script>alert(1)</script>"})
            # NaN/bad values should not crash
            r_nan = await client.post("/api/game/score", json={"token": tok, "score": float("nan") if False else "NaN", "stage": -5, "turns": "abc", "damage": -100, "mode": "hacked"})
            assert r_nan.status == 200
            d_nan = await r_nan.json()
            assert d_nan["ok"] is True

            r_hit = await client.post("/api/game/raid/hit", json={"token": tok, "dmg": "NaN"})
            assert r_hit.status == 200

            # Maintenance blocks non-admin mutating requests
            orig_ov = database.get_game_overrides()
            try:
                ov_m = dict(orig_ov or {})
                ov_m.setdefault("settings", {})["maintenance"] = True
                database.save_game_overrides(ov_m)
                r_maint = await client.post("/api/game/score", json={"token": tok, "score": 100})
                assert r_maint.status == 503
            finally:
                database.save_game_overrides(orig_ov)

            # LOG_SECRET auth + token redaction
            orig_log_secret = os.environ.get("LOG_SECRET")
            os.environ["LOG_SECRET"] = "secret_log_key_123"
            try:
                r_no = await client.get("/logs")
                assert r_no.status == 403
                r_ok = await client.get("/logs?token=secret_log_key_123")
                assert r_ok.status == 200
                bot_main.logging.info(f"leaked {bot_main.TOKEN}")
                r_red = await client.get("/logs?token=secret_log_key_123")
                txt_red = await r_red.text()
                assert bot_main.TOKEN not in txt_red
            finally:
                if orig_log_secret is None:
                    os.environ.pop("LOG_SECRET", None)
                else:
                    os.environ["LOG_SECRET"] = orig_log_secret

    asyncio.run(_run())
    with sqlite3.connect(database.DB_PATH) as conn:
        conn.execute("DELETE FROM game_scores WHERE user_id = 999000333;")
        conn.commit()


def test_admin_env_priority_and_username_validation():
    assert bot_main._normalize_target_username("@Valid_User_1") == "valid_user_1"
    assert bot_main._normalize_target_username("bad:user") is None
    assert bot_main._normalize_target_username("bad user") is None
    assert bot_main._normalize_target_username("a" * 33) is None

    orig_id = os.environ.get("ADMIN_ID")
    orig_un = os.environ.get("ADMIN_USERNAME")
    os.environ["ADMIN_ID"] = "11223344"
    os.environ["ADMIN_USERNAME"] = "env_boss"
    try:
        adm = bot_main.get_admin_data()
        assert adm["id"] == 11223344 and adm["username"] == "env_boss"
    finally:
        if orig_id is None:
            os.environ.pop("ADMIN_ID", None)
        else:
            os.environ["ADMIN_ID"] = orig_id
        if orig_un is None:
            os.environ.pop("ADMIN_USERNAME", None)
        else:
            os.environ["ADMIN_USERNAME"] = orig_un


def test_raid_user_locks_eviction_overflow():
    import threading

    orig_locks = dict(database._RAID_USER_LOCKS)
    held_started = threading.Event()
    release_held = threading.Event()

    def _hold():
        lk = database._get_raid_user_lock(1000001)
        with lk:
            held_started.set()
            release_held.wait(timeout=5)

    t = threading.Thread(target=_hold, daemon=True)
    t.start()
    assert held_started.wait(timeout=2)
    try:
        for i in range(2005):
            database._get_raid_user_lock(2000000 + i)
        new_lk = database._get_raid_user_lock(9999999)
        assert new_lk is not None
        assert 1000001 in database._RAID_USER_LOCKS, "Held lock must not be evicted"
        assert len(database._RAID_USER_LOCKS) <= 1600
    finally:
        release_held.set()
        t.join(timeout=2)
        with database._RAID_LOCK_GUARD:
            database._RAID_USER_LOCKS.clear()
            database._RAID_USER_LOCKS.update(orig_locks)


def test_leaderboard_meta_tie_breakers_match_leaderboard():
    import tempfile
    import gc

    tmp_db = Path(tempfile.gettempdir()) / f"test_lb_meta_ties_{os.getpid()}.db"
    tmp_db.unlink(missing_ok=True)
    orig_db_path = database.DB_PATH
    try:
        database.DB_PATH = tmp_db
        database.init_db()
        # Same best_score=1000, wins_count=1, different best_turns (15 vs 20) and max_stage/user_id
        database.submit_game_run(10, "u10", "P10", 1000, 8, True, 20, 500)
        database.submit_game_run(11, "u11", "P11", 1000, 8, True, 15, 500)
        database.submit_game_run(12, "u12", "P12", 1000, 8, True, 15, 500)
        database.submit_game_run(13, "u13", "P13", 1200, 8, True, 25, 600)

        lb = database.get_game_leaderboard(limit=10)
        assert [r["user_id"] for r in lb] == [13, 11, 12, 10]
        for idx, row in enumerate(lb, 1):
            meta = database.get_game_leaderboard_meta(row["user_id"])
            assert meta["total_players"] == 4
            assert meta["player_rank"] == idx
    finally:
        database.DB_PATH = orig_db_path
        gc.collect()
        try:
            tmp_db.unlink(missing_ok=True)
        except PermissionError:
            pass
