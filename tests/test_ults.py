"""Патч 2.1, блок F: 12 ульт по лору (6 ГГ + 6 напарников).

Раннер: реальный static/game/js/battle.js в Node-VM с заглушками DOM/UI.
Данные героев и напарников подставляются из game_data/heroes.py (единый источник).
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

BOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BOT_DIR))

import game_data  # noqa: E402

HARNESS = r"""
const fs = require('fs');
const vm = require('vm');

const ctx = {
  console,
  JSON,
  Math: Object.create(Math),
  setTimeout: (fn) => { if (typeof fn === 'function') fn(); return 1; },
  clearTimeout: () => {},
  window: {
    GameSFX: { bossHit() {}, shield() {}, heal() {} },
    // Заглушка сцены автомата: фиксируем busy/фактические исходы и держим колбэки в state.
    GameStateVFX: {
      onUltApplied() {},
      playJenyaSlot(data, opts) {
        const s = ctx.state;
        s.__slotCall = { busy: !!s.busy, data: JSON.parse(JSON.stringify(data)) };
        s.__slotDone = () => { opts && opts.onDone && opts.onDone(); };
        s.__slotCancel = () => { opts && opts.onCancel && opts.onCancel(); };
        return { cancel() { s.__slotCancel(); } };
      },
      playUltScene(data, opts) {
        const s = ctx.state;
        s.__ultCall = { kind: data && data.kind, busy: !!s.busy, data: JSON.parse(JSON.stringify(data)) };
        s.__ultDone = () => { opts && opts.onDone && opts.onDone(); };
        s.__ultCancel = () => { opts && opts.onCancel && opts.onCancel(); };
        // Гоняем сцену как мгновенную: механика и busy уже выставлены до вызова.
        if (opts && opts.onDone) opts.onDone();
        return { cancel() { s.__ultCancel(); } };
      }
    }
  }
};
const el = () => ({
  classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
  style: {}, dataset: {}, children: [], innerHTML: '', textContent: '',
  addEventListener() {}, appendChild() {}, remove() {}, onclick: null, disabled: false, src: '',
  querySelector() { return el(); }
});
ctx.document = {
  getElementById: () => el(), createElement: () => el(), querySelectorAll: () => [],
  addEventListener() {}, body: el(), documentElement: el()
};
ctx.window.document = ctx.document;
ctx.window.addEventListener = () => {};
const prelude = [
  'function $(id){ return window.document.getElementById(id); }',
  'function spawnFloat(){} function spawnSticker(){} function playAnimeFX(){} function sfx(){} function logMsg(){}',
  'function triggerAnim(){} function shakeBoss(){} function shakeApp(){} function flashScreenOverlay(){}',
  'function showAllyCutin(){} function playChairFlurry(){} function playUltStyle(){}',
  'function advanceTutorial(){} function closeTutorial(){} function finishRun(){}',
  'function openSettingsModal(){} function closeSettingsModal(){} function syncSettingsUI(){} function startRaidRun(){} function saveCurrentDeckAsPreset(){} function cycleHandSort(){}',
  'function openRewardScreen(){} function submitScoreToServer(){} function saveRunProgress(){}',
  'function saveUiPrefs(){} function sortHandCards(){} function shuffle(a){ return a || []; }',
  'function playHandDiscard(){} function maybeSpawnEnemyBark(){}',
  'function getItemEffect(){ return 0; }',
  'function getBossMechVal(){ return null; }',
  'function tryStunBoss(b){ if (!b || b.hp <= 0) return false; if (b.antistun && b.stunImmuneTurns > 0) return false; b.stunned = true; return true; }',
  'function escHtml(s){ return String(s == null ? "" : s); }',
  'function ico(){ return ""; }',
  'function applyBossDamageAndSync(b, dmg){ state.totalDamage = (state.totalDamage || 0) + dmg; b.hp = Math.max(0, b.hp - dmg); }',
  'CONFIG = { items: [], cards: {}, summons: {}, synergies: [], heroes: __HEROES__, allies: __ALLIES__ };',
  'META = { talents: { computed_stats: {} }, allies: { liza:{level:10}, rita:{level:10}, tanya:{level:10}, artem:{level:10}, jenya:{level:10}, ruslan:{level:10} } };'
].join('\n');
const battleSrc = fs.readFileSync('static/game/js/battle.js', 'utf8');
const cut = battleSrc.search(/^\$\("btn-help"\)/m);
vm.runInNewContext(prelude + '\n' + battleSrc.slice(0, cut > 0 ? cut : battleSrc.length), ctx);
vm.runInNewContext('renderBattle = function(){};', ctx);

const run = (code) => vm.runInNewContext(code, ctx);
const out = {};

function reset(over) {
  const boss = {
    id: 'test_boss', name: 'Б', hp: 1000, max_hp: 1000, block: 0, poison: 0, burn: 0, burnTurns: 0,
    frostTurns: 0, atkBonus: 0, tempAtkBonus: 0, penalty: 0, phaseTurn: 0, vulnTurns: 0, evadeTurns: 0,
    stunned: false, mechanics: [], rating: 1, isCreep: false, moveIndex: 0,
    moves: [{ type: 'attack', dmg: 0 }], nextMove: { type: 'attack', dmg: 0 },
    buffBanTurns: 0, fineTurns: 0, antistun: false, stunImmuneTurns: 0
  };
  const hero = {
    hp: 100, maxHp: 100, block: 0, poison: 0, burn: 0, burnTurns: 0, frostTurns: 0, rage: 0, combo: 0,
    healCut: false, energy: 3, maxEnergy: 3, energyPenaltyNext: 0, bonusEnergyNext: 0, handPenaltyNext: 0,
    critBuffTurns: 0, critBuffPct: 0, heroDmgBuffTurns: 0, heroDmgBuffPct: 0, atkTransfer: 0,
    reviveCharge: 0, reviveUsed: false, skipEnemyTurn: 0, depressionTurns: 0, vulnerableTurns: 0,
    reflectTurns: 0, evadeTurns: 0, debuffImmuneTurns: 0
  };
  const allies = {};
  ['liza', 'rita', 'tanya', 'artem', 'jenya', 'ruslan'].forEach((id) => { allies[id] = { cd: 0, uses: 0, ultReady: true }; });
  const base = {
    mode: 'story', heroId: 'tanya', totalDamage: 0, battleTurn: 1, busy: false,
    boss, hero, allies, activeAllies: Object.keys(allies),
    hand: [], drawPile: [], discardPile: [], summons: [], enemySummons: [],
    __ultCall: null, __slotCall: null
  };
  if (over) {
    Object.keys(over).forEach((k) => {
      if (k === 'boss') Object.assign(boss, over.boss);
      else if (k === 'hero') Object.assign(hero, over.hero);
      else base[k] = over[k];
    });
  }
  ctx.state = base;
  return base;
}

let defRand = ctx.Math.random;
function setRand(vals) {
  const q = vals.slice();
  ctx.Math.random = () => (q.length ? q.shift() : 0.9);
}
function clearRand() { ctx.Math.random = defRand; }

const cast = (hid) => { run('state.heroId = ' + JSON.stringify(hid) + '; state.hero.rage = 100;'); run('triggerUlt()'); };
const castAlly = (aid, skill) => run("executeAllySkill('" + aid + "', '" + skill + "')");
const endTurn = () => vm.runInNewContext('endTurn()', ctx);

(async () => {
  // 1. Таня: 4 нарастающих удара 9/12/15/18, без эффектов.
  reset();
  setRand(Array(40).fill(0.9));
  cast('tanya');
  out.tanyaBase = { dmg: run('state.totalDamage'), rage: run('state.hero.rage') };

  // 1b. Таня: каждый удар роллит свой эффект (стан/ожог/уязвимость/раскол).
  reset({ boss: { block: 20, hp: 10000, max_hp: 10000 } });
  setRand([0.0, 0.0, 0.0, 0.25, 0.0, 0.5, 0.0, 0.75]);
  cast('tanya');
  out.tanyaFx = {
    stunned: run('state.boss.stunned'),
    burn: run('state.boss.burn'),
    vuln: run('state.boss.vulnTurns'),
    block: run('state.boss.block'),
    atk: run('state.boss.atkBonus')
  };
  clearRand();

  // 2. Рита: Стан + кража Щита и усиления АТК.
  reset({ boss: { block: 30, atkBonus: 5, tempAtkBonus: 2 } });
  setRand([0.9]);
  cast('rita');
  out.ritaSteal = {
    stunned: run('state.boss.stunned'),
    bossBlock: run('state.boss.block'),
    bossAtk: run('state.boss.atkBonus'),
    bossTemp: run('state.boss.tempAtkBonus'),
    heroBlock: run('state.hero.block'),
    transfer: run('state.hero.atkTransfer'),
    dmgBuffTurns: run('state.hero.heroDmgBuffTurns')
  };

  // 2b. Рита: пустой каст -> компенсация +15% на 2 хода.
  reset();
  setRand([0.9]);
  cast('rita');
  await endTurn();
  out.ritaComp = {
    pct: run('state.hero.heroDmgBuffPct'),
    turns: run('state.hero.heroDmgBuffTurns'),
    transfer: run('state.hero.atkTransfer'),
    hit: run('dealDamageToBoss(10, { direct: true, canCrit: false })')
  };
  clearRand();

  // 3. Лиза: 50% текущего Щита + хил 50%.
  reset({ boss: { block: 40 }, hero: { hp: 50 } });
  cast('liza');
  out.lizaShield = { dmg: run('state.totalDamage'), block: run('state.boss.block'), hp: run('state.hero.hp') };

  // 3b. Лиза: без Щита — 18 урона и хил 9.
  reset({ hero: { hp: 50 } });
  cast('liza');
  out.lizaNoShield = { dmg: run('state.totalDamage'), hp: run('state.hero.hp') };

  // 4. Артём: полный игнор хода врага + +50% урона в свой следующий ход.
  reset({ boss: { nextMove: { type: 'poison', dmg: 20, poison: 5 } } });
  cast('artem');
  out.artemCast = {
    skip: run('state.hero.skipEnemyTurn'),
    pct: run('state.hero.heroDmgBuffPct'),
    turns: run('state.hero.heroDmgBuffTurns')
  };
  await endTurn();
  out.artemTurn = {
    hp: run('state.hero.hp'),
    poison: run('state.hero.poison'),
    turns: run('state.hero.heroDmgBuffTurns'),
    hit: run('dealDamageToBoss(10, { direct: true, canCrit: false })')
  };

  // 5. Женя: джекпот — все три барабана «Урон» -> 18 (6x3, без доп. урона).
  reset();
  setRand([0.0, 0.0, 0.0]);
  cast('jenya');
  out.jenyaJackpotDmg = run('state.totalDamage');

  // 5b. Женя: джекпот «Щит» -> +18 Щита.
  reset();
  setRand([0.2, 0.2, 0.2]);
  cast('jenya');
  out.jenyaJackpotShield = run('state.hero.block');

  // 5c. Женя: джекпот «Яд» -> +12 стаков; «Ожог» -> 4 (max-семантика).
  reset();
  setRand([0.4, 0.4, 0.4]);
  cast('jenya');
  out.jenyaJackpotPoison = run('state.boss.poison');
  reset();
  setRand([0.6, 0.6, 0.6]);
  cast('jenya');
  out.jenyaJackpotBurn = run('state.boss.burn');

  // 5d. Женя: анти-стан — каждый Стан заменяется на Урон 6.
  reset({ boss: { antistun: true, stunImmuneTurns: 1, hp: 10000, max_hp: 10000 } });
  setRand([0.99, 0.99, 0.99]);
  cast('jenya');
  out.jenyaAntistun = { dmg: run('state.totalDamage'), stunned: run('state.boss.stunned') };

  // 5k. Повтор стана по уже оглушённому: 1 стан = 6 чистого (Рита, без своего урона).
  reset({ boss: { stunned: true } });
  setRand([0.9]);
  cast('rita');
  out.stunRepeatOne = { dmg: run('state.totalDamage'), stunned: run('state.boss.stunned') };

  // 5l. Три стана по уже оглушённому (Женя): 3 × 6 = 18 чистого.
  reset({ boss: { stunned: true } });
  setRand([0.99, 0.99, 0.99]);
  cast('jenya');
  out.stunRepeatThree = { dmg: run('state.totalDamage'), stunned: run('state.boss.stunned') };

  // 5m. Первый стан наложился в этой же ульте, два следующих = 6 + 6.
  reset();
  setRand([0.99, 0.99, 0.99]);
  cast('jenya');
  out.stunFirstThenTwo = { dmg: run('state.totalDamage'), stunned: run('state.boss.stunned') };

  // 5n. Стан по НЕ оглушённому — как раньше: накладывается, урона нет.
  reset();
  setRand([0.9]);
  cast('rita');
  out.stunFresh = { dmg: run('state.totalDamage'), stunned: run('state.boss.stunned') };

  // 5e. Женя: домен ролла — всегда один из 6 исходов (999 вызовов).
  clearRand();
  run("state.heroId = 'jenya';");
  const jenyaDomain = new Set();
  for (let i = 0; i < 999; i++) {
    const p = run('jenyaRollDrum(getUltInfo())');
    if (p && p.id) jenyaDomain.add(p.id);
  }
  out.jenyaDomain = Array.from(jenyaDomain).sort();

  // 5f. Женя: 3×Мороз — max-семантика (2 хода, не 6).
  reset();
  setRand([0.8, 0.8, 0.8]);
  cast('jenya');
  out.jenyaJackpotFrost = run('state.boss.frostTurns');

  // 5g. Женя: смешанная комбинация — три разных эффекта применены.
  reset();
  setRand([0.0, 0.2, 0.4]);
  cast('jenya');
  out.jenyaMixed = {
    dmg: run('state.totalDamage'),
    block: run('state.hero.block'),
    poison: run('state.boss.poison')
  };

  // 5h. Женя: фактические исходы для сцены (символы совпадают с применённым).
  reset();
  setRand([0.0, 0.2, 0.4]);
  cast('jenya');
  out.jenyaScene = {
    busyAtCall: run('state.__slotCall.busy'),
    data: run('JSON.stringify(state.__slotCall.data)'),
    busyAfterCast: run('state.busy')
  };
  const beforeDone = { hp: run('state.boss.hp'), poison: run('state.boss.poison'), block: run('state.hero.block') };
  run('state.__slotDone()');
  out.jenyaScene.busyAfterDone = run('state.busy');
  out.jenyaScene.done = {
    hp: run('state.boss.hp'), poison: run('state.boss.poison'), block: run('state.hero.block')
  };
  // display-only: повторное завершение и два renderBattle не дублируют эффекты.
  run('state.__slotDone()');
  run('renderBattle(); renderBattle();');
  out.jenyaScene.afterRepeatRender = {
    hp: run('state.boss.hp'), poison: run('state.boss.poison'), block: run('state.hero.block'),
    scene: run('state.slotScene')
  };

  // 5i. Женя: прерывание сцены — визуал гаснет, busy снят, эффекты не переприменяются.
  reset();
  setRand([0.4, 0.4, 0.4]);
  cast('jenya');
  out.jenyaInterrupt = {
    poison: run('state.boss.poison'),
    dmg: run('state.totalDamage')
  };
  run('state.__slotCancel()');
  out.jenyaInterrupt.afterPoison = run('state.boss.poison');
  out.jenyaInterrupt.afterDmg = run('state.totalDamage');
  out.jenyaInterrupt.busy = run('state.busy');
  out.jenyaInterrupt.scene = run('state.slotScene');

  // 5j. Женя: плашки сцены — канонические термины для всех 6 исходов.
  reset();
  const slotPicks = run("state.heroId = 'jenya'; getUltInfo().slot");
  out.jenyaPlates = slotPicks.map((p) => run('jenyaApplyDrum(' + JSON.stringify(p) + ')'));
  clearRand();

  // 6. Руслан: 3 тика по 5% макс. HP сквозь Щит + хил 3.
  reset({ hero: { hp: 50 }, boss: { block: 100 } });
  cast('ruslan');
  const fine = { turns: run('state.boss.fineTurns') };
  await endTurn();
  await endTurn();
  await endTurn();
  fine.bossHp = run('state.boss.hp');
  fine.block = run('state.boss.block');
  fine.heroHp = run('state.hero.hp');
  fine.turnsLeft = run('state.boss.fineTurns');
  const before4 = run('state.boss.hp');
  await endTurn();
  fine.afterExtra = run('state.boss.hp') === before4;
  out.ruslanFine = fine;

  // 7. Лиза-напарник: воскрешение 1 раз за бой на 50% HP.
  reset();
  castAlly('liza', 'liza_ult');
  const armed = run('state.hero.reviveCharge');
  out.lizaScene = {
    phase: run('state.__ultCall && state.__ultCall.data.phase'),
    usedAfterCast: run('state.hero.reviveUsed'),
    armed
  };
  run('state.__reviveCalls = 0; playReviveReaction = function(){ state.__reviveCalls = (state.__reviveCalls || 0) + 1; };');
  run('state.hero.hp = 0');
  const firstDeath = run('checkBattleOutcome()');
  out.lizaRevive = {
    armed,
    firstDeath,
    hp: run('state.hero.hp'),
    used: run('state.hero.reviveUsed'),
    reactions: run('state.__reviveCalls || 0')
  };
  castAlly('liza', 'liza_ult');
  out.lizaRevive.secondCharge = run('state.hero.reviveCharge');
  run('state.hero.hp = 0');
  out.lizaRevive.secondDeath = run('checkBattleOutcome()');
  out.lizaRevive.reactionsAfterSecond = run('state.__reviveCalls || 0');

  // 7b. Новый бой: заряд и флаг «уже воскрешал» сбрасываются.
  run('state.hero.reviveCharge = 1; state.hero.reviveUsed = true; resetHeroReviveForNewBattle();');
  out.lizaRevive.afterBattleReset = {
    charge: run('state.hero.reviveCharge'),
    used: run('state.hero.reviveUsed')
  };

  // 8. Рита-напарник: АоЕ 12 по боссу и суммонам + Стан суммонам.
  reset();
  run("state.enemySummons = [{ id: 's1', name: 'S1', atk: 5, hp: 30, max_hp: 30 }, { id: 's2', name: 'S2', atk: 5, hp: 5, max_hp: 5 }]");
  castAlly('rita', 'rita_ult');
  out.ritaAlly = {
    bossHp: run('state.boss.hp'),
    s1hp: run('state.enemySummons[0].hp'),
    s1stun: run('state.enemySummons[0].stunTurns'),
    count: run('state.enemySummons.length')
  };
  run('attackWithEnemySummons()');
  out.ritaAlly.hpAfterStunnedTurn = run('state.hero.hp');
  run('attackWithEnemySummons()');
  out.ritaAlly.hpAfterNextTurn = run('state.hero.hp');

  // 9. Таня-напарник: 22 чистого + Раскол Щита.
  reset({ boss: { block: 30, atkBonus: 5 } });
  castAlly('tanya', 'tanya_ally_ult');
  out.tanyaAlly = { dmg: run('state.totalDamage'), block: run('state.boss.block'), atk: run('state.boss.atkBonus') };

  // 10. Артём-напарник: следующий ход врага -50% урона (и суммонам).
  reset({ boss: { nextMove: { type: 'attack', dmg: 20 } }, hero: { hp: 100 } });
  run("state.enemySummons = [{ id: 's1', name: 'S1', atk: 10, hp: 30, max_hp: 30 }]");
  castAlly('artem', 'artem_ally_ult');
  out.artemAlly = { reduction: run('state.teamDamageReductionNext'), shown: run('syncTeamGuardIndicator()') };
  await endTurn();
  out.artemAlly.hp = run('state.hero.hp');
  out.artemAlly.cleared = run('state.teamDamageReductionNext') || 0;
  out.artemAlly.hiddenAfter = run('syncTeamGuardIndicator()');

  // 11. Женя-напарник: 5 командных баффов, по одному на ролл.
  const jenyaAlly = {};
  reset();
  setRand([0.0]);
  castAlly('jenya', 'jenya_ally_ult');
  jenyaAlly.crit = [run('state.hero.critBuffPct'), run('state.hero.critBuffTurns')];
  reset();
  setRand([0.21]);
  castAlly('jenya', 'jenya_ally_ult');
  jenyaAlly.rage = run('state.hero.rage');
  reset();
  setRand([0.41]);
  castAlly('jenya', 'jenya_ally_ult');
  jenyaAlly.block = run('state.hero.block');
  reset({ hand: [], drawPile: ['card_x'] });
  setRand([0.61]);
  castAlly('jenya', 'jenya_ally_ult');
  jenyaAlly.energy = run('state.hero.energy');
  jenyaAlly.draw = run('state.hand.length');
  reset();
  setRand([0.81]);
  castAlly('jenya', 'jenya_ally_ult');
  await endTurn();
  jenyaAlly.dmg = [run('state.hero.heroDmgBuffPct'), run('state.hero.heroDmgBuffTurns')];
  out.jenyaAlly = jenyaAlly;
  clearRand();

  // 12. Руслан-напарник: снять все баффы + заморозка счетов (вкл. hm_regen).
  reset({ boss: { block: 30, atkBonus: 4, tempAtkBonus: 2 } });
  castAlly('ruslan', 'ruslan_ally_ult');
  out.ruslanAlly = {
    block: run('state.boss.block'),
    atk: run('state.boss.atkBonus'),
    temp: run('state.boss.tempAtkBonus'),
    ban: run('state.boss.buffBanTurns')
  };
  run('grantBossShield(state.boss, 10); addBossAtk(state.boss, 3);');
  out.ruslanAlly.shieldSafe = run('state.boss.block');
  out.ruslanAlly.atkSafe = run('state.boss.atkBonus');
  run('applyBossPoison(4); applyBurn(state.boss, 4);');
  out.ruslanAlly.poison = run('state.boss.poison');
  out.ruslanAlly.burn = run('state.boss.burn');
  run("getBossMechVal = function(b, id){ return id === 'hm_regen' ? 5 : null; }");
  run('applyHardmodeEnemyTurnEnd(state.boss)');
  out.ruslanAlly.regenBlock = run('state.boss.block');
  run('state.boss.buffBanTurns = 0');
  run('applyHardmodeEnemyTurnEnd(state.boss)');
  out.ruslanAlly.regenAfterBan = run('state.boss.block');

  // 13. Этап C: 11 постановочных сцен — busy-гейт, один каст = одно применение.
  const snap = () => run(`JSON.stringify({
    dmg: state.totalDamage || 0, bhp: state.boss.hp, bblock: state.boss.block,
    stunned: !!state.boss.stunned, fine: state.boss.fineTurns || 0,
    hblock: state.hero.block || 0, hhp: state.hero.hp,
    skip: state.hero.skipEnemyTurn || 0, rev: state.hero.reviveCharge || 0,
    dr: state.teamDamageReductionNext || 0, ban: state.boss.buffBanTurns || 0
  })`);
  const scenes = [];
  const probe = (name, setup, act) => {
    reset();
    setup();
    act();
    const call = run('state.__ultCall');
    const before = snap();
    run('state.__ultDone()');
    const busyAfter = run('state.busy');
    run('state.__ultDone()');
    run('renderBattle(); renderBattle();');
    scenes.push({ name, kind: call && call.kind, busyAt: call && call.busy, busyAfter, same: snap() === before });
  };
  probe('tanya', () => setRand(Array(40).fill(0.9)), () => cast('tanya'));
  probe('rita', () => setRand([0.9]), () => cast('rita'));
  probe('liza', () => run('state.boss.block = 40;'), () => cast('liza'));
  probe('artem', () => {}, () => cast('artem'));
  probe('ruslan', () => {}, () => cast('ruslan'));
  probe('liza_ally', () => {}, () => castAlly('liza', 'liza_ult'));
  probe('rita_ally', () => { setRand([0.9]); run("state.enemySummons = [{ id: 's1', name: 'S1', atk: 5, hp: 30, max_hp: 30 }]"); }, () => castAlly('rita', 'rita_ult'));
  probe('tanya_ally', () => { run('state.boss.block = 30;'); }, () => castAlly('tanya', 'tanya_ally_ult'));
  probe('artem_ally', () => {}, () => castAlly('artem', 'artem_ally_ult'));
  probe('jenya_ally', () => setRand([0.0]), () => castAlly('jenya', 'jenya_ally_ult'));
  probe('ruslan_ally', () => { run('state.boss.block = 30; state.boss.atkBonus = 4;'); }, () => castAlly('ruslan', 'ruslan_ally_ult'));
  clearRand();
  out.ultScenes = scenes;

  process.stdout.write('ULT_RESULT:' + JSON.stringify(out) + '\n');
})().catch((e) => { console.error(e && e.stack || e); process.exitCode = 1; });
"""


def _harness_source() -> str:
    return (
        HARNESS
        .replace("__HEROES__", json.dumps(game_data.HEROES, ensure_ascii=False))
        .replace("__ALLIES__", json.dumps(game_data.ALLIES, ensure_ascii=False))
    )


def _run_harness():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is not installed")
    tmp = tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8")
    try:
        tmp.write(_harness_source())
        tmp.close()
        proc = subprocess.run(
            [node, tmp.name],
            cwd=str(BOT_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    payload = None
    for line in proc.stdout.splitlines():
        if line.startswith("ULT_RESULT:"):
            payload = json.loads(line[len("ULT_RESULT:"):])
    assert payload is not None, (
        f"harness produced no result\nstdout:\n{proc.stdout[-3000:]}\nstderr:\n{proc.stderr[-3000:]}"
    )
    return payload


@pytest.fixture(scope="module")
def ults():
    return _run_harness()


def test_tanya_four_growing_hits(ults):
    assert ults["tanyaBase"]["dmg"] == 54, ults["tanyaBase"]  # 9+12+15+18
    assert ults["tanyaBase"]["rage"] == 0


def test_tanya_each_hit_rolls_own_effect(ults):
    fx = ults["tanyaFx"]
    assert fx["stunned"] is True
    assert fx["burn"] == 4
    assert fx["vuln"] == 2
    assert fx["block"] == 10      # Щит 20 -> Раскол Щита -> 10
    assert fx["atk"] == -3        # АТК -3, пол -4


def test_rita_steals_shield_and_attack(ults):
    r = ults["ritaSteal"]
    assert r["stunned"] is True
    assert r["bossBlock"] == 0 and r["bossAtk"] == 0 and r["bossTemp"] == 0
    assert r["heroBlock"] == 30
    assert r["transfer"] == 7      # 5 atkBonus + 2 tempAtkBonus
    assert r["dmgBuffTurns"] == 0  # эффект был — компенсации нет


def test_rita_empty_cast_gives_compensation(ults):
    r = ults["ritaComp"]
    assert r["transfer"] == 0
    assert r["pct"] == pytest.approx(0.15)
    assert r["turns"] == 2         # 2 полноценных хода ГГ
    assert r["hit"] == 12          # 10 * 1.15


def test_liza_pays_with_shield(ults):
    r = ults["lizaShield"]
    assert r["dmg"] == 20          # 50% от Щита 40
    assert r["block"] == 0
    assert r["hp"] == 60           # +10 HP = 50% нанесённого


def test_liza_without_shield_uses_base_bill(ults):
    r = ults["lizaNoShield"]
    assert r["dmg"] == 18
    assert r["hp"] == 59           # +9 HP


def test_artem_skips_enemy_turn_and_buffs_next(ults):
    assert ults["artemCast"]["skip"] == 1
    assert ults["artemCast"]["pct"] == pytest.approx(0.5)
    t = ults["artemTurn"]
    assert t["hp"] == 100          # ход врага целиком пропущен
    assert t["poison"] == 0        # дебаффы тоже
    assert t["turns"] == 1         # готова на следующий ход
    assert t["hit"] == 15          # 10 * 1.5


def test_jenya_slot_jackpot_triples_effect(ults):
    assert ults["jenyaJackpotDmg"] == 18, ults["jenyaJackpotDmg"]   # 6x3, без доп. урона
    assert ults["jenyaJackpotShield"] == 18                        # +6x3
    assert ults["jenyaJackpotPoison"] == 12                        # +4x3
    assert ults["jenyaJackpotBurn"] == 4                           # max-семантика


def test_jenya_antistun_replaces_stun_with_damage(ults):
    r = ults["jenyaAntistun"]
    assert r["stunned"] is False
    assert r["dmg"] == 18          # 3 x Урон 6


def test_stun_on_stunned_enemy_deals_pure_6(ults):
    assert ults["stunRepeatOne"] == {"dmg": 6, "stunned": True}


def test_three_stuns_on_stunned_enemy_deal_18(ults):
    assert ults["stunRepeatThree"] == {"dmg": 18, "stunned": True}


def test_first_stun_applies_then_two_repeats_deal_12(ults):
    assert ults["stunFirstThenTwo"] == {"dmg": 12, "stunned": True}


def test_stun_on_fresh_enemy_still_applies_without_damage(ults):
    assert ults["stunFresh"] == {"dmg": 0, "stunned": True}


def test_jenya_roll_domain_is_six_outcomes(ults):
    # 999 роллов — только известные 6 исходов из heroes.py.
    assert ults["jenyaDomain"] == ["burn", "dmg", "frost", "poison", "shield", "stun"]


def test_jenya_jackpot_frost_uses_max_turns(ults):
    assert ults["jenyaJackpotFrost"] == 2   # 3×Мороз 2 х. -> max 2, не 6


def test_jenya_mixed_combo_applies_three_effects(ults):
    r = ults["jenyaMixed"]
    assert r["dmg"] == 6
    assert r["block"] == 6
    assert r["poison"] == 4


def test_jenya_scene_shows_actual_rolls_and_gates_busy(ults):
    r = ults["jenyaScene"]
    data = json.loads(r["data"])
    assert r["busyAtCall"] is True and r["busyAfterCast"] is True
    assert [o["sym"] for o in data["outcomes"]] == ["damage", "shield", "poison"]
    assert [o["plate"] for o in data["outcomes"]] == ["УРОН 6", "ЩИТ +6", "+4 ЯД"]
    assert data["jackpot"] is False and data["dealt"] == 6
    assert r["busyAfterDone"] is False
    # display-only: завершение сцены и повторные рендеры не переприменяют эффекты.
    assert r["done"] == {"hp": 994, "poison": 4, "block": 6}
    assert r["afterRepeatRender"]["hp"] == 994
    assert r["afterRepeatRender"]["poison"] == 4
    assert r["afterRepeatRender"]["block"] == 6
    assert r["afterRepeatRender"]["scene"] is None


def test_jenya_scene_interrupt_does_not_reapply(ults):
    r = ults["jenyaInterrupt"]
    assert r["poison"] == 12 and r["dmg"] == 0
    assert r["afterPoison"] == 12 and r["afterDmg"] == 0
    assert r["busy"] is False
    assert r["scene"] is None


def test_jenya_scene_plates_use_glossary_terms(ults):
    plates = {p["sym"]: p["plate"] for p in ults["jenyaPlates"]}
    assert plates == {
        "damage": "УРОН 6",
        "shield": "ЩИТ +6",
        "poison": "+4 ЯД",
        "burn": "ОЖОГ 4",
        "frost": "МОРОЗ 2 Х.",
        "stun": "СТАН",
    }


def test_ruslan_article_fine_ticks_three_turns(ults):
    r = ults["ruslanFine"]
    assert r["turns"] == 3
    assert r["bossHp"] == 850      # 3 x 50 = 5% от 1000, сквозь Щит 100
    assert r["block"] == 100       # Щит не тронут
    assert r["heroHp"] == 59       # 50 + 3x3
    assert r["turnsLeft"] == 0
    assert r["afterExtra"] is True


def test_liza_ally_revives_once(ults):
    r = ults["lizaRevive"]
    assert r["armed"] == 1
    assert r["firstDeath"] is False
    assert r["hp"] == 50           # 50% HP
    assert r["used"] is True
    assert r["secondCharge"] == 0
    assert r["secondDeath"] is True
    assert r["afterBattleReset"] == {"charge": 0, "used": False}


def test_rita_ally_aoe_and_summon_stun(ults):
    r = ults["ritaAlly"]
    assert r["bossHp"] == 988      # -12
    assert r["s1hp"] == 18
    assert r["s1stun"] == 1
    assert r["count"] == 1         # второй суммон вынесен
    assert r["hpAfterStunnedTurn"] == 100
    assert r["hpAfterNextTurn"] == 95


def test_tanya_ally_pierce_and_shield_split(ults):
    r = ults["tanyaAlly"]
    assert r["dmg"] == 22          # сквозь Щит 30
    assert r["block"] == 15        # Раскол Щита
    assert r["atk"] == 2           # 5 - 3


def test_artem_ally_halves_team_damage(ults):
    r = ults["artemAlly"]
    assert r["reduction"] == pytest.approx(0.5)
    assert r["hp"] == 85           # (20 босс + 10 суммон) / 2
    assert r["cleared"] == 0       # одноразово


def test_artem_ally_indicator_follows_effect_state(ults):
    r = ults["artemAlly"]
    assert r["shown"] is True       # аура активна сразу после ульты
    assert r["hiddenAfter"] is False  # снята вместе с teamDamageReductionNext


def test_liza_ally_scene_is_preparation_not_revive(ults):
    r = ults["lizaScene"]
    assert r["phase"] == "prepare"
    assert r["usedAfterCast"] is False
    assert r["armed"] == 1


def test_liza_ally_scene_has_no_revive_ring_markup():
    src = (BOT_DIR / "static/game/js/state_vfx.js").read_text(encoding="utf-8")
    block = re.search(r'case "liza_ally": \{(.*?)\n    \}', src, re.S)
    assert block, "liza_ally scene block not found"
    assert "ultc-ring" not in block.group(1)
    assert "ultc-body" not in block.group(1)
    assert "ultc-prep" in block.group(1)


def test_liza_revive_reaction_fires_only_on_actual_revive(ults):
    r = ults["lizaRevive"]
    assert r["reactions"] == 1
    assert r["reactionsAfterSecond"] == 1   # второй смерти нет — реакции нет


def test_jenya_ally_five_team_buffs(ults):
    r = ults["jenyaAlly"]
    assert r["crit"] == [pytest.approx(0.25), 2]
    assert r["rage"] == 20
    assert r["block"] == 12
    assert r["energy"] == 4 and r["draw"] == 1
    assert r["dmg"] == [pytest.approx(0.18), 2]   # 2 хода ГГ


def test_ruslan_ally_purges_and_freezes_buffs(ults):
    r = ults["ruslanAlly"]
    assert r["block"] == 0 and r["atk"] == 0 and r["temp"] == 0
    assert r["ban"] == 2
    assert r["shieldSafe"] == 0 and r["atkSafe"] == 0
    assert r["poison"] == 4 and r["burn"] == 4    # ДоТы — не баффы
    assert r["regenBlock"] == 0                    # hm_regen заблокирован
    assert r["regenAfterBan"] == 5                 # после заморозки снова растёт


def test_stage_c_scenes_gate_busy_and_apply_once(ults):
    scenes = ults["ultScenes"]
    assert [s["kind"] for s in scenes] == [
        "tanya", "rita", "liza", "artem", "ruslan",
        "liza_ally", "rita_ally", "tanya_ally", "artem_ally", "jenya_ally", "ruslan_ally",
    ]
    for s in scenes:
        assert s["busyAt"] is True, s["name"]
        assert s["busyAfter"] is False, s["name"]
        assert s["same"] is True, s["name"]     # повторное завершение сцены/рендер не переприменяет механику
