import asyncio
import json
import os
import py_compile
import re
import sqlite3
import subprocess
import sys
from pathlib import Path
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
assert len(cfg["bosses"]) == 8
assert len(cfg["cards"]) == 30, f"Expected 30 cards, got {len(cfg['cards'])}"
leg_cards = [c for c in cfg["cards"].values() if c.get("rarity") == "legendary"]
assert len(leg_cards) == 5 and all(c.get("cooldown") == 5 for c in leg_cards), "Expected 5 legendary cards with 5-turn CD"
assert [b["rating"] for b in cfg["bosses"]] == [1, 3, 4, 5, 8, 8, 9, 10]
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
assert len(all_creep_ids) == 16 and len(cfg["story"]["creeps"]) == 16
creep_mechs = {cr["mechanic"]["id"] for b in cfg["bosses"] for cr in b["creeps"]}
assert len(creep_mechs) == 16, f"Expected 16 unique creep mechanics, got {len(creep_mechs)}"
raid_boss = cfg["raid_event"]["boss"]
assert raid_boss.get("antistun") is True, "Expected Владосос antistun=True"
phase_mechs = []
for ph in raid_boss["phases"]:
    mechs = ph.get("mechanics", [])
    assert len(mechs) == 3, f"Expected 3 mechanics in raid phase {ph.get('phase')}, got {len(mechs)}"
    assert len(ph.get("barks", [])) >= 3, f"Expected barks in raid phase {ph.get('phase')}"
    phase_mechs.extend(m["id"] for m in mechs)
assert len(set(phase_mechs)) == 15, f"Expected 15 distinct phase mechanics across 5 phases, got {len(set(phase_mechs))}"
assert all(len(k.get("barks", [])) >= 3 for k in cfg["raid_event"]["kents"]), "Expected barks on all 5 raid kents"
assert cfg["raid_event"].get("story_order") == ["intro", "phase_1", "phase_2", "phase_3", "phase_4", "phase_5"]
for sk in ["intro", "phase_1", "phase_2", "phase_3", "phase_4", "phase_5", "epilogue"]:
    assert len(cfg["raid_event"]["story"][sk]["lines"]) >= 3, f"Missing raid story lines for {sk}"
print("[3/6] UTF-8, NO BEKO, 16 CREEPS & 15 RAID MECHANICS + STORY OK")

# 4. Verify JavaScript syntax & E2E logic if Node is available
node_check = subprocess.run(["where", "node"], capture_output=True, text=True)
if node_check.returncode == 0:
    for jsf in ["static/game/sfx.js", "static/game/game.js"] + [f"static/game/js/{m}" for m in ["state_vfx.js", "story_dossier.js", "deck.js", "raid.js", "battle.js", "profile_tree.js", "shop_cases.js", "boot.js"]]:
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
    onclick: null
  };
}
ids.forEach(id => elements[id] = makeEl(id));
const listeners = {};
const timers = [];
const cfgJson = JSON.parse(fs.readFileSync(process.argv[1], 'utf8'));
const context = {
  console, setTimeout: (fn, ms) => { timers.push(ms); if (typeof fn === 'function') fn(); return 1; }, clearTimeout: () => {},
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
for (const mf of ['state_vfx.js', 'story_dossier.js', 'deck.js', 'raid.js', 'battle.js', 'profile_tree.js', 'shop_cases.js', 'boot.js']) { vm.runInNewContext(fs.readFileSync('static/game/js/' + mf, 'utf8'), context); }
(async () => {
  await listeners['DOMContentLoaded']();
  assert.strictEqual(elements['dossier-list'].children.length, 8);
  assert.strictEqual(elements['story-chronicle-list'].children.length, 10);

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

  // Check story screen from menu and tutorial button launching Stage 1 with live coach marks
  elements['btn-story'].onclick();
  assert.ok(elements['screen-story'].classList.contains('active'));
  elements['btn-home'].onclick();
  assert.ok(elements['screen-menu'].classList.contains('active'));

  // Check Deck Builder button opens screen-deckbuilder with all 30 cards
  elements['btn-deckbuilder'].onclick();
  assert.ok(elements['screen-deckbuilder'].classList.contains('active'));
  assert.strictEqual(elements['deckbuilder-list'].children.length, 30);
  elements['btn-home'].onclick();
  assert.ok(elements['screen-menu'].classList.contains('active'));

  // 1) Click PLAY ("btn-start-run"): prologue dialogue between girls opens before Stage 1 battle
  elements['btn-start-run'].onclick();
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
  assert.ok(elements['hero-portrait-box'].classList.contains('anime-hero-dash') || timers.includes(380) || timers.includes(460) || timers.includes(580) || timers.includes(600), 'Expected anime pixel combat VFX');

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
  assert.ok(timers.includes(1900), 'Expected 1900ms ally cut-in timer');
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
  assert.ok(elements['preview-desc'].textContent.includes('28'));
  assert.ok(elements['btn-play-selected'].disabled);
  elements['btn-cancel-selected'].onclick();
  assert.ok(elements['card-preview'].classList.contains('hidden'));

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
  elements['modal-ally-skills'].children[1].onclick();

  // Toggle help button in battle
  elements['btn-help'].onclick();
  assert.ok(!elements['tut-coach'].classList.contains('hidden'));
  elements['btn-help'].onclick();
  assert.ok(elements['tut-coach'].classList.contains('hidden'));

  // 1) Defeat Creep 1 (Душнила), check creep reward + card selection/upgrade -> Creep 2 (Адвокат Вани)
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
  assert.ok(elements['boss-name'].textContent.includes('Адвокат'));
  assert.ok(!elements['modal-story'].classList.contains('hidden'), 'Expected story modal for Creep 2!');
  assert.ok(elements['story-modal-title'].textContent.includes('Адвокат'));
  elements['btn-story-skip'].onclick();
  assert.ok(elements['modal-story'].classList.contains('hidden'));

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
      if (elements['modal-ally-skills'].children.length === 3) {
        // 3/3 Ult unlocked! First option in modal is ally ult
        elements['modal-ally-skills'].children[0].onclick();
        lizaUltTriggered = true;
        assert.ok(elements['hero-statuses'].innerHTML.includes('Депрессия'));
      } else {
        elements['modal-ally-skills'].children[0].onclick();
      }
    }
    if (elements['btn-ult'].classList.contains('ult-ready') && lizaUltTriggered) break;
    if (!elements['screen-reward'].classList.contains('active')) await elements['btn-end-turn'].onclick();
    if (elements['screen-reward'].classList.contains('active')) break;
  }
  assert.ok(lizaUltTriggered, 'Expected Liza 3/3 ult "Снова дать Кириллу" to unlock & trigger');
  if (!elements['screen-reward'].classList.contains('active')) {
    if (elements['btn-ult'].classList.contains('ult-ready')) {
      elements['btn-ult'].onclick();
      assert.ok(elements['ult-fx-desc'].textContent.includes('сквозь броню'));
      assert.ok(timers.includes(1150), 'Expected 1150ms Ult FX timer');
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
  const stage8Chronicle = elements['story-chronicle-list'].children[8].innerHTML;
  assert.ok(stage8Chronicle.includes('Охранник Его Понтов') && stage8Chronicle.includes('Штаб Отмазок'));
  assert.ok(!stage8Chronicle.toLowerCase().includes('беко'));
  console.log('NODE_E2E_OK');
})();
"""
    cfg_tmp = Path(r"C:\Users\Rusla\.gemini\antigravity\brain\beb8f421-af4c-4786-96fa-96c617f04260\scratch\_e2e_cfg.json")
    cfg_tmp.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    e2e = subprocess.run(["node", "-e", node_e2e, str(cfg_tmp)], capture_output=True, text=True)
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
    onclick: null
  };
}
ids.forEach(id => elements[id] = makeEl(id));
const listeners = {};
const cfgJson = JSON.parse(fs.readFileSync(process.argv[1], 'utf8'));
let serverRaid = { event_id: 'vlad_husband', active: true, title: 'Бывший Муж Риты', boss_name: 'Владосос', max_hp: 500000, current_hp: 440000 }; // 12% down -> bracket 2!
let serverPart = { user_id: 1, kents_killed: 0, best_run_damage: 0, total_damage: 0, kent_order: [1, 3, 0, 2, 4, 1, 3, 0, 2, 4, 1, 3, 0, 2, 4, 1, 3, 0, 2, 4] };
let serverLb = [
  { rank: 1, user_id: 10, display_name: 'Топ1', username: 't1', total_damage: 120000, best_run_damage: 60000, kents_killed: 8 },
  { rank: 2, user_id: 20, display_name: 'Топ2', username: 't2', total_damage: 80000, best_run_damage: 45000, kents_killed: 5 },
  { rank: 3, user_id: 30, display_name: 'Топ3', username: 't3', total_damage: 50000, best_run_damage: 25000, kents_killed: 3 }
];
const context = {
  console, setTimeout: (fn) => { if (typeof fn === 'function') fn(); return 1; }, clearTimeout: () => {},
  URLSearchParams: class { get(){ return 'tok'; } },
  _hitCalls: 0,
  _rouletteCalls: 0,
  fetch: async (url, opts) => {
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
for (const mf of ['state_vfx.js', 'story_dossier.js', 'deck.js', 'raid.js', 'battle.js', 'profile_tree.js', 'shop_cases.js', 'boot.js']) { vm.runInNewContext(fs.readFileSync('static/game/js/' + mf, 'utf8'), context); }
(async () => {
  await listeners['DOMContentLoaded']();
  // 1) Behind player (kents_killed=0 vs bracket 2) enters Raid -> shows intro story -> tutorial -> immediately faces kent_order[0] (index 1 = Лёша)!
  await elements['btn-raid-event'].onclick();
  assert.ok(!elements['modal-story'].classList.contains('hidden'), 'Expected Raid intro story on first entry');
  assert.ok(elements['story-modal-title'].textContent.includes('Хаванов'), 'Expected Хаванов in Raid intro title');
  elements['btn-story-skip'].onclick();
  if (!elements['modal-raid-tut'].classList.contains('hidden')) elements['btn-raid-tut-go'].onclick();
  assert.ok(elements['screen-battle'].classList.contains('active'));
  assert.strictEqual(elements['boss-name'].textContent, 'Лёша');

  // 2) Turn 1 without allies -> ally idle bonus rises to +2%! Calling Rita drops it to 0%!
  await elements['btn-end-turn'].onclick();
  assert.ok(elements['hero-statuses'].innerHTML.includes('Без подруг +2%'), 'Expected +2% idle bonus after unused turn');
  elements['btn-ally-rita'].onclick();
  elements['modal-ally-skills'].children[0].onclick();
  assert.ok(!elements['hero-statuses'].innerHTML.includes('Без подруг'), 'Expected ally idle bonus reset to 0% after calling Rita');

  // 3) Defeat Kent #1 (Лёша, 220 HP) -> triggers Roulette -> claim -> Reward screen -> pick card -> Vlad battle!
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
  assert.strictEqual(elements['boss-name'].textContent, 'Владосос');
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
  const pickBtn = elements['reward-options'].children.find(b => !b.className.includes('reward-upgrade') && (b.innerHTML || '').includes('+Карта:')) || elements['reward-options'].children[elements['reward-options'].children.length - 1];
  pickBtn.onclick();
  assert.strictEqual(elements['boss-name'].textContent, 'Женя', 'Expected Kent #2 after 5 Vlad turns + card choice');

  // 5) Defeat Kent #2 -> Roulette -> Reward -> Vlad (now caught up: 2 == bracket 2!)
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
  assert.strictEqual(elements['boss-name'].textContent, 'Владосос');
  assert.strictEqual(serverPart.kents_killed, 2);

  // 6) Verify picking a +Карта during caught-up 5-turn reward enters drawPile immediately!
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
  const beforeTxt = elements['deck-counts'].textContent;
  const sumCounts = (s) => { const m = s.match(/(\d+)\s*\|\s*Сброс:\s*(\d+)/); return m ? (+m[1] + +m[2]) : -1; };
  const newCardOpt = elements['reward-options'].children.find(b => (b.innerHTML || '').includes('+Карта:'));
  if (newCardOpt) {
    newCardOpt.onclick();
    assert.strictEqual(elements['boss-name'].textContent, 'Владосос');
    assert.ok(sumCounts(elements['deck-counts'].textContent) > sumCounts(beforeTxt), 'Expected new raid card added into drawPile immediately');
  } else {
    elements['reward-options'].children[0].onclick();
  }

  // 7) Caught-up: another player drops Vlad 5% mid-run -> after end of turn Kent #3 (kent_order[2] = index 0 = Жора) spawns!
  serverRaid.current_hp = 420000; // 16% lost -> bracket 3!
  await elements['btn-end-turn'].onclick();
  assert.strictEqual(elements['boss-name'].textContent, 'Жора', 'Expected world 5% drop to spawn Kent at end of turn');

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
  serverRaid.current_hp = 440000;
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
  assert.ok(elements['screen-battle'].classList.contains('active') && elements['boss-name'].textContent === 'Владосос', 'Expected Vlad battle after catch-up spins complete');
  console.log('RAID_E2E_OK');
})();
"""
    e2e_raid = subprocess.run(["node", "-e", node_raid_e2e, str(cfg_tmp)], capture_output=True, text=True)
    cfg_tmp.unlink(missing_ok=True)
    assert e2e_raid.returncode == 0 and "RAID_E2E_OK" in e2e_raid.stdout, f"Node Raid E2E failed: {e2e_raid.stdout} {e2e_raid.stderr}"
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
        assert len(d["game"]["bosses"]) == 8

        bad = await client.post("/api/game/score", json={"token": "bad", "score": 9999})
        assert bad.status == 403

        bad_json = await client.post("/api/game/score", data="not json")
        assert bad_json.status == 400

        ok_r = await client.post("/api/game/score", json={"token": tok, "score": 2500, "stage": 8, "won": True, "turns": 35, "damage": 1200})
        assert ok_r.status == 200
        ok_d = await ok_r.json()
        assert ok_d["ok"] and ok_d["stats"]["best_score"] == 2500 and ok_d["stats"]["wins_count"] == 1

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
assert len(kb.inline_keyboard) == 2
assert kb.inline_keyboard[0][0].callback_game is not None, "Row 0 col 0 must be callback_game per Telegram spec"
assert kb.inline_keyboard[1][0].callback_data == "game_leaderboard"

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
    iq_default = SimpleNamespace(from_user=SimpleNamespace(id=999000222), query="", answer=ans_default)
    await bot_main.inline_game_query(iq_default)
    ans_default.assert_awaited_once()
    kw = ans_default.await_args.kwargs
    assert kw["results"][0].type == "game"
    assert len(kw["results"][0].reply_markup.inline_keyboard) == 2
    assert kw["results"][0].reply_markup.inline_keyboard[1][0].callback_data == "game_leaderboard"
    assert kw["results"][1].type == "article"
    assert kw["results"][1].reply_markup.inline_keyboard[0][0].callback_data == "game_leaderboard_tab:global"
    assert kw["results"][1].reply_markup.inline_keyboard[0][1].callback_data == "game_leaderboard_tab:endless"
    assert kw["results"][1].reply_markup.inline_keyboard[0][2].callback_data == "game_leaderboard_tab:raid"
    assert kw["results"][1].reply_markup.inline_keyboard[1][0].callback_data == "game_leaderboard_refresh:global"
    assert kw["is_personal"] is True

    # Inline query "топ" order: Leaderboard article first
    ans_top = AsyncMock()
    iq_top = SimpleNamespace(from_user=SimpleNamespace(id=999000222), query="топ", answer=ans_top)
    await bot_main.inline_game_query(iq_top)
    assert ans_top.await_args.kwargs["results"][0].type == "article"

    # Inline card callback (callback.message is None) -> show_alert=True, no crash!
    cb_ans_inline = AsyncMock()
    cb_inline = SimpleNamespace(
        from_user=SimpleNamespace(id=999000222),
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
        from_user=SimpleNamespace(id=999000222),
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
        from_user=SimpleNamespace(id=999000222),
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
            from_user=SimpleNamespace(id=999000222),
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
    rp_1 = database.get_raid_participant("vlad_husband", 444, create_if_missing=True, username="p4", display_name="Игрок 4")
    assert rp_1 and len(rp_1["kent_order"]) >= 19 and rp_1["kents_killed"] == 0
    rp_1_again = database.get_raid_participant("vlad_husband", 444)
    assert rp_1_again["kent_order"] == rp_1["kent_order"], "Player kent_order must persist identically in DB"
    sync_1 = database.sync_raid_damage("vlad_husband", 444, "p4", "Игрок 4", run_damage=30000, kents_killed=2, card_levels={"chair_pgvgv": 3}, extra_cards=["coffee_energy"])
    assert sync_1["kents_killed"] == 2 and sync_1["participant"]["kent_order"] == rp_1["kent_order"]
    assert sync_1["participant"]["raid_progress"]["card_levels"]["chair_pgvgv"] == 3
    sync_2 = database.sync_raid_damage("vlad_husband", 444, "p4", "Игрок 4", run_damage=1000, kents_killed=0)
    assert sync_2["kents_killed"] == 2, "Cumulative kents_killed must not regress when new run starts"
    assert sync_2["participant"]["raid_progress"]["card_levels"]["chair_pgvgv"] == 3, "Saved card upgrades must survive new runs"
    with sqlite3.connect(database.DB_PATH) as conn_t:
        excess_prog = json.dumps({"roulette_history": ["max_hp_15", "dmg_pct_20", "dmg_pct_20", "crit_15"], "bonuses": {}, "card_levels": {}, "extra_cards": []})
        conn_t.execute("UPDATE raid_participants SET raid_state_json = ? WHERE event_id = 'vlad_husband' AND user_id = 444;", (excess_prog,))
        conn_t.commit()
    rp_trimmed = database.get_raid_participant("vlad_husband", 444)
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
        bcast_state = SimpleNamespace(get_data=AsyncMock(return_value={"spec": "broadcast:all", "back": "gadmin:home"}), clear=AsyncMock())
        bcast_msg = SimpleNamespace(from_user=admin_user, text="Обнова v2: урон <bad> всех!", reply=AsyncMock())
        asyncio.run(bot_main.process_game_admin_value(bcast_msg, bcast_state))
        reply_txt = bcast_msg.reply.await_args.args[0]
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


def test_all_30_cards_rebuild_texts_and_crit_turns():
    cfg_scaled = game_data.get_client_game_config({"multipliers": {"player_dmg": 1.5}})
    assert len(cfg_scaled["cards"]) == 30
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
