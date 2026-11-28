// Headless balance simulator for the story run (DESIGN_SPEC_V2 stage 3).
// Runs the real game.js modules in a Node VM with the same DOM/timer stub as
// tests/test_full_suite.py. Output: one "SIM_RESULT:{json}" line on stdout.
const fs = require('fs');
const path = require('path');
const vm = require('vm');

process.chdir(path.resolve(__dirname, '..'));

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
const timers = [];

const cfgPath = process.argv[2] || process.argv[1];
const rawCfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
const cfgJson = rawCfg.game || rawCfg;
const playerJson = rawCfg.player || { user_id: 1, username: 'u', display_name: 'Руся', stats: null };

// Keep stdout clean for the SIM_RESULT line: forward all game logs to stderr.
const quietConsole = {};
['log', 'warn', 'error', 'info', 'debug', 'trace'].forEach((k) => {
  quietConsole[k] = (...args) => { try { process.stderr.write(args.map((a) => String(a)).join(' ') + '\n'); } catch (_) {} };
});

// Record score submissions (tests-only) to quantify XP/tugriki awarded per run.
const simScorePosts = [];

const context = {
  console: quietConsole,
  setTimeout: (fn, ms) => { timers.push(ms); if (typeof fn === 'function') fn(); return 1; },
  setInterval: () => 1,
  clearInterval: () => {},
  clearTimeout: () => {},
  URLSearchParams: class { get() { return 'tok'; } },
  fetch: async (url, opts) => {
    if (url.includes('/api/game/config')) return { json: async () => ({ ok: true, player: playerJson, game: cfgJson, leaderboard: [] }) };
    if (url.includes('/api/game/score')) {
      try { simScorePosts.push(JSON.parse((opts && opts.body) || '{}')); } catch (_) {}
      return { json: async () => ({ ok: true, stats: { best_score: 500, wins_count: 1 }, leaderboard: [] }) };
    }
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
context.elements = elements; // let the in-VM sim read screen state
context.simScorePosts = simScorePosts; // simMain() is re-evaluated inside the VM
context.simTrace = !!process.env.SIM_TRACE;
context.simNoDup = !!process.env.SIM_NO_DUP;
context.simDupCap = Number(process.env.SIM_DUP_CAP) || 0;
// Progression stress (E6 §2): inject meta state without touching game code.
// SIM_META = {"computed_stats": {...}, "allies": {"liza":{"level":5}}, "unlocked_heroes": [...]}
// SIM_CARD_LEVEL = N -> every owned card at level N (1..10).
context.simMeta = process.env.SIM_META ? JSON.parse(process.env.SIM_META) : {};
context.simCardLevel = Math.max(0, Number(process.env.SIM_CARD_LEVEL) || 0);

// Deterministic RNG so the balance assertion is reproducible (override with
// SIM_SEED). The policy order still gets shuffled; only the sample is fixed.
const simSeed = (Number(process.env.SIM_SEED) || 1337) >>> 0;
vm.runInNewContext(
  `(() => { let a = ${simSeed}; Math.random = function () { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; })()`,
  context
);

vm.runInNewContext(fs.readFileSync('static/game/sfx.js', 'utf8'), context);
for (const mf of ['state_vfx.js', 'story_dossier.js', 'deck.js', 'raid.js', 'battle.js', 'profile_tree.js', 'shop_cases.js', 'boot.js']) {
  vm.runInNewContext(fs.readFileSync('static/game/js/' + mf, 'utf8'), context);
}

// The whole simulation runs inside the VM so it can use state/CONFIG/META and
// the real game functions directly. Runs are policy-driven, order randomized.
async function simMain() {
  const RUNS_PER_POLICY = 40;
  const MAX_ACTIONS = 3000;
  const isActive = (id) => !!(elements[id] && elements[id].classList.contains('active'));
  const tick = () => new Promise((r) => setTimeout(r, 0));

  // ---- Smart policy helpers (all read only player-visible state) ----
  const mechId = (b) => (b && b.mechanic && b.mechanic.id) || '';
  const phase2Pierce = () => {
    const b = state.boss;
    return !!(b && b.phase2 && b.phase2Cfg && b.phase2Cfg.pierce_all && b.weakTurns === 0);
  };
  // Mirrors the boss-intent telegraph (visible in the UI) to know what is coming.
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
  // Poison ticks every end of turn and decays 1/turn, so n stacks are worth the
  // triangular number of damage, capped at what the boss has left.
  // Poison: тик сквозь щит, стаки сгорают половиной (ceil), 1 -> 0.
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
  // Expected damage of one card, including block, evade, armour and crit odds.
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
      if (dmg >= b.hp) score += 400; // lethal: end the fight before the boss swings
      score += Math.min(dmg, b.hp);
    }
    if (st.poison) score += poisonWorth(st.poison);
    if (st.burn) { const v = Math.max(b.burn || 0, st.burn); score += Math.min(b.hp, v * (2 + Math.floor(v / 5))) * 0.6; }
    if (st.block) score += blockWorth(st.block, inc);
    if (cid === 'steal_plates') score += (b.block || 0) * 1.3; // denies shield regen (Egor/Vanya)
    if (st.heal) score += Math.min(st.heal, hpDef) * (inc.net >= h.hp || lowHp ? 1.6 : 1);
    if (st.weak) {
      let v = 0.35 * inc.raw * Math.min(st.weak, 2) * 0.5;
      if (inc.p2pierce) v += 0.4 * inc.raw; // weakness also turns off his armour-pierce phase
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
    if (cid === 'fact' && state.hand.includes('steal_plates')) score += 4; // sets up the pair hit
    score -= cost * 0.5;
    if (view.cooldown > 0 && score < 3) return -Infinity; // don't burn a cooldown on a near-no-op
    return score;
  }

  const trace = [];
  async function runOnce(policy) {
    const smart = policy === 'smart';
    const out = { policy, won: false, stage: 1, actions: 0, error: null };
    const snap = () => {
      try {
        return {
          stage: (state.stageIndex || 0) + 1,
          wave: (state.waveIndex || 0) + 1,
          boss: state.boss && state.boss.id,
          creep: !!(state.boss && state.boss.isCreep),
          bossPct: state.boss ? Math.round((state.boss.hp / state.boss.max_hp) * 100) : null,
          hp: state.hero && state.hero.hp,
          items: (state.items || []).length,
          turn: state.battleTurn
        };
      } catch (_) { return null; }
    };
    try {
      // finishRun() writes win text via innerHTML but loss text via textContent,
      // so clear both to avoid counting a stale win from the previous run.
      ['end-badge', 'end-title', 'end-desc'].forEach((id) => {
        if (elements[id]) { elements[id].innerHTML = ''; elements[id].textContent = ''; }
      });
      // Let any pending async finishRun() from the previous run settle before
      // starting; otherwise it repaints screen-end mid-run and aborts the run.
      for (let i = 0; i < 12; i++) await tick();
      startNewRun(false, 'story');
      if (!Array.isArray(state.items)) state.items = [];
      let stuckDeadBoss = 0;

      for (let step = 0; step < MAX_ACTIONS; step++) {
        out.actions = step;
        await tick();

        if (isActive('screen-end')) {
          const badge = elements['end-badge'] ? elements['end-badge'].innerHTML : '';
          const title = elements['end-title'] ? elements['end-title'].innerHTML : '';
          out.won = String(badge).includes('ПОЛНАЯ ПОБЕДА') || String(title).includes('ОПУЩЕНЫ');
          out.stage = out.won ? CONFIG.bosses.length : Math.max(1, (state.stageIndex || 0) + 1);
          out.damage = Math.round((state.totalDamage || 0));
          out.items = (state.items || []).length;
          const cnt = {};
          (state.items || []).forEach((x) => { const k = typeof x === 'string' ? x : (x && x.id); if (k) cnt[k] = (cnt[k] || 0) + 1; });
          out.topDup = Object.values(cnt).reduce((m, v) => Math.max(m, v), 0);
          if (!out.won) out.death = snap();
          return out;
        }

        if (isActive('screen-reward')) {
          const kids = (elements['reward-options'] && elements['reward-options'].children) || [];          if (kids.length) {
            let pick = kids[Math.floor(Math.random() * kids.length)];
            if (smart) {
              const h = state.hero;
              const pref = ['Толстый плед', 'Адреналин Бийска', 'Ножка от стула', 'Прокисший бальзам', 'Термос с кофе', 'Кассовый щит', 'Запасной кабель', 'Лицензия стажёра', 'Мегафон начальника', 'Пробитый баллончик'];
              const itemIdOf = (k) => {
                const m = String(k.innerHTML || '').match(/<strong>([^<]+)<\/strong>/);
                const it = m && ((CONFIG && CONFIG.items) || []).find((x) => x.name === m[1]);
                return it ? it.id : null;
              };
              const owned = (state.items || []).map((e) => (typeof e === 'string' ? e : e && e.id));
              const countOf = (id) => owned.filter((x) => x === id).length;
              const itemKids = kids.filter((k) => itemIdOf(k));
              const unowned = itemKids.filter((k) => !owned.includes(itemIdOf(k)));
              const pickBest = (list) => {
                let best = list[0], bestRank = 99;
                list.forEach((k) => {
                  const rank = pref.findIndex((n) => String(k.innerHTML || '').includes(n));
                  if (rank >= 0 && rank < bestRank) { bestRank = rank; best = k; }
                });
                return best;
              };
              if (simNoDup) {
                // Opt-in: never take a duplicate relic; rest if everything offered is owned.
                pick = unowned.length ? pickBest(unowned) : kids[kids.length - 1];
              } else if (simDupCap > 0) {
                // Opt-in cap: unowned first, else a relic held fewer than N times, else rest.
                if (unowned.length) {
                  pick = pickBest(unowned);
                } else {
                  const dupOk = itemKids.filter((k) => {
                    const id = itemIdOf(k);
                    return owned.includes(id) && countOf(id) < simDupCap;
                  });
                  pick = dupOk.length ? pickBest(dupOk) : kids[kids.length - 1];
                }
              } else if (h.hp < h.maxHp - 8) {
                pick = kids[kids.length - 1]; // rest: heal before the next fight
              } else {
                let bestRank = 99;
                kids.forEach((k) => {
                  const html = String(k.innerHTML || '');
                  const rank = pref.findIndex((n) => html.includes(n));
                  if (rank >= 0 && rank < bestRank) { bestRank = rank; pick = k; }
                });
              }
            }
            pick.onclick();
          }
          await tick();
          continue;
        }

        // Fork step (spec 8.1): А — элита, Б — событие, В — лагерь; внутри события 2-3 выбора.
        const forkModal = elements['modal-fork'];
        if (forkModal && !forkModal.classList.contains('hidden')) {
          const kids = (elements['fork-options'] && elements['fork-options'].children) || [];
          if (kids.length) {
            let pick = kids[0];
            if (smart) {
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
                  const safe = kids.filter((k) => k.dataset && k.dataset.safe === '1');
                  pick = safe.length ? safe[0] : kids[0];
                }
              }
            } else {
              pick = kids.find((k) => k.dataset && k.dataset.fork === 'v') || kids[0];
            }
            pick.onclick();
          }
          await tick();
          continue;
        }

        if (!state || !state.hero || !state.boss) { await tick(); continue; }

        if (state.hero.hp <= 0) {
          await tick(); // let async finishRun(false) paint the end screen
          if (isActive('screen-end')) continue;
          out.won = false;
          out.stage = Math.max(1, (state.stageIndex || 0) + 1);
          out.damage = Math.round((state.totalDamage || 0));
          out.items = (state.items || []).length;
          out.death = snap();
          return out;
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

        if (smart) {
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
            // Lv.1 allies only expose skill 1, so timing is the only real choice:
            // hold the shield when nothing is coming, otherwise use on cooldown.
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
        if (smart) {
          // Toly/the babka punish a 3rd card with Vulnerability: stop at two moves
          // unless a card actually finishes the fight.
          const gossipCap = mechId(state.boss) === 'gossip_vuln';
          const playedThisTurn = state.hero.combo || 0;
          let best = 0.6;
          for (let i = 0; i < state.hand.length; i++) {
            const s = cardScore(i);
            if (s <= best) continue;
            if (gossipCap && playedThisTurn >= 2) {
              const cid = state.hand[i];
              const view = getCardView(cid);
              if (view.cost + (state.hero.cardTax || 0) <= state.hero.energy && estDamage(view, cid) >= state.boss.hp) {
                chosen = i; best = s;
              }
              continue;
            }
            chosen = i; best = s;
          }
        } else {
          const opts = [];
          for (let i = 0; i < state.hand.length; i++) {
            const cid = state.hand[i];
            if (i === state.lockedCardIdx) continue;
            if (state.cardCooldowns && state.cardCooldowns[cid] > 0) continue;
            const view = getCardView(cid);
            if (view.cost + (state.hero.cardTax || 0) <= state.hero.energy) opts.push(i);
          }
          if (opts.length) chosen = opts[Math.floor(Math.random() * opts.length)];
        }

        if (chosen >= 0) {
          playHandCard(chosen);
          await tick();
        } else {
          await endTurn();
          await tick();
        }
      }

      out.error = 'max_actions';
      out.stage = Math.max(1, (state.stageIndex || 0) + 1);
      return out;
    } catch (e) {
      out.error = String((e && e.message) || e);
      try { out.stage = Math.max(1, (state.stageIndex || 0) + 1); } catch (_) {}
      return out;
    }
  }

  const order = [];
  for (let i = 0; i < RUNS_PER_POLICY; i++) order.push('smart', 'spam');
  for (let i = order.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    const tmp = order[i]; order[i] = order[j]; order[j] = tmp;
  }

  const agg = {
    smart: { wins: 0, stages: [], dmg: 0, wi: [], li: [], dup: [], posts: [], xp: 0 },
    spam: { wins: 0, stages: [], dmg: 0, wi: [], li: [], dup: [], posts: [], xp: 0 }
  };
  const errors = [];
  for (const policy of order) {
    const p0 = simScorePosts.length;
    const r = await runOnce(policy);
    const posts = simScorePosts.slice(p0);
    agg[policy].posts.push(posts.length);
    // award_run_rewards(story) = 14 * damage^0.72 per score post (db/profiles.py).
    agg[policy].xp += posts.reduce((s, p) => s + Math.round(14 * Math.pow(Math.max(0, p.damage || 0), 0.72)), 0);
    if (simTrace && policy === 'smart' && r.death) trace.push(r.death);
    agg[policy].stages.push(r.stage);
    agg[policy].dmg += r.damage || 0;
    (r.won ? agg[policy].wi : agg[policy].li).push(r.items || 0);
    if (r.won) agg[policy].dup.push(r.topDup || 0);
    if (r.won) agg[policy].wins += 1;
    if (r.error) errors.push(policy + '#' + agg[policy].stages.length + ': ' + r.error);
  }

  if (simTrace) {
    console.log('TRACE_DEATHS:' + JSON.stringify(trace));
  }

  const avg = (a) => (a.length ? Math.round((a.reduce((s, v) => s + v, 0) / a.length) * 100) / 100 : 0);
  const pack = (a) => ({
    wins: a.wins,
    winrate: a.wins / RUNS_PER_POLICY,
    avgStage: Math.round((a.stages.reduce((s, v) => s + v, 0) / a.stages.length) * 100) / 100,
    avgDamage: Math.round(a.dmg / RUNS_PER_POLICY),
    avgItemsWin: avg(a.wi),
    avgItemsLoss: avg(a.li),
    avgTopDupWin: avg(a.dup),
    avgPosts: avg(a.posts),
    avgXp: Math.round(a.xp / RUNS_PER_POLICY)
  });

  return { runs: RUNS_PER_POLICY, smart: pack(agg.smart), spam: pack(agg.spam), errors };
}

(async () => {
  await listeners['DOMContentLoaded']();
  vm.runInNewContext(
    `META = { profile: { active_hero: 'tanya', active_allies: ['liza','rita'], unlocked_heroes: simMeta.unlocked_heroes || ['tanya'], story_cleared_tanya: true }, allies: simMeta.allies || { liza: { level: 1 }, rita: { level: 1 } }, cards: Object.fromEntries(Object.keys(CONFIG.cards).map(id => [id, simCardLevel || 1])), talents: { computed_stats: simMeta.computed_stats || {} } };`,
    context
  );
  const result = await vm.runInNewContext('(' + simMain.toString() + ')()', context);
  process.stdout.write('SIM_RESULT:' + JSON.stringify(result) + '\n');
})().catch((e) => {
  process.stdout.write('SIM_RESULT:' + JSON.stringify({ fatal: String((e && e.stack) || e) }) + '\n');
  process.exitCode = 1;
});
