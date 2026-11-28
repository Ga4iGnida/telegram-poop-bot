// Balance audit simulator (fork of tests/sim_bot.js).
// Scenario via env SIMB (JSON): { mode: story|endless|raid, policy: smart|spam|greedy|synergy,
//   runs: N, deck: {cards:[], legendary, extraLegendary} | null, noItems: bool,
//   cardLevel: 1..10, waveCap: N }
// Output: one "SIMB_RESULT:{json}" line on stdout.
const fs = require('fs');
const path = require('path');
const vm = require('vm');

process.chdir(path.resolve(__dirname, '..'));

const sc = JSON.parse(process.env.SIMB || '{}');
sc.mode = sc.mode || 'story';
sc.policy = sc.policy || 'smart';
sc.runs = Math.max(1, Number(sc.runs) || 50);
sc.maxActions = Math.max(200, Number(sc.maxActions) || 2600);
sc.waveCap = Number(sc.waveCap) || 25;
sc.cardLevel = Math.max(1, Number(sc.cardLevel) || 1);
sc.noItems = !!sc.noItems;

const html = fs.readFileSync('static/game/index.html', 'utf8');
const ids = [...html.matchAll(/id="([^"]+)"/g)].map((m) => m[1]);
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
      add(...c) { c.forEach((x) => this._set.add(x)); },
      remove(...c) { c.forEach((x) => this._set.delete(x)); },
      toggle(x, force) { const on = force !== undefined ? Boolean(force) : !this._set.has(x); if (on) this._set.add(x); else this._set.delete(x); return on; },
      contains(x) { return this._set.has(x); }
    },
    style: {},
    dataset: {},
    children: [],
    _innerHTML: '',
    set innerHTML(v) { this._innerHTML = v; this.children = []; },
    get innerHTML() { return this._innerHTML; },
    textContent: '',
    disabled: false,
    src: '',
    value: '',
    offsetWidth: 100,
    getBoundingClientRect() { return { left: 40, top: 320, width: 112, height: 146, bottom: 466, right: 152 }; },
    appendChild(c) { this.children.push(c); return c; },
    querySelectorAll: () => [],
    querySelector: () => null,
    remove() {},
    onclick: null
  };
}
ids.forEach((id) => { elements[id] = makeEl(id); });
const listeners = {};

const cfgPath = process.argv[2] || process.argv[1];
const rawCfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
const cfgJson = rawCfg.game || rawCfg;
const playerJson = rawCfg.player || { user_id: 1, username: 'u', display_name: 'Руся', stats: null };

const quietConsole = {};
['log', 'warn', 'error', 'info', 'debug', 'trace'].forEach((k) => {
  quietConsole[k] = (...args) => { try { process.stderr.write(args.map((a) => String(a)).join(' ') + '\n'); } catch (_) {} };
});

const context = {
  console: quietConsole,
  setTimeout: (fn) => { if (typeof fn === 'function') fn(); return 1; },
  setInterval: () => 1,
  clearInterval: () => {},
  clearTimeout: () => {},
  URLSearchParams: class { get() { return 'tok'; } },
  localStorage: {
    _m: {},
    getItem(k) { return (k in this._m) ? this._m[k] : null; },
    setItem(k, v) { this._m[k] = String(v); },
    removeItem(k) { delete this._m[k]; }
  },
  fetch: async (url, opts) => {
    if (url.includes('/api/game/config')) return { json: async () => ({ ok: true, player: playerJson, game: cfgJson, leaderboard: [] }) };
    return { json: async () => ({ ok: true, leaderboard: [] }) };
  },
  document: {
    getElementById: (id) => elements[id] || (elements[id] = makeEl(id)),
    createElement: (tag) => makeEl(tag),
    querySelectorAll: () => [],
    hidden: false,
    body: { classList: makeEl('body').classList },
    documentElement: { style: { _vars: {}, setProperty(k, v) { this._vars[k] = v; } } },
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
context.elements = elements; // simMain (re-evaluated in the VM) reads screen state
context.scenario = sc;

// Deck injection: loadCustomDeck() reads localStorage under tanya_custom_deck_<uid>.
if (sc.deck) {
  context.localStorage.setItem('tanya_custom_deck_1', JSON.stringify(sc.deck));
}

// Deterministic RNG per scenario (driver varies SIM_SEED across scenarios).
const simSeed = (Number(process.env.SIM_SEED) || 1337) >>> 0;
vm.runInNewContext(
  `(() => { let a = ${simSeed}; Math.random = function () { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; })()`,
  context
);

vm.runInNewContext(fs.readFileSync('static/game/sfx.js', 'utf8'), context);
for (const mf of ['state_vfx.js', 'story_dossier.js', 'deck.js', 'raid.js', 'battle.js', 'profile_tree.js', 'shop_cases.js', 'boot.js']) {
  vm.runInNewContext(fs.readFileSync('static/game/js/' + mf, 'utf8'), context);
}

async function simMain() {
  const sc = scenario;
  const RUNS = sc.runs;
  const MAX_ACTIONS = sc.maxActions;
  const isActive = (id) => !!(elements[id] && elements[id].classList.contains('active'));
  const tick = () => new Promise((r) => setTimeout(r, 0));

  // ---- heuristics (copied from sim_bot.js, player-visible info only) ----
  const mechId = (b) => (b && b.mechanic && b.mechanic.id) || '';
  const phase2Pierce = () => {
    const b = state.boss;
    return !!(b && b.phase2 && b.phase2Cfg && b.phase2Cfg.pierce_all && b.weakTurns === 0);
  };
  function incomingInfo() {
    const h = state.hero, b = state.boss, m = b && b.nextMove;
    let keep = 1;
    if (mechId(b) === 'pierce_30') keep = 0.7;
    else if (mechId(b) === 'pierce_25') keep = 0.75;
    const p2p = phase2Pierce();
    if (!m || b.stunned) return { raw: 0, net: 0, keep, stunned: true, p2pierce: p2p };
    const kind = m.type || m.kind;
    const per = Math.max(0, Math.round((m.dmg + (b.atkBonus || 0) + (b.tempAtkBonus || 0)) * (b.weakTurns > 0 ? 0.65 : 1)));
    let raw = per * ((kind === 'multi' || kind === 'multi_attack') ? (m.hits || 2) : 1);
    if (h.vulnerableTurns > 0) raw = Math.round(raw * 1.25);
    if (b.phase2 && b.phase2Cfg && b.phase2Cfg.extra_hit && m.dmg > 0) raw += Math.max(4, Math.round(per * 0.6));
    if (kind === 'pierce' || kind === 'pierce_attack' || kind === 'buff_cheat') keep = Math.min(keep, 0.5);
    if (p2p) keep = Math.min(keep, 0.5);
    const absorbed = Math.min(raw, Math.floor((h.block || 0) * keep));
    return { raw, net: Math.max(0, raw - absorbed), keep, stunned: false, p2pierce: p2p };
  }
  function poisonWorth(n) {
    const b = state.boss;
    let p = (b.poison || 0) + n, worth = 0;
    while (p > 0) { worth += p; const next = Math.ceil(p / 2); p = next > 1 ? next : 0; }
    return Math.min(b.hp, worth) * 0.75;
  }
  function blockWorth(amount, inc) {
    if (inc.stunned) return 0;
    const gain = Math.floor(amount * inc.keep);
    const remaining = Math.max(0, inc.raw - Math.min(inc.raw, Math.floor((state.hero.block || 0) * inc.keep)));
    let v = Math.min(gain, remaining);
    if (inc.net >= state.hero.hp) v *= 1.6;
    else if (state.hero.hp - inc.net < state.hero.maxHp * 0.35) v *= 1.3;
    return v;
  }
  function estDamage(view, cid) {
    const b = state.boss, h = state.hero, st = view.stats || {};
    let base = st.dmg || 0;
    if (st.hits) base *= st.hits;
    if (st.dmg_per_played) base += st.dmg_per_played * (h.combo || 0);
    let dmg = Math.round(base * (1 + Math.min(0.20, (h.combo || 0) * 0.05)));
    const pierce = !!st.pierce || cid === 'fact' || cid === 'tarelochnitsa' || cid === 'steal_plates';
    if (!pierce && b.block > 0) dmg = Math.max(0, dmg - Math.min(b.block, dmg));
    if (b.evadeTurns > 0 && !pierce) dmg = Math.round(dmg * 0.6);
    if (mechId(b) === 'heavy_armor' && !pierce) dmg = Math.max(1, dmg - 4);
    return Math.round(dmg * 1.12);
  }
  function cardScore(i) {
    const cid = state.hand[i];
    if (i === state.lockedCardIdx) return -Infinity;
    if (state.cardCooldowns && state.cardCooldowns[cid] > 0) return -Infinity;
    const view = getCardView(cid);
    const st = view.stats || {};
    const cost = view.cost + (state.hero.cardTax || 0);
    if (cost > state.hero.energy) return -Infinity;
    const h = state.hero, b = state.boss;
    const inc = incomingInfo();
    const hpDef = Math.max(0, h.maxHp - h.hp);
    const lowHp = h.hp < h.maxHp * 0.35;
    const dmg = estDamage(view, cid);
    let score = 0;
    if (dmg > 0) {
      if (dmg >= b.hp) score += 400;
      score += Math.min(dmg, b.hp);
    }
    if (st.poison) score += poisonWorth(st.poison);
    if (st.burn) { const v = Math.max(b.burn || 0, st.burn); score += Math.min(b.hp, v * (2 + Math.floor(v / 5))) * 0.6; }
    if (st.block) score += blockWorth(st.block, inc);
    if (cid === 'steal_plates') score += (b.block || 0) * 1.3;
    if (st.heal) score += Math.min(st.heal, hpDef) * (inc.net >= h.hp || lowHp ? 1.6 : 1);
    if (st.weak) {
      let v = 0.35 * inc.raw * Math.min(st.weak, 2) * 0.5;
      if (inc.p2pierce) v += 0.4 * inc.raw;
      score += v;
    }
    if (st.crit_turns) score += 3;
    if (st.crit_if_no_shield && b.block <= 0) score += dmg * 0.45;
    if (st.vuln) score += 0.35 * Math.min(b.hp, 25) * 0.6;
    if (st.energy) score += 4 * st.energy;
    if (st.draw) score += 3 * st.draw;
    if (st.rage) score += st.rage * 0.08;
    if (st.atk_strip) score += Math.min(b.atkBonus || 0, st.atk_strip) * 1.5;
    if (cid === 'fact' && b.hp <= b.max_hp * (st.hp_pct || 0.5)) score += 6;
    const pair = getSynergyPair(state.lastPlayedCardId, cid);
    if (pair) score += 5 + (pair.bonus && pair.bonus.dmg_mult ? dmg * (pair.bonus.dmg_mult - 1) : 0);
    if (cid === 'fact' && state.hand.includes('steal_plates')) score += 4;
    score -= cost * 0.5;
    if (view.cooldown > 0 && score < 3) return -Infinity;
    return score;
  }

  // ---- policy-specific pickers ----
  function pickGreedy(i) { // face-tank: damage only, never defends
    const cid = state.hand[i];
    if (i === state.lockedCardIdx || (state.cardCooldowns && state.cardCooldowns[cid] > 0)) return -Infinity;
    const view = getCardView(cid);
    if (view.cost + (state.hero.cardTax || 0) > state.hero.energy) return -Infinity;
    return estDamage(view, cid) * 10 - view.cost;
  }
  function pickSynergy(i) { // pair-chaser: completes pairs, else damage
    const cid = state.hand[i];
    if (i === state.lockedCardIdx || (state.cardCooldowns && state.cardCooldowns[cid] > 0)) return -Infinity;
    const view = getCardView(cid);
    if (view.cost + (state.hero.cardTax || 0) > state.hero.energy) return -Infinity;
    let s = pickGreedy(i) * 0.5;
    const pair = getSynergyPair(state.lastPlayedCardId, cid);
    if (pair) s += 500 + (pair.bonus.dmg_mult ? 100 : 0);
    if (cid === 'fact') s += 40; // setup
    return s;
  }

  const deaths = [];
  const cardPlays = {};
  const runs = [];

  async function runOnce() {
    const out = { won: false, stage: 0, wave: 0, hp: 0, damage: 0, turns: 0, items: 0,
      synergies: 0, ults: 0, plays: {}, kents: 0, runDamage: 0, error: null, deathBoss: null };
    const snap = () => { try { return { stage: (state.stageIndex || 0) + 1, boss: state.boss && state.boss.id, hp: state.hero && state.hero.hp }; } catch (_) { return null; } };
    try {
      ['end-badge', 'end-title', 'end-desc'].forEach((id) => {
        if (elements[id]) { elements[id].innerHTML = ''; elements[id].textContent = ''; }
      });
      // Модалки прошлого прогона не должны блокировать новый (endless cap/turnCap рвут цикел с открытым окном).
      Object.keys(elements).forEach((id) => {
        if (/^modal-/.test(id) || id === 'roulette-modal') elements[id].classList.add('hidden');
      });
      if (elements['screen-end']) elements['screen-end'].classList.remove('active');
      ['fork-options', 'reward-options'].forEach((id) => { if (elements[id]) elements[id].children = []; });
      try { storyQueue = null; } catch (_) {}
      for (let i = 0; i < 12; i++) await tick();

      if (sc.mode === 'story') startNewRun(false, 'story');
      else if (sc.mode === 'endless') startNewRun(false, 'endless');
      else if (sc.mode === 'raid') {
        RAID_STATE = {
          active: true, event_id: CONFIG.raid_event.id,
          boss_name: (CONFIG.raid_event.boss && CONFIG.raid_event.boss.name) || 'Соня',
          max_hp: 5000000, current_hp: (Number(sc.raidCurHp) > 0 ? Number(sc.raidCurHp) : 5000000)
        };
        RAID_PARTICIPANT = null;
        await startRaidRun();
      }
      if (!Array.isArray(state.items)) state.items = [];

      let stuckDeadBoss = 0;
      let lastActions = -1, noProgress = 0;

      for (let step = 0; step < MAX_ACTIONS; step++) {
        out.actions = step;
        await tick();

        if (sc.noItems && Array.isArray(state.items) && state.items.length) state.items = [];

        if (isActive('screen-end')) {
          const badge = elements['end-badge'] ? elements['end-badge'].innerHTML : '';
          const title = elements['end-title'] ? elements['end-title'].innerHTML : '';
          out.won = String(badge).includes('ПОЛНАЯ ПОБЕДА') || String(title).includes('ОПУЩЕНЫ');
          break;
        }

        if (isActive('screen-reward')) {
          const kids = (elements['reward-options'] && elements['reward-options'].children) || [];
          if (kids.length) {
            let pick = kids[Math.floor(Math.random() * kids.length)];
            if (sc.policy === 'smart' && !sc.noItems) {
              const pref = ['Толстый плед', 'Адреналин Бийска', 'Ножка от стула', 'Прокисший бальзам', 'Термос с кофе', 'Кассовый щит', 'Запасной кабель', 'Лицензия стажёра', 'Мегафон начальника', 'Пробитый баллончик'];
              let bestRank = 99;
              kids.forEach((k) => {
                const html = String(k.innerHTML || '');
                const rank = pref.findIndex((n) => html.includes(n));
                if (rank >= 0 && rank < bestRank) { bestRank = rank; pick = k; }
              });
              const h = state.hero;
              if (h.hp < h.maxHp - 8) pick = kids[kids.length - 1]; // rest
            } else if (sc.noItems) {
              pick = kids[kids.length - 1]; // rest/no item
            }
            pick.onclick();
            if (sc.noItems) state.items = [];
          }
          await tick();
          continue;
        }

        // Endless wave cap: stop counting, record survival depth.
        if (sc.mode === 'endless' && (state.endlessWave || 1) > sc.waveCap) { out.capped = true; break; }
        // Raid session cap: real players don't swing at a 5M pool forever.
        if (sc.mode === 'raid' && sc.turnCap && (state.totalTurns || 0) >= sc.turnCap) { out.capped = true; break; }

        // Raid roulette modal (kent killed): claim and move on.
        const rm = elements['roulette-modal'];
        if (rm && !rm.classList.contains('hidden')) {
          const b = elements['btn-roulette-claim'];
          if (b && b.onclick) { b.onclick(); await tick(); continue; }
          await tick();
          continue;
        }

        // Fork step (story) and endless forks/camps/trader reuse the same modal.
        const forkModal = elements['modal-fork'];
        if (forkModal && !forkModal.classList.contains('hidden')) {
          const kids = (elements['fork-options'] && elements['fork-options'].children) || [];
          if (kids.length) {
            let pick = kids[0];
            if (sc.policy === 'smart') {
              const pathBtn = kids.find((k) => k.dataset && ['a', 'b', 'v'].includes(k.dataset.fork));
              if (pathBtn) {
                const ratio = state.hero.hp / state.hero.maxHp;
                const items = (state.items || []).length;
                const want = ratio < 0.55 ? 'v' : (items < 4 && ratio > 0.65 ? 'a' : 'b');
                pick = kids.find((k) => k.dataset.fork === want) || kids[0];
              } else {
                const healBtn = kids.find((k) => k.dataset && k.dataset.fork === 'heal');
                const removeBtn = kids.find((k) => k.dataset && k.dataset.fork === 'remove');
                if (healBtn) {
                  pick = state.hero.hp < state.hero.maxHp * 0.75 ? healBtn : (removeBtn || healBtn);
                } else {
                  // Endless node choice: heal at low HP, else fight the plain wave (elite is a greed pick).
                  const ratio = state.hero.hp / state.hero.maxHp;
                  const wantTxt = ratio < 0.4 ? 'Костёр' : 'Обычная волна';
                  const b = kids.find((k) => String(k.innerHTML || '').includes(wantTxt));
                  if (b) pick = b;
                  else pick = kids[Math.floor(Math.random() * kids.length)];
                }
              }
            } else {
              pick = kids[Math.floor(Math.random() * kids.length)];
            }
            pick.onclick();
          }
          await tick();
          continue;
        }

        // Story dialog queue (raid epilogues etc.): fast-forward.
        if (typeof storyQueue !== 'undefined' && storyQueue) {
          try { closeStoryModal(true); } catch (_) {}
          await tick();
          continue;
        }

        if (!state || !state.hero || !state.boss) { await tick(); continue; }

        if (state.hero.hp <= 0) {
          await tick();
          if (isActive('screen-end')) continue;
          out.won = false;
          const d = snap();
          if (d) deaths.push(d.boss);
          out.deathBoss = d && d.boss;
          break;
        }

        if (state.boss.hp <= 0) {
          stuckDeadBoss += 1;
          await tick();
          if (stuckDeadBoss > 3 && !isActive('screen-reward') && !isActive('screen-end')) {
            try { advanceAfterReward(); } catch (_) {}
            stuckDeadBoss = 0;
          }
          continue;
        }
        stuckDeadBoss = 0;

        if (state.busy) { await tick(); continue; }

        if (sc.policy === 'smart') {
          let allyActed = false;
          for (const aid of state.activeAllies || []) {
            const al = state.allies && state.allies[aid];
            if (!al || al.cd > 0) continue;
            const kit = getAllyEffectiveKit(aid);
            if (al.ultReady && kit.ultUnlocked) {
              const cfgUlt = CONFIG.allies[aid] && CONFIG.allies[aid].ult;
              executeAllySkill(aid, (cfgUlt && cfgUlt.id) || aid + '_ult');
              allyActed = true;
              break;
            }
            const pool = ((CONFIG.allies[aid] && CONFIG.allies[aid].skills) || []).slice(0, Math.max(1, kit.unlockedCount));
            if (!pool.length) continue;
            let skill = pool[0];
            if (aid === 'liza' && skill.id === 'liza_shield' && incomingInfo().stunned) continue;
            executeAllySkill(aid, skill.id);
            allyActed = true;
            break;
          }
          if (allyActed) { await tick(); continue; }

          if ((elements['btn-ult'] && elements['btn-ult'].classList.contains('ult-ready')) || state.hero.rage >= 100) {
            try { triggerUlt(); } catch (_) {}
            await tick();
            continue;
          }
        }

        let chosen = -1;
        if (sc.policy === 'spam') {
          const opts = [];
          for (let i = 0; i < state.hand.length; i++) {
            const cid = state.hand[i];
            if (i === state.lockedCardIdx) continue;
            if (state.cardCooldowns && state.cardCooldowns[cid] > 0) continue;
            const view = getCardView(cid);
            if (view.cost + (state.hero.cardTax || 0) <= state.hero.energy) opts.push(i);
          }
          if (opts.length) chosen = opts[Math.floor(Math.random() * opts.length)];
        } else {
          const fn = sc.policy === 'greedy' ? pickGreedy : (sc.policy === 'synergy' ? pickSynergy : cardScore);
          const gossipCap = mechId(state.boss) === 'gossip_vuln';
          const playedThisTurn = state.hero.combo || 0;
          let best = sc.policy === 'smart' ? 0.6 : 0.01;
          for (let i = 0; i < state.hand.length; i++) {
            const s = fn(i);
            if (s <= best) continue;
            if (gossipCap && playedThisTurn >= 2 && sc.policy === 'smart') {
              const cid = state.hand[i];
              const view = getCardView(cid);
              if (view.cost + (state.hero.cardTax || 0) <= state.hero.energy && estDamage(view, cid) >= state.boss.hp) { chosen = i; best = s; }
              continue;
            }
            chosen = i; best = s;
          }
        }

        if (chosen >= 0) {
          playHandCard(chosen);
          await tick();
        } else {
          await endTurn();
          await tick();
        }

        // stall watchdog
        if (step === out.actions) { /* noop */ }
        if (step - lastActions === 0) noProgress++;
        lastActions = step;
      }

      out.stage = Math.max(1, (state.stageIndex || 0) + 1);
      out.wave = sc.mode === 'endless' ? (state.endlessWave || 1) : (state.waveIndex || 0) + 1;
      out.hp = state.hero ? state.hero.hp : 0;
      out.damage = Math.round(state.totalDamage || 0);
      out.turns = state.totalTurns || 0;
      out.items = (state.items || []).length;
      out.synergies = state.synergiesTriggered || 0;
      out.phase = (state.boss && state.boss.phaseNum) || 0;
      if (state.mode === 'raid' && state.raid) {
        out.runDamage = Math.round(state.raid.runDamage || 0);
        out.kents = state.raid.kentsKilled || 0;
      }
      out.plays = __tel.plays;
      Object.keys(out.plays).forEach((k) => { cardPlays[k] = (cardPlays[k] || 0) + out.plays[k]; });
      out.ults = __tel.ults;
      __tel.plays = {}; __tel.ults = 0;
      if (out.error) out.stage = Math.max(1, (state.stageIndex || 0) + 1);
      return out;
    } catch (e) {
      out.error = String((e && e.message) || e);
      return out;
    }
  }

  const errors = [];
  for (let i = 0; i < RUNS; i++) {
    const r = await runOnce();
    if (r.error) errors.push(String(r.error).slice(0, 80));
    delete r.plays;
    runs.push(r);
  }

  const avg = (f) => Math.round((runs.reduce((s, r) => s + (Number(f(r)) || 0), 0) / runs.length) * 100) / 100;
  const deathCount = {};
  deaths.forEach((d) => { if (d) deathCount[d] = (deathCount[d] || 0) + 1; });

  return {
    scenario: { mode: sc.mode, policy: sc.policy, runs: RUNS, noItems: sc.noItems, cardLevel: sc.cardLevel, deck: sc.deck ? (sc.deck.cards || []).concat([sc.deck.legendary, sc.deck.extraLegendary].filter(Boolean)) : 'default', waveCap: sc.waveCap },
    winrate: Math.round((runs.filter((r) => r.won).length / RUNS) * 1000) / 1000,
    capped: runs.filter((r) => r.capped).length,
    avgStage: avg((r) => r.stage),
    avgWave: avg((r) => r.wave),
    avgHpEnd: avg((r) => r.hp),
    avgDamage: avg((r) => r.damage),
    avgRunDamage: avg((r) => r.runDamage),
    avgKents: avg((r) => r.kents),
    avgTurns: avg((r) => r.turns),
    avgItems: avg((r) => r.items),
    avgPhase: avg((r) => r.phase),
    avgSynergies: avg((r) => r.synergies),
    avgUlts: avg((r) => r.ults),
    deathBosses: deathCount,
    cardPlays,
    errors: errors.slice(0, 5)
  };
}

(async () => {
  await listeners['DOMContentLoaded']();
  vm.runInNewContext(
    `META = { profile: { active_hero: 'tanya', active_allies: ['liza','rita'], unlocked_heroes: ['tanya'], story_cleared_tanya: true }, allies: { liza: { level: 1 }, rita: { level: 1 } }, cards: Object.fromEntries(Object.keys(CONFIG.cards).map(id => [id, ${sc.cardLevel}])), talents: { computed_stats: {} } };`,
    context
  );
  vm.runInNewContext('__tel = { plays: {}, ults: 0 }; var __origPlay = playHandCard; playHandCard = function (i) { try { const cid = state.hand[i]; if (cid) __tel.plays[cid] = (__tel.plays[cid] || 0) + 1; } catch (_){} return __origPlay(i); }; var __origUlt = triggerUlt; triggerUlt = function () { __tel.ults++; return __origUlt(); };', context);
  const result = await vm.runInNewContext('(' + simMain.toString() + ')()', context);
  process.stdout.write('SIMB_RESULT:' + JSON.stringify(result) + '\n');
})().catch((e) => {
  process.stdout.write('SIMB_RESULT:' + JSON.stringify({ fatal: String((e && e.stack) || e) }) + '\n');
  process.exitCode = 1;
});
