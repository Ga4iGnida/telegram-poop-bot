(() => {
  const params = new URLSearchParams(window.location.search);
  const TOKEN = params.get("token") || "";

  let CONFIG = null;
  let PLAYER = { user_id: 0, username: "", display_name: "Гость", authorized: false, stats: null };
  let LEADERBOARD = [];

  let state = null;
  let selectedHandIdx = null;
  let previewingUlt = false;
  let dealAnimationNeeded = false;
  let storyQueue = null;
  let tutActive = false;
  let tutStepIdx = 0;
  let currentSpotEl = null;

  const $ = (id) => document.getElementById(id);

  function hasSeenTutorial() {
    try {
      return !!(window.localStorage && window.localStorage.getItem("tanya_tut_seen_v2") === "1");
    } catch (_) {
      return false;
    }
  }

  function markTutorialSeen() {
    try {
      if (window.localStorage) window.localStorage.setItem("tanya_tut_seen_v2", "1");
    } catch (_) {}
  }

  function escHtml(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function ico(name, size = "px-ico", alt = "") {
    return `<img src="/game/assets/icons/icon_${name}.png" class="${size}" alt="${alt}" />`;
  }

  const screens = {
    menu: $("screen-menu"),
    story: $("screen-story"),
    dossier: $("screen-dossier"),
    leaderboard: $("screen-leaderboard"),
    battle: $("screen-battle"),
    reward: $("screen-reward"),
    end: $("screen-end")
  };

  function showScreen(name) {
    closeTutorial(false);
    closeStoryModal(false);
    Object.values(screens).forEach((el) => el.classList.remove("active"));
    if (screens[name]) screens[name].classList.add("active");
  }

  function shuffle(arr) {
    const a = [...arr];
    for (let i = a.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [a[i], a[j]] = [a[j], a[i]];
    }
    return a;
  }

  function triggerAnim(el, cls) {
    if (!el) return;
    el.classList.remove(cls);
    void el.offsetWidth;
    el.classList.add(cls);
  }

  function spawnFloat(layerId, text, kind = "dmg") {
    const layer = $(layerId);
    if (!layer) return;
    const span = document.createElement("span");
    span.className = `float-num float-${kind}`;
    span.textContent = text;
    span.style.left = `${40 + Math.round(Math.random() * 20)}%`;
    layer.appendChild(span);
    setTimeout(() => span.remove(), 900);
  }

  function showAllyCutin(allyId, skillName = "", effectTxt = "") {
    const ally = CONFIG && CONFIG.allies[allyId];
    if (!ally) return;
    const el = $("ally-cutin");
    $("cutin-avatar").src = ally.avatar;
    $("cutin-name").textContent = skillName ? `${ally.name} · ${skillName}` : ally.name;
    $("cutin-quote").textContent = ally.quote;
    const effEl = $("cutin-effect");
    if (effEl) effEl.textContent = effectTxt || "";
    el.classList.remove("hidden");
    triggerAnim(el, "ally-cutin");
    clearTimeout(el._hideTimer);
    el._hideTimer = setTimeout(() => el.classList.add("hidden"), 1900);
  }

  function shakeBoss() {
    triggerAnim($("boss-zone"), "shake");
    triggerAnim($("boss-portrait-box"), "flash-hit");
  }

  function shakeApp() {
    triggerAnim($("app"), "shake");
    triggerAnim($("dmg-vignette"), "active");
  }

  function logMsg(txt) {
    $("battle-log").textContent = txt;
  }

  async function init() {
    if (window.Telegram && window.Telegram.WebApp) {
      try {
        window.Telegram.WebApp.ready();
        window.Telegram.WebApp.expand();
      } catch (_) {}
    }

    try {
      const resp = await fetch(`/api/game/config?token=${encodeURIComponent(TOKEN)}`);
      const data = await resp.json();
      if (data.ok) {
        CONFIG = data.game;
        PLAYER = data.player;
        LEADERBOARD = data.leaderboard || [];
      }
    } catch (e) {
      console.error("Config load error:", e);
    }

    renderMenuProfile();
    renderStoryChronicle();
    renderDossier();
    renderLeaderboard();
  }

  function renderMenuProfile() {
    const nameTxt = PLAYER.username ? `${PLAYER.display_name} (@${PLAYER.username})` : PLAYER.display_name;
    $("player-name-label").textContent = nameTxt;
    const best = PLAYER.stats ? PLAYER.stats.best_score : 0;
    const wins = PLAYER.stats ? PLAYER.stats.wins_count : 0;
    $("player-best-label").textContent = `Рекорд: ${best} · Побед: ${wins}`;
  }

  function renderStoryChronicle() {
    if (!CONFIG || !CONFIG.story) return;
    const list = $("story-chronicle-list");
    if (!list) return;
    list.innerHTML = "";
    const story = CONFIG.story;
    const sections = [];
    if (story.prologue) sections.push(story.prologue);
    CONFIG.bosses.forEach((b) => {
      const ch = story.chapters && story.chapters[b.id];
      if (ch) sections.push(ch);
    });
    if (story.epilogue) sections.push(story.epilogue);

    sections.forEach((sec) => {
      const card = document.createElement("div");
      card.className = "story-chapter-card";
      const linesHtml = (sec.lines || []).map((ln) => `
        <div class="story-line">
          <img class="story-line-avatar" src="${escHtml(ln.avatar)}" onerror="this.src='/game/assets/card_back.jpg'" alt="${escHtml(ln.speaker)}" />
          <div class="story-line-body">
            <b>${escHtml(ln.speaker)}</b> <span class="muted">(${escHtml(ln.role)})</span>: ${escHtml(ln.text)}
          </div>
        </div>
      `).join("");
      card.innerHTML = `
        <div class="story-chapter-head">
          <strong>${escHtml(sec.title)}</strong>
          <span class="rating-chip">${escHtml(sec.tag)}</span>
        </div>
        ${linesHtml}
      `;
      list.appendChild(card);
    });
  }

  function renderStoryLine() {
    if (!storyQueue || !storyQueue.lines.length) {
      closeStoryModal(true);
      return;
    }
    const ln = storyQueue.lines[storyQueue.idx];
    const total = storyQueue.lines.length;
    $("story-stage-tag").textContent = storyQueue.tag || "VHS·94";
    $("story-modal-title").textContent = storyQueue.title || "";
    $("story-progress").textContent = `${storyQueue.idx + 1} / ${total}`;
    $("story-speaker-avatar").src = ln.avatar || "/game/assets/chars/tanya.jpg";
    $("story-speaker-name").textContent = ln.speaker || "Таня";
    $("story-speaker-role").textContent = ln.role || "";
    $("story-dialogue-text").textContent = ln.text || "";
    const isLast = storyQueue.idx >= total - 1;
    $("btn-story-next").textContent = isLast ? (storyQueue.doneLabel || "В БОЙ!") : "ДАЛЬШЕ →";
  }

  function openStoryScene(scene, doneLabel = "В БОЙ!", onDone = null) {
    if (!scene || !scene.lines || !scene.lines.length) {
      if (onDone) onDone();
      return;
    }
    storyQueue = {
      tag: scene.tag,
      title: scene.title,
      lines: scene.lines,
      idx: 0,
      doneLabel,
      onDone
    };
    renderStoryLine();
    $("modal-story").classList.remove("hidden");
  }

  function closeStoryModal(triggerCallback = true) {
    const modal = $("modal-story");
    if (modal) modal.classList.add("hidden");
    const cb = storyQueue && storyQueue.onDone;
    storyQueue = null;
    if (triggerCallback && typeof cb === "function") cb();
  }

  function clearTutSpotlight() {
    if (currentSpotEl) {
      currentSpotEl.classList.remove("tut-pulse-target");
      currentSpotEl = null;
    }
    const ptr = $("tut-pointer");
    if (ptr) ptr.classList.add("hidden");
  }

  function getTutTargetEl(targetKey) {
    if (!screens.battle || !screens.battle.classList.contains("active")) return null;
    if (targetKey === "hand") {
      const hc = $("hand-cards");
      if (!hc) return null;
      if (state && state.hand && CONFIG) {
        const idx = state.hand.findIndex((cid, i) => i !== state.lockedCardIdx && getCardCost(CONFIG.cards[cid]) <= state.hero.energy);
        if (idx >= 0 && hc.children[idx]) return hc.children[idx];
      }
      return hc.children[0] || hc;
    }
    if (targetKey === "play_btn") return $("btn-play-selected");
    if (targetKey === "boss_intent") return $("boss-intent");
    if (targetKey === "end_turn") return $("btn-end-turn");
    if (targetKey === "allies") return $("allies-col");
    if (targetKey === "rage") return $("hero-rage-wrap");
    return null;
  }

  function positionTutorialUI() {
    const coach = $("tut-coach");
    const ptr = $("tut-pointer");
    if (!tutActive || !coach || coach.classList.contains("hidden")) return;

    const steps = (CONFIG && CONFIG.tutorial) || [];
    const st = steps[tutStepIdx];
    if (!st) return;

    const modalAlly = $("modal-ally");
    const allyOpen = modalAlly && !modalAlly.classList.contains("hidden");
    const storyModal = $("modal-story");
    const storyOpen = storyModal && !storyModal.classList.contains("hidden");
    if (allyOpen || storyOpen) {
      clearTutSpotlight();
      return;
    }

    clearTutSpotlight();
    const targetEl = getTutTargetEl(st.target);
    if (!targetEl) return;

    targetEl.classList.add("tut-pulse-target");
    currentSpotEl = targetEl;

    if (ptr && typeof targetEl.getBoundingClientRect === "function") {
      const r = targetEl.getBoundingClientRect();
      if (r && (r.width > 0 || r.height > 0)) {
        const vw = window.innerWidth || 420;
        const vh = window.innerHeight || 740;
        const pointAbove = st.target === "hand" || st.target === "play_btn" || st.target === "end_turn";
        const arrowEl = $("tut-pointer-arrow");
        const labelEl = $("tut-pointer-label");
        if (arrowEl) arrowEl.textContent = pointAbove ? "▼" : "▲";
        if (labelEl) labelEl.textContent = st.pointer || "СЮДА";
        const cx = Math.max(76, Math.min(vw - 76, r.left + r.width / 2));
        const topPx = pointAbove ? Math.max(54, r.top - 32) : Math.min(vh - 38, r.bottom + 6);
        ptr.style.left = `${Math.round(cx)}px`;
        ptr.style.top = `${Math.round(topPx)}px`;
        ptr.classList.remove("hidden");
      }
    }
  }

  function renderTutorialStep() {
    const steps = (CONFIG && CONFIG.tutorial) || [];
    const inBattle = !!(screens.battle && screens.battle.classList.contains("active"));
    if (!steps.length || !inBattle) {
      closeTutorial(false);
      return;
    }
    if (tutStepIdx < 0) tutStepIdx = 0;
    if (tutStepIdx >= steps.length) tutStepIdx = steps.length - 1;

    const st = steps[tutStepIdx];
    const coach = $("tut-coach");
    if (!coach) return;

    $("tut-step-badge").textContent = `${tutStepIdx + 1}/${steps.length}`;
    $("tut-title").textContent = st.title;
    $("tut-body").textContent = st.body;
    $("tut-tip").textContent = st.tip || "";

    const iconsBar = $("tut-icons");
    iconsBar.innerHTML = (st.icons || []).map((item) => {
      const pic = item.icon
        ? ico(item.icon, "px-ico-sm")
        : `<img src="${escHtml(item.avatar)}" class="px-ico-sm" style="border:1px solid #d4b97c;" alt="" />`;
      return `<span class="tut-ico-chip">${pic}<span>${escHtml(item.label)}</span></span>`;
    }).join("");

    coach.classList.remove("tut-pos-top", "tut-pos-bottom");
    coach.classList.add(`tut-pos-${st.pos === "bottom" ? "bottom" : "top"}`);

    const nextBtn = $("btn-tut-next");
    const canAllySkip = st.id === "call_ally" && state && state.allies.liza.cd > 0 && state.allies.rita.cd > 0;
    const showNext = st.mode === "ack" || canAllySkip;
    nextBtn.classList.toggle("hidden", !showNext);
    if (showNext) {
      nextBtn.textContent = tutStepIdx >= steps.length - 1 ? "ДОБИВАЙ!" : "ДАЛЬШЕ →";
    }

    coach.classList.remove("hidden");
    positionTutorialUI();
  }

  function openTutorial(startIdx = 0) {
    if (!CONFIG || !CONFIG.tutorial || !CONFIG.tutorial.length) return;
    if (!screens.battle || !screens.battle.classList.contains("active")) {
      startNewRun(true);
      return;
    }
    tutActive = true;
    tutStepIdx = startIdx;
    renderTutorialStep();
  }

  function advanceTutorial(expectedId) {
    if (!tutActive) return;
    const steps = (CONFIG && CONFIG.tutorial) || [];
    const cur = steps[tutStepIdx];
    if (!cur || cur.id !== expectedId) return;
    if (tutStepIdx >= steps.length - 1) {
      closeTutorial(true);
      return;
    }
    tutStepIdx += 1;
    renderTutorialStep();
  }

  function closeTutorial(markSeen = true) {
    tutActive = false;
    if (markSeen) markTutorialSeen();
    clearTutSpotlight();
    const coach = $("tut-coach");
    if (coach) coach.classList.add("hidden");
  }

  function renderDossier() {
    if (!CONFIG) return;
    const list = $("dossier-list");
    list.innerHTML = "";
    CONFIG.bosses.forEach((b) => {
      const div = document.createElement("div");
      div.className = "dossier-item";
      div.innerHTML = `
        <img src="${b.avatar}" onerror="this.src='/game/assets/card_back.jpg'" alt="${b.name}" />
        <div class="dossier-meta">
          <div><strong>${b.stage}. ${b.name}</strong><span class="rating-chip">${b.rating}/10</span></div>
          <div style="color:#d8b870;margin:2px 0;">${b.subtitle}</div>
          <div class="muted">${b.trait} (HP: ${b.max_hp})</div>
        </div>
      `;
      list.appendChild(div);
    });
  }

  function renderLeaderboard() {
    const list = $("leaderboard-list");
    list.innerHTML = "";
    if (!LEADERBOARD.length) {
      list.innerHTML = `<div class="dossier-item"><div class="dossier-meta">Пока пусто. Стань первым, кто разъебёт Никиту (10/10)!</div></div>`;
      return;
    }
    LEADERBOARD.forEach((r) => {
      const isMe = PLAYER.user_id && r.user_id === PLAYER.user_id;
      const div = document.createElement("div");
      div.className = `lb-item ${isMe ? "lb-me" : ""}`;
      const uname = r.username ? ` (@${escHtml(r.username)})` : "";
      const turns = r.best_turns ? ` · ${ico("energy", "px-ico-sm")} ${r.best_turns}х` : "";
      const rankBadge = r.rank === 1 ? `${ico("trophy", "px-ico-sm")} #1` : `#${r.rank}`;
      div.innerHTML = `
        <div>
          <strong>${rankBadge} ${escHtml(r.display_name)}${uname}</strong>
          <div class="muted">Макс этап: ${r.max_stage}/8 · Побед: ${r.wins_count}${turns}</div>
        </div>
        <div style="text-align:right;">
          <strong style="color:#d8b870;font-size:16px;font-family:var(--font-pixel);">${r.best_score}</strong>
          <div class="muted">очков</div>
        </div>
      `;
      list.appendChild(div);
    });
  }

  // --- RUN LIFECYCLE ---

  function startNewRun(forceTut = false) {
    if (!CONFIG) return;
    window.GameSFX.click();
    const starterDeck = [];
    Object.values(CONFIG.cards).forEach((card) => {
      if (card.starter) {
        for (let i = 0; i < (card.copies || 1); i++) {
          starterDeck.push(card.id);
        }
      }
    });

    state = {
      stageIndex: 0,
      score: 0,
      totalTurns: 0,
      totalDamage: 0,
      forceTutorial: forceTut === true,
      deck: starterDeck,
      hero: {
        hp: CONFIG.hero.max_hp,
        maxHp: CONFIG.hero.max_hp,
        block: 0,
        energy: CONFIG.hero.energy_per_turn,
        maxEnergy: CONFIG.hero.energy_per_turn,
        rage: 0,
        reflectTurns: 0,
        poison: 0,
        burn: 0,
        vulnerableTurns: 0,
        cardTax: 0,
        healCut: false,
        energyPenaltyNext: 0,
        handPenaltyNext: 0,
        passiveUsed: false
      },
      allies: {
        liza: { cd: 1 },
        rita: { cd: 1 }
      },
      boss: null,
      drawPile: [],
      hand: [],
      discardPile: [],
      lockedCardIdx: -1,
      battleTurn: 0,
      busy: false
    };

    startBossBattle(0);
  }

  function startBossBattle(idx) {
    const tpl = CONFIG.bosses[idx];
    state.stageIndex = idx;
    state.battleTurn = 1;
    state.totalTurns += 1;
    state.busy = false;
    selectedHandIdx = null;
    previewingUlt = false;
    state.lockedCardIdx = -1;

    // Сброс временных дебаффов между боями
    state.hero.block = 0;
    state.hero.poison = 0;
    state.hero.burn = 0;
    state.hero.vulnerableTurns = 0;
    state.hero.cardTax = 0;
    state.hero.healCut = false;
    state.hero.energyPenaltyNext = 0;
    state.hero.handPenaltyNext = 0;
    state.hero.reflectTurns = 0;
    state.hero.energy = state.hero.maxEnergy;

    state.allies.liza.cd = CONFIG.allies.liza.initial_cd ?? 1;
    state.allies.rita.cd = CONFIG.allies.rita.initial_cd ?? 1;

    state.boss = {
      ...tpl,
      hp: tpl.max_hp,
      block: 0,
      atkBonus: 0,
      poison: 0,
      weakTurns: 0,
      vulnTurns: 0,
      evadeTurns: 0,
      stunned: false,
      phase2: false,
      moveIndex: 0,
      nextMove: null
    };

    state.drawPile = shuffle(state.deck);
    state.hand = [];
    state.discardPile = [];
    drawCards(4);
    dealAnimationNeeded = true;
    pickNextBossMove();

    logMsg(`${tpl.name} (${tpl.rating}/10): ${tpl.intro}`);
    showScreen("battle");
    renderBattle();

    // На кнопке "ОБУЧЕНИЕ" сразу стартует живой интерактивный разбор первого боя
    if (idx === 0 && state.forceTutorial) {
      state.forceTutorial = false;
      openTutorial(0);
      return;
    }

    // В обычном забеге: сначала диалог девочек / переходная сценка, затем на 1-м бое интерактивное обучение
    const scene = idx === 0 && CONFIG.story && CONFIG.story.prologue
      ? CONFIG.story.prologue
      : (CONFIG.story && CONFIG.story.chapters && CONFIG.story.chapters[tpl.id]);

    if (scene && scene.lines && scene.lines.length) {
      openStoryScene(scene, "В БОЙ!", () => {
        if (idx === 0 && !hasSeenTutorial()) {
          openTutorial(0);
        }
      });
    } else if (idx === 0 && !hasSeenTutorial()) {
      openTutorial(0);
    }
  }

  function drawCards(count) {
    for (let i = 0; i < count; i++) {
      if (state.hand.length >= 6) break;
      if (state.drawPile.length === 0) {
        if (state.discardPile.length === 0) break;
        state.drawPile = shuffle(state.discardPile);
        state.discardPile = [];
      }
      state.hand.push(state.drawPile.pop());
    }
  }

  function pickNextBossMove() {
    const b = state.boss;
    const moves = b.moves;
    if (b.id === "vova" && state.battleTurn <= 2) {
      b.nextMove = moves[0];
    } else if (b.id === "nikita" && state.battleTurn % 4 === 3) {
      b.nextMove = moves[2];
    } else {
      const m = moves[b.moveIndex % moves.length];
      b.moveIndex++;
      b.nextMove = m;
    }
  }

  function dealDamageToBoss(rawDmg, { pierce = false, direct = true } = {}) {
    const b = state.boss;
    let dmg = rawDmg;
    if (b.vulnTurns > 0) dmg = Math.round(dmg * 1.35);
    if (direct && b.evadeTurns > 0) dmg = Math.round(dmg * 0.6);
    dmg = Math.max(1, dmg);

    let actualDmg = dmg;
    if (!pierce && b.block > 0) {
      const absorbed = Math.min(b.block, dmg);
      b.block -= absorbed;
      actualDmg -= absorbed;
    }
    b.hp = Math.max(0, b.hp - actualDmg);
    state.totalDamage += actualDmg;

    spawnFloat("boss-float-layer", actualDmg > 0 ? `-${actualDmg}` : "БЛОК!", actualDmg >= 20 ? "crit" : "dmg");
    triggerAnim($("hero-portrait-box"), "lunge-up");
    shakeBoss();

    if (b.id === "vlad2" && !b.phase2 && b.hp > 0 && b.hp <= b.max_hp * 0.5) {
      b.phase2 = true;
      b.atkBonus += 7;
      logMsg("Влад №2 срывает маску и впадает в бешенство (+7 к урону)!");
    }
    if (b.id === "nikita" && !b.phase2 && b.hp > 0 && b.hp <= b.max_hp * 0.4) {
      b.phase2 = true;
      b.atkBonus += 8;
      state.hero.rage = Math.min(100, state.hero.rage + 35);
      logMsg("Лиза: «Он маленький, ему ещё жить!» · Таня: «Пиздеть меньше будет!» (+35% Ярости)");
    }

    return actualDmg;
  }

  function dealDamageToHero(rawDmg, { pierceHalf = false } = {}) {
    const h = state.hero;
    let dmg = rawDmg + (state.boss.atkBonus || 0);
    if (state.boss.weakTurns > 0) dmg = Math.round(dmg * 0.65);
    if (h.vulnerableTurns > 0) dmg = Math.round(dmg * 1.25);
    dmg = Math.max(0, dmg);

    const effectiveBlock = pierceHalf ? Math.floor(h.block / 2) : h.block;
    const blocked = Math.min(effectiveBlock, dmg);
    h.block = Math.max(0, h.block - blocked);
    const hpLost = Math.max(0, dmg - blocked);
    h.hp = Math.max(0, h.hp - hpLost);

    triggerAnim($("boss-portrait-box"), "lunge-down");

    if (hpLost > 0) {
      h.rage = Math.min(100, h.rage + Math.min(25, Math.ceil(hpLost * 1.2)));
      spawnFloat("hero-float-layer", `-${hpLost}`, hpLost >= 20 ? "crit" : "dmg");
      shakeApp();
      window.GameSFX.bossHit();
    } else {
      spawnFloat("hero-float-layer", "БЛОК!", "shield");
      triggerAnim($("hero-portrait-box"), "flash-shield");
      window.GameSFX.shield();
    }

    // Отражение щита Лизы
    if (h.reflectTurns > 0 && dmg > 0 && state.boss.hp > 0) {
      const refl = Math.max(3, Math.round(dmg * 0.5));
      dealDamageToBoss(refl, { pierce: true, direct: false });
    }

    // Пассивка Лизы «Лиза, не плакать» (<26 HP один раз за бой)
    if (h.hp > 0 && h.hp <= 26 && !h.passiveUsed) {
      h.passiveUsed = true;
      h.hp = Math.min(h.maxHp, h.hp + 12);
      h.energy += 1;
      spawnFloat("hero-float-layer", "+12 HP", "heal");
      logMsg("Лиза запаниковала! Таня: «Лиза, не плакать!» (+12 HP и +1 ОД)");
    }

    return hpLost;
  }

  function addHeroBlock(amount) {
    state.hero.block += amount;
    spawnFloat("hero-float-layer", `+${amount} ЩИТ`, "shield");
    triggerAnim($("hero-portrait-box"), "flash-shield");
    window.GameSFX.shield();
  }

  function healHero(amount) {
    const h = state.hero;
    const actual = h.healCut ? Math.floor(amount * 0.5) : amount;
    h.healCut = false;
    h.hp = Math.min(h.maxHp, h.hp + actual);
    spawnFloat("hero-float-layer", `+${actual} HP`, "heal");
    triggerAnim($("hero-portrait-box"), "flash-heal");
    window.GameSFX.heal();
    return actual;
  }

  function getCardCost(card) {
    return card.cost + (state.hero.cardTax || 0);
  }

  function playHandCard(idx) {
    if (state.busy) return;
    if (idx === state.lockedCardIdx) {
      logMsg("Денис заблокировал эту карту на этот ход!");
      return;
    }

    const cardId = state.hand[idx];
    const card = CONFIG.cards[cardId];
    const cost = getCardCost(card);

    if (state.hero.energy < cost) {
      logMsg("Не хватает энергии!");
      return;
    }

    state.hero.energy -= cost;
    state.hero.cardTax = 0;
    state.hand.splice(idx, 1);
    if (state.lockedCardIdx > idx) state.lockedCardIdx--;
    else if (state.lockedCardIdx === idx) state.lockedCardIdx = -1;
    state.discardPile.push(cardId);
    selectedHandIdx = null;
    previewingUlt = false;

    const b = state.boss;
    const h = state.hero;
    let msg = "";

    switch (cardId) {
      case "chair_pgvgv": {
        const dealt = dealDamageToBoss(15);
        h.rage = Math.min(100, h.rage + 15);
        window.GameSFX.heavyHit();
        if (Math.random() < 0.25 && b.hp > 0) {
          b.stunned = true;
          spawnFloat("boss-float-layer", "СТАН!", "crit");
          msg = `Стул из ПГВГВ! -${dealt} HP + ${b.name} ОГЛУШЁН!`;
        } else {
          msg = `Стулом по хребту! ${b.name} получил ${dealt} урона.`;
        }
        break;
      }
      case "idi_v_pen": {
        const dealt = dealDamageToBoss(6);
        addHeroBlock(7);
        if (b.atkBonus > 0) b.atkBonus = Math.max(0, b.atkBonus - 3);
        h.rage = Math.min(100, h.rage + 8);
        window.GameSFX.hit();
        msg = `«Иди в пень!» -${dealt} HP врагу, +7 Брони.`;
        break;
      }
      case "fact": {
        const dealt = dealDamageToBoss(5, { pierce: true, direct: false });
        window.GameSFX.hit();
        if (b.hp <= b.max_hp * 0.5) {
          h.energy += 1;
          msg = `«Факт!» ${dealt} чистого урона + 1 ОД (у бывшего <=50% HP)!`;
        } else {
          msg = `«Факт!» ${dealt} урона сквозь броню.`;
        }
        break;
      }
      case "tarelochnitsa": {
        b.weakTurns = Math.max(b.weakTurns, 2);
        const dealt = dealDamageToBoss(4, { pierce: true, direct: false });
        window.GameSFX.click();
        msg = `«Я тарелочница!» ${b.name} ослаблен (-35% урона на 2 хода, -${dealt} HP).`;
        break;
      }
      case "steal_plates": {
        const stolen = b.block;
        b.block = 0;
        addHeroBlock(stolen + 5);
        const dealt = dealDamageToBoss(9);
        window.GameSFX.heavyHit();
        msg = `Номера спизжены! Украдено ${stolen} брони, ещё +5 себе и -${dealt} HP!`;
        break;
      }
      case "balms_6": {
        b.poison += 5;
        spawnFloat("boss-float-layer", "ЯД +5", "dmg");
        window.GameSFX.click();
        msg = `Оставлены 6 бальзамов! Наложено 5 стаков Яда.`;
        break;
      }
      case "true_crime": {
        const healed = healHero(6);
        addHeroBlock(5);
        h.rage = Math.min(100, h.rage + 15);
        msg = `Тру-крайм перед сном: +${healed} HP, +5 Брони, +15% Ярости.`;
        break;
      }
      case "upsell_inflave": {
        addHeroBlock(10);
        const healed = healHero(8);
        drawCards(2);
        dealAnimationNeeded = true;
        msg = `План 22к выполнен! +10 Брони, +${healed} HP и +2 карты.`;
        break;
      }
      case "threat_contract": {
        const dmg = Math.round(12 + b.rating * 1.5);
        const dealt = dealDamageToBoss(dmg, { direct: false });
        h.rage = Math.min(100, h.rage + 15);
        window.GameSFX.heavyHit();
        msg = `Угроза по контракту! Урон по ${b.rating}/10: -${dealt} HP!`;
        break;
      }
      case "biysk_bar": {
        const dealt = dealDamageToBoss(13);
        h.hp = Math.max(1, h.hp - 5);
        h.energy += 2;
        h.rage = Math.min(100, h.rage + 25);
        spawnFloat("hero-float-layer", "-5 HP", "dmg");
        window.GameSFX.heavyHit();
        msg = `Бар в Бийске! -${dealt} HP врагу, +2 ОД и +25% Ярости!`;
        break;
      }
      case "poop_stamp": {
        b.vulnTurns = Math.max(b.vulnTurns, 2);
        drawCards(1);
        dealAnimationNeeded = true;
        spawnFloat("boss-float-layer", "+35% УР.", "crit");
        window.GameSFX.click();
        msg = `Метка Ботяры поставлена! ${b.name} получает +35% урона.`;
        break;
      }
      case "pohui": {
        addHeroBlock(15);
        h.poison = 0;
        h.burn = 0;
        h.vulnerableTurns = 0;
        h.healCut = false;
        drawCards(1);
        dealAnimationNeeded = true;
        msg = `Железный похуизм: +15 Брони, все дебаффы сняты!`;
        break;
      }
    }

    logMsg(msg);
    if (!checkBattleOutcome()) {
      renderBattle();
      advanceTutorial("play_card");
    }
  }

  function getUltInfo() {
    return (CONFIG && CONFIG.hero && CONFIG.hero.ult) || {
      name: "БИЙСКИЙ РАЗНОС",
      dmg: 28,
      dmg_high: 38,
      block: 12,
      desc: "28 чистого урона сквозь броню (38 по бывшим 8-10/10!), +12 Щита и 100% СТАН на 1 ход.",
      flavor: "При 100% Ярости Бийска бывшим не поможет даже броня."
    };
  }

  function showUltPreview() {
    if (!state || state.busy) return;
    selectedHandIdx = null;
    previewingUlt = true;
    renderBattle();
  }

  function renderUltPreview() {
    const ult = getUltInfo();
    const rage = state.hero.rage;
    const isReady = rage >= 100;
    const expectedDmg = state.boss && state.boss.rating >= 8 ? ult.dmg_high : ult.dmg;
    $("card-preview").classList.remove("hidden");
    $("preview-title").innerHTML = `${ico("rage", "px-ico-sm")} ${escHtml(ult.name)} (${rage}% / 100%)`;
    $("preview-desc").textContent = `Сейчас по боссу: ${expectedDmg} ур. сквозь броню, +${ult.block} Щита, СТАН (1 ход). ${ult.desc}`;
    $("preview-flavor").textContent = ult.flavor;
    const playBtn = $("btn-play-selected");
    playBtn.disabled = !isReady || state.busy;
    playBtn.innerHTML = isReady ? `${ico("rage", "px-ico-sm")} УЛЬТА!` : `${ico("lock", "px-ico-sm")} НАКОПИ 100%`;
  }

  function showUltFx(dealt) {
    const overlay = $("ult-overlay");
    if (!overlay) return;
    const fxDesc = $("ult-fx-desc");
    if (fxDesc) {
      fxDesc.textContent = `-${dealt} ур. сквозь броню · +12 Щит · СТАН (1 ход)`;
    }
    overlay.classList.remove("hidden");
    triggerAnim(overlay, "ult-overlay");
    triggerAnim($("app"), "ult-quake");
    triggerAnim($("boss-portrait-box"), "ult-boss-hit");
    triggerAnim($("hero-portrait-box"), "flash-shield");
    triggerAnim($("hero-stats-box"), "flash-shield");
    clearTimeout(overlay._hideTimer);
    overlay._hideTimer = setTimeout(() => overlay.classList.add("hidden"), 1150);
  }

  function triggerUlt() {
    if (!state || state.busy) return;
    if (state.hero.rage < 100) {
      window.GameSFX.click();
      showUltPreview();
      logMsg(`Ярость Бийска: ${state.hero.rage}%/100%. Нужно 100% для «БИЙСКОГО РАЗНОСА»!`);
      return;
    }
    const ult = getUltInfo();
    selectedHandIdx = null;
    previewingUlt = false;
    state.hero.rage = 0;
    const isHighScum = state.boss.rating >= 8;
    const dmg = isHighScum ? ult.dmg_high : ult.dmg;
    const dealt = dealDamageToBoss(dmg, { pierce: true, direct: false });
    addHeroBlock(ult.block);
    state.boss.stunned = true;
    showUltFx(dealt);
    spawnFloat("boss-float-layer", `-${dealt} РАЗНОС!`, "crit");
    spawnFloat("boss-float-layer", "СТАН!", "crit");
    window.GameSFX.heavyHit();
    logMsg(`УЛЬТА «БИЙСКИЙ РАЗНОС»! -${dealt} чистого урона, +${ult.block} Брони и СТАН!`);
    if (!checkBattleOutcome(1150)) {
      renderBattle();
    }
  }

  function openAllyModal(allyId) {
    if (state.busy) return;
    if (state.allies[allyId].cd > 0) return;
    const ally = CONFIG.allies[allyId];
    $("modal-ally-title").textContent = `${ally.name} — ${ally.title}`;
    $("modal-ally-quote").textContent = ally.quote;

    const container = $("modal-ally-skills");
    container.innerHTML = "";
    ally.skills.forEach((sk) => {
      const btn = document.createElement("button");
      btn.className = "ally-skill-choice";
      btn.innerHTML = `
        <img class="ally-skill-art" src="${sk.art}" onerror="this.src='/game/assets/card_back.jpg'" alt="${sk.name}" />
        <div class="ally-skill-text">
          <strong>${sk.name}</strong>
          <span>${sk.desc}</span>
        </div>
      `;
      btn.onclick = () => executeAllySkill(allyId, sk.id);
      container.appendChild(btn);
    });

    $("modal-ally").classList.remove("hidden");
    positionTutorialUI();
  }

  function executeAllySkill(allyId, skillId) {
    $("modal-ally").classList.add("hidden");
    state.allies[allyId].cd = CONFIG.allies[allyId].cooldown;
    previewingUlt = false;

    const b = state.boss;
    const h = state.hero;
    let msg = "";
    let cutinTitle = "";
    let cutinEffect = "";

    if (skillId === "liza_shield") {
      addHeroBlock(14);
      h.reflectTurns = 1;
      const dealt = dealDamageToBoss(6, { pierce: true, direct: false });
      cutinTitle = "Черствая тварь";
      cutinEffect = `+14 Щита, Отражение 50% и -${dealt} HP!`;
      msg = `Лиза: «Я бессердечная черствая тварь!» (+14 Брони, Отражение, -${dealt} HP)`;
    } else if (skillId === "liza_table") {
      b.block = 0;
      b.atkBonus = 0;
      b.weakTurns = Math.max(b.weakTurns, 2);
      const dealt = dealDamageToBoss(8, { pierce: true, direct: false });
      window.GameSFX.hit();
      cutinTitle = "Где табличка?!";
      cutinEffect = `Сняла броню/ярость, -${dealt} HP и -35% АТК!`;
      msg = `Лиза: «Где табличка?! А минусы будут?!» (снята броня/ярость, -${dealt} HP, враг ослаблен)`;
    } else if (skillId === "rita_bat") {
      const base = b.rating >= 8 ? 26 : 18;
      const dealt = dealDamageToBoss(base, { pierce: true, direct: false });
      b.weakTurns = Math.max(b.weakTurns, 2);
      window.GameSFX.heavyHit();
      cutinTitle = "Бита от бабушки";
      cutinEffect = `-${dealt} HP сквозь броню и -35% АТК врага!`;
      msg = `Рита с битой от бабушки! -${dealt} HP сквозь броню + враг ослаблен!`;
    } else if (skillId === "rita_carbonara") {
      const healed = healHero(18);
      h.poison = 0;
      h.burn = 0;
      h.vulnerableTurns = 0;
      h.healCut = false;
      cutinTitle = "Домашняя карбонара";
      cutinEffect = `+${healed} HP и сняла все дебаффы!`;
      msg = `Рита отобрала кириешки и принесла карбонару! +${healed} HP и чистка дебаффов!`;
    }

    showAllyCutin(allyId, cutinTitle, cutinEffect);
    logMsg(msg);
    if (!checkBattleOutcome()) {
      renderBattle();
      advanceTutorial("call_ally");
    }
  }

  async function endTurn() {
    if (!state || state.busy) return;
    state.busy = true;
    selectedHandIdx = null;
    renderBattle();

    let finished = false;
    try {
      const h = state.hero;
      const b = state.boss;

      state.discardPile.push(...state.hand);
      state.hand = [];
      state.lockedCardIdx = -1;
      selectedHandIdx = null;
      previewingUlt = false;

      if (h.burn > 0) {
        if (b.block <= 0 && b.id === "denis") {
          h.burn = 0;
          logMsg("Броня Дениса пробита — вентилятор отбит обратно!");
        } else {
          h.hp = Math.max(0, h.hp - h.burn);
          spawnFloat("hero-float-layer", `-${h.burn} ЖАР`, "dmg");
        }
      }
      if (h.poison > 0) {
        h.hp = Math.max(0, h.hp - h.poison);
        spawnFloat("hero-float-layer", `-${h.poison} ЯД`, "dmg");
        h.poison = Math.max(0, h.poison - 1);
      }

      if (checkBattleOutcome()) {
        finished = true;
        return;
      }

      if (b.poison > 0) {
        const pdmg = b.poison;
        b.hp = Math.max(0, b.hp - pdmg);
        spawnFloat("boss-float-layer", `-${pdmg} ЯД`, "dmg");
        b.poison = Math.max(0, b.poison - 1);
        if (checkBattleOutcome()) {
          finished = true;
          return;
        }
      }

      await new Promise((r) => setTimeout(r, 340));

      let didLockAttack = false;
      if (b.stunned) {
        b.stunned = false;
        logMsg(`${b.name} оглушён и пропускает ход!`);
      } else if (b.nextMove) {
        const m = b.nextMove;
        let bossMsg = m.msg;
        switch (m.type) {
          case "attack":
            dealDamageToHero(m.dmg);
            break;
          case "attack_self":
            dealDamageToHero(m.dmg);
            b.hp = Math.max(1, b.hp - m.self_dmg);
            break;
          case "buff":
            b.block += m.block;
            dealDamageToHero(m.dmg);
            break;
          case "multi":
            for (let k = 0; k < (m.hits || 2); k++) {
              dealDamageToHero(m.dmg);
            }
            break;
          case "buff_atk":
            dealDamageToHero(m.dmg);
            b.atkBonus += m.atk_up;
            break;
          case "attack_discard":
            dealDamageToHero(m.dmg);
            h.rage = Math.min(100, h.rage + 6);
            break;
          case "tax":
            dealDamageToHero(m.dmg);
            h.cardTax = 1;
            break;
          case "drain":
            dealDamageToHero(m.dmg);
            b.hp = Math.min(b.max_hp, b.hp + m.heal);
            spawnFloat("boss-float-layer", `+${m.heal}`, "heal");
            break;
          case "poison":
            dealDamageToHero(m.dmg);
            h.poison += m.poison;
            if (m.id === "chips") h.healCut = true;
            break;
          case "burn":
            b.block += m.block || 0;
            dealDamageToHero(m.dmg);
            h.burn = Math.max(h.burn, m.burn);
            break;
          case "lock":
            dealDamageToHero(m.dmg);
            didLockAttack = true;
            break;
          case "evade":
            b.block += m.block;
            b.evadeTurns = 1;
            dealDamageToHero(m.dmg);
            break;
          case "pierce":
            dealDamageToHero(m.dmg, { pierceHalf: true });
            break;
          case "steal_card":
            dealDamageToHero(m.dmg);
            b.hp = Math.min(b.max_hp, b.hp + 10);
            h.handPenaltyNext = 1;
            spawnFloat("boss-float-layer", "+10 HP", "heal");
            break;
          case "vulnerable":
            dealDamageToHero(m.dmg);
            h.vulnerableTurns = 2;
            break;
          case "heavy":
            dealDamageToHero(m.dmg);
            break;
          case "choke":
            dealDamageToHero(m.dmg);
            h.energyPenaltyNext = 1;
            break;
          case "buff_cheat":
            b.block += m.block;
            dealDamageToHero(m.dmg, { pierceHalf: true });
            break;
        }

        if (b.id === "vova" && state.battleTurn === 2) {
          b.atkBonus = Math.max(-4, b.atkBonus - 4);
          bossMsg += " (Вова выдохся! -4 к урону)";
        }

        logMsg(bossMsg);
      }

      if (checkBattleOutcome()) {
        finished = true;
        return;
      }

      // Новый ход Тани
      state.battleTurn++;
      state.totalTurns++;
      h.block = 0;
      h.energy = Math.max(1, h.maxEnergy - h.energyPenaltyNext);
      h.energyPenaltyNext = 0;
      const drawCount = Math.max(2, 4 - h.handPenaltyNext);
      h.handPenaltyNext = 0;

      if (h.reflectTurns > 0) h.reflectTurns--;
      if (h.vulnerableTurns > 0) h.vulnerableTurns--;

      if (b.weakTurns > 0) b.weakTurns--;
      if (b.vulnTurns > 0) b.vulnTurns--;
      if (b.evadeTurns > 0) b.evadeTurns--;

      if (state.allies.liza.cd > 0) state.allies.liza.cd--;
      if (state.allies.rita.cd > 0) state.allies.rita.cd--;

      drawCards(drawCount);
      dealAnimationNeeded = true;
      if (didLockAttack && state.hand.length > 0) {
        state.lockedCardIdx = Math.floor(Math.random() * state.hand.length);
      }
      pickNextBossMove();
    } catch (err) {
      console.error("endTurn error:", err);
      logMsg("Ошибка хода, попробуй ещё раз.");
    } finally {
      if (!finished) {
        state.busy = false;
        renderBattle();
        advanceTutorial("end_turn");
      }
    }
  }

  function checkBattleOutcome(victoryDelayMs = 700) {
    if (state.hero.hp <= 0) {
      state.busy = true;
      closeTutorial(false);
      finishRun(false);
      return true;
    }

    if (state.boss.hp <= 0) {
      state.busy = true;
      closeTutorial(true);
      $("boss-poop-stamp").classList.remove("hidden");
      const b = state.boss;
      const speedBonus = Math.max(20, 180 - state.battleTurn * 16);
      const earned = b.score_reward + speedBonus + state.hero.hp;
      state.score += earned;
      window.GameSFX.win();

      submitScoreToServer(false, state.stageIndex + 1);

      if (state.stageIndex >= CONFIG.bosses.length - 1) {
        setTimeout(() => finishRun(true), victoryDelayMs);
      } else {
        setTimeout(() => openRewardScreen(b, earned), victoryDelayMs);
      }
      return true;
    }
    return false;
  }

  function openRewardScreen(defeatedBoss, earned) {
    $("reward-title").textContent = `${defeatedBoss.name} (${defeatedBoss.rating}/10) повержен!`;
    $("reward-summary").textContent = `+${earned} очков · Текущий счёт: ${state.score}`;

    const unlockPool = shuffle(Object.values(CONFIG.cards).filter((c) => !c.starter));
    const options = unlockPool.slice(0, 2);

    const container = $("reward-options");
    container.innerHTML = "";

    options.forEach((card) => {
      const btn = document.createElement("button");
      btn.className = "reward-choice";
      btn.innerHTML = `
        <img src="${card.art}" onerror="this.src='/game/assets/card_back.jpg'" />
        <div>
          <strong>+Карта: ${escHtml(card.name)} (${card.cost} ${ico("energy", "px-ico-sm")})</strong>
          <div class="muted">${escHtml(card.desc)}</div>
        </div>
      `;
      btn.onclick = () => {
        state.deck.push(card.id);
        window.GameSFX.click();
        startBossBattle(state.stageIndex + 1);
      };
      container.appendChild(btn);
    });

    const restBtn = document.createElement("button");
    restBtn.className = "reward-choice";
    restBtn.innerHTML = `
      <img src="/game/assets/cards/card_carbonara.jpg" onerror="this.src='/game/assets/card_back.jpg'" />
      <div>
        <strong>Кухня с Ритой (Отдых)</strong>
        <div class="muted">Восстанавливает +18 HP Выдержки перед следующим бывшим!</div>
      </div>
    `;
    restBtn.onclick = () => {
      state.hero.hp = Math.min(state.hero.maxHp, state.hero.hp + 18);
      window.GameSFX.heal();
      startBossBattle(state.stageIndex + 1);
    };
    container.appendChild(restBtn);

    showScreen("reward");
  }

  async function submitScoreToServer(won, stageReached) {
    if (!TOKEN) return null;
    try {
      const resp = await fetch("/api/game/score", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          token: TOKEN,
          score: state.score,
          stage: stageReached,
          won,
          turns: Math.max(1, state.totalTurns),
          damage: state.totalDamage
        })
      });
      const data = await resp.json();
      if (data.ok) {
        if (data.stats) PLAYER.stats = data.stats;
        if (data.leaderboard) LEADERBOARD = data.leaderboard;
        renderMenuProfile();
        renderLeaderboard();
      }
      return data;
    } catch (e) {
      console.error("Score submit error:", e);
      return null;
    }
  }

  async function finishRun(won) {
    const stageReached = won ? CONFIG.bosses.length : state.stageIndex + 1;
    if (won) {
      state.score += 500;
      window.GameSFX.win();
      $("end-badge").innerHTML = `${ico("trophy", "px-ico-sm")} ПОЛНАЯ ПОБЕДА!`;
      $("end-title").innerHTML = `ВСЕ БЫВШИЕ ОПУЩЕНЫ В ${ico("poop", "px-ico-md")}!`;
      $("end-desc").textContent = "Никита 10/10 повержен, Лиза и Рита празднуют на Немировича, а в Бийске снова спокойно.";
    } else {
      window.GameSFX.lose();
      $("end-badge").textContent = "ЗАБЕГ ОКОНЧЕН";
      $("end-title").textContent = `${state.boss.name} (${state.boss.rating}/10) дожал`;
      $("end-desc").textContent = "Таня отдохнёт после смены и вернётся с новой битой от бабушки.";
    }

    await submitScoreToServer(won, stageReached);

    $("end-stats-grid").innerHTML = `
      <div class="stat-cell"><strong>${state.score}</strong><div class="muted">Очков за забег</div></div>
      <div class="stat-cell"><strong>${stageReached} / 8</strong><div class="muted">Этап бывших</div></div>
      <div class="stat-cell"><strong>${state.totalTurns}</strong><div class="muted">Всего ходов</div></div>
      <div class="stat-cell"><strong>${state.totalDamage}</strong><div class="muted">Нанесено урона</div></div>
    `;

    showScreen("end");
    if (won && CONFIG.story && CONFIG.story.epilogue) {
      openStoryScene(CONFIG.story.epilogue, "К ИТОГАМ!");
    }
  }

  // --- RENDER BATTLE ---
  function renderBattle() {
    const b = state.boss;
    const h = state.hero;

    $("stage-badge").textContent = `БОЙ ${b.stage}/8`;
    $("score-badge").textContent = `Очки: ${state.score}`;
    $("rating-badge").textContent = `${b.rating}/10`;

    $("boss-name").textContent = b.name;
    $("boss-subtitle").textContent = b.subtitle;
    $("boss-avatar").src = b.avatar;
    $("boss-avatar").onerror = () => { $("boss-avatar").src = "/game/assets/card_back.jpg"; };
    if (b.hp > 0) $("boss-poop-stamp").classList.add("hidden");

    const bPct = Math.max(0, Math.min(100, (b.hp / b.max_hp) * 100));
    $("boss-hp-fill").style.width = `${bPct}%`;
    $("boss-hp-text").textContent = `${b.hp} / ${b.max_hp}`;

    if (b.block > 0) {
      $("boss-block-badge").innerHTML = `${ico("shield", "px-ico-sm")} ${b.block}`;
      $("boss-block-badge").classList.remove("hidden");
    } else {
      $("boss-block-badge").classList.add("hidden");
    }

    const bSt = [];
    if (b.poison > 0) bSt.push(`${ico("poison", "px-ico-sm")} Яд: ${b.poison}`);
    if (b.weakTurns > 0) bSt.push(`${ico("shield", "px-ico-sm")} -35% АТК (${b.weakTurns})`);
    if (b.vulnTurns > 0) bSt.push(`${ico("poop", "px-ico-sm")} Уязвим (${b.vulnTurns})`);
    if (b.evadeTurns > 0) bSt.push(`Дистанция (${b.evadeTurns})`);
    if (b.atkBonus !== 0) bSt.push(`${ico("sword", "px-ico-sm")} АТК ${b.atkBonus > 0 ? "+" : ""}${b.atkBonus}`);
    if (b.stunned) bSt.push(`${ico("rage", "px-ico-sm")} ОГЛУШЁН`);
    $("boss-statuses").innerHTML = bSt.map((s) => `<span class="status-chip">${s}</span>`).join("");

    if (b.stunned) {
      $("boss-intent").innerHTML = `${ico("rage", "px-ico-sm")} Оглушён: пропускает ход!`;
    } else if (b.nextMove) {
      const m = b.nextMove;
      const calcDmg = Math.max(0, Math.round((m.dmg + (b.atkBonus || 0)) * (b.weakTurns > 0 ? 0.65 : 1)));
      const hitsLabel = m.type === "multi" ? ` x${m.hits}` : "";
      $("boss-intent").innerHTML = `${ico("sword", "px-ico-sm")} ${escHtml(m.name)} (${calcDmg}${hitsLabel} ур.)`;
    }

    const hPct = Math.max(0, Math.min(100, (h.hp / h.maxHp) * 100));
    $("hero-hp-fill").style.width = `${hPct}%`;
    $("hero-hp-text").textContent = `${h.hp} / ${h.maxHp}`;
    $("energy-badge").innerHTML = `${ico("energy", "px-ico-sm")} ${h.energy}/${h.maxEnergy}`;

    if (h.block > 0) {
      $("hero-block-badge").innerHTML = `${ico("shield", "px-ico-sm")} ${h.block}`;
      $("hero-block-badge").classList.remove("hidden");
    } else {
      $("hero-block-badge").classList.add("hidden");
    }

    $("hero-rage-fill").style.width = `${h.rage}%`;
    $("hero-rage-text").innerHTML = h.rage >= 100
      ? `${ico("rage", "px-ico-sm")} УЛЬТА ГОТОВА (100%)!`
      : `${ico("rage", "px-ico-sm")} Ярость Бийска: ${h.rage}%`;
    const btnUlt = $("btn-ult");
    btnUlt.disabled = state.busy;
    btnUlt.classList.toggle("ult-ready", h.rage >= 100);
    btnUlt.classList.toggle("ult-locked", h.rage < 100);
    btnUlt.innerHTML = h.rage >= 100
      ? `${ico("rage", "px-ico-sm")} <span>УЛЬТА!</span>`
      : `${ico("rage", "px-ico-sm")} <span>УЛЬТА ?</span>`;

    const hSt = [];
    if (h.reflectTurns > 0) hSt.push(`${ico("shield", "px-ico-sm")} Отражение (${h.reflectTurns})`);
    if (h.poison > 0) hSt.push(`${ico("poison", "px-ico-sm")} Яд ${h.poison}`);
    if (h.burn > 0) hSt.push(`${ico("rage", "px-ico-sm")} Духота -${h.burn}`);
    if (h.vulnerableTurns > 0) hSt.push(`Слухи (${h.vulnerableTurns})`);
    if (h.healCut) hSt.push(`Чипсы (-50% хил)`);
    if (h.cardTax > 0) hSt.push(`${ico("energy", "px-ico-sm")} Налог +1 ОД`);
    $("hero-statuses").innerHTML = hSt.map((s) => `<span class="status-chip">${s}</span>`).join("");

    ["liza", "rita"].forEach((id) => {
      const cd = state.allies[id].cd;
      const btn = $(`btn-ally-${id}`);
      const txt = $(`${id}-cd-txt`);
      btn.disabled = cd > 0 || state.busy;
      txt.textContent = cd > 0 ? `КД: ${cd} х.` : "Готова!";
    });

    const handEl = $("hand-cards");
    handEl.innerHTML = "";
    const shouldDeal = dealAnimationNeeded;
    dealAnimationNeeded = false;

    state.hand.forEach((cid, idx) => {
      const card = CONFIG.cards[cid];
      const cost = getCardCost(card);
      const isLocked = idx === state.lockedCardIdx;
      const canAfford = h.energy >= cost;
      const typeIco = card.type === "attack" ? "sword" : card.type === "defense" ? "shield" : card.type === "heal" ? "hp" : "poison";
      const div = document.createElement("div");
      div.className = `play-card ${shouldDeal ? "deal-in" : ""} ${selectedHandIdx === idx ? "selected" : ""} ${isLocked ? "locked" : ""} ${!canAfford ? "unaffordable" : ""}`;
      if (shouldDeal) div.style.animationDelay = `${idx * 55}ms`;
      div.innerHTML = `
        <div class="card-top">
          <span>${ico(typeIco, "px-ico")}</span>
          <span class="card-cost">${isLocked ? ico("lock", "px-ico-sm") : cost}</span>
        </div>
        <img class="card-art" src="${card.art}" onerror="this.src='/game/assets/card_back.jpg'" alt="${card.name}" />
        <div class="card-name">${card.name}</div>
        <div class="card-short">${card.short_desc || card.desc}</div>
      `;
      div.onclick = () => {
        if (state.busy) return;
        window.GameSFX.click();
        previewingUlt = false;
        if (selectedHandIdx === idx) {
          playHandCard(idx);
        } else {
          selectedHandIdx = idx;
          renderCardPreview(card, cost, isLocked);
          renderBattle();
          advanceTutorial("pick_card");
        }
      };
      handEl.appendChild(div);
    });

    if (previewingUlt) {
      renderUltPreview();
    } else if (selectedHandIdx === null || !state.hand[selectedHandIdx]) {
      $("card-preview").classList.add("hidden");
    } else {
      const card = CONFIG.cards[state.hand[selectedHandIdx]];
      renderCardPreview(card, getCardCost(card), selectedHandIdx === state.lockedCardIdx);
    }

    $("deck-counts").textContent = `Колода: ${state.drawPile.length} | Сброс: ${state.discardPile.length}`;
    $("btn-end-turn").disabled = state.busy;
    if (tutActive) positionTutorialUI();
  }

  function renderCardPreview(card, cost, isLocked) {
    $("card-preview").classList.remove("hidden");
    $("preview-title").innerHTML = `${escHtml(card.name)} (${cost} ${ico("energy", "px-ico-sm")})`;
    $("preview-desc").textContent = card.desc;
    $("preview-flavor").textContent = card.flavor;
    const playBtn = $("btn-play-selected");
    playBtn.disabled = isLocked || state.hero.energy < cost;
    playBtn.innerHTML = isLocked ? `${ico("lock", "px-ico-sm")} ЗАБЛОК.` : `СЫГРАТЬ (${cost} ${ico("energy", "px-ico-sm")})`;
  }

  $("btn-help").onclick = () => {
    window.GameSFX.click();
    if (tutActive) {
      closeTutorial(false);
    } else {
      openTutorial(0);
    }
  };
  $("btn-sound").onclick = () => {
    const on = window.GameSFX.toggle();
    $("btn-sound").innerHTML = ico(on ? "sound" : "sound_off", "px-ico-md", "Звук");
  };
  $("btn-home").onclick = () => {
    window.GameSFX.click();
    showScreen("menu");
  };
  $("btn-start-run").onclick = () => startNewRun(false);
  $("btn-tutorial").onclick = () => {
    window.GameSFX.click();
    startNewRun(true);
  };
  $("btn-story").onclick = () => {
    window.GameSFX.click();
    renderStoryChronicle();
    showScreen("story");
  };
  $("btn-dossier").onclick = () => { window.GameSFX.click(); showScreen("dossier"); };

  $("btn-story-next").onclick = () => {
    window.GameSFX.click();
    if (!storyQueue) {
      closeStoryModal(true);
      return;
    }
    if (storyQueue.idx >= storyQueue.lines.length - 1) {
      closeStoryModal(true);
    } else {
      storyQueue.idx += 1;
      renderStoryLine();
    }
  };
  $("btn-story-skip").onclick = () => {
    window.GameSFX.click();
    closeStoryModal(true);
  };

  $("btn-tut-next").onclick = () => {
    window.GameSFX.click();
    const steps = (CONFIG && CONFIG.tutorial) || [];
    if (tutStepIdx >= steps.length - 1) {
      closeTutorial(true);
    } else {
      tutStepIdx += 1;
      renderTutorialStep();
    }
  };
  $("btn-tut-skip").onclick = () => {
    window.GameSFX.click();
    closeTutorial(true);
  };
  $("btn-leaderboard").onclick = async () => {
    window.GameSFX.click();
    try {
      const r = await fetch("/api/game/leaderboard");
      const d = await r.json();
      if (d.ok) LEADERBOARD = d.leaderboard;
    } catch (_) {}
    renderLeaderboard();
    showScreen("leaderboard");
  };

  document.querySelectorAll("[data-goto]").forEach((btn) => {
    btn.onclick = () => {
      window.GameSFX.click();
      showScreen(btn.dataset.goto);
    };
  });

  $("btn-ally-liza").onclick = () => openAllyModal("liza");
  $("btn-ally-rita").onclick = () => openAllyModal("rita");
  $("btn-close-ally").onclick = () => {
    $("modal-ally").classList.add("hidden");
    if (tutActive) positionTutorialUI();
  };
  $("btn-ult").onclick = triggerUlt;
  $("hero-rage-wrap").onclick = () => {
    window.GameSFX.click();
    showUltPreview();
  };
  $("btn-end-turn").onclick = endTurn;

  $("btn-play-selected").onclick = () => {
    if (previewingUlt) {
      triggerUlt();
    } else if (selectedHandIdx !== null) {
      playHandCard(selectedHandIdx);
    }
  };
  $("btn-cancel-selected").onclick = () => {
    selectedHandIdx = null;
    previewingUlt = false;
    $("card-preview").classList.add("hidden");
    if (tutActive) {
      const steps = (CONFIG && CONFIG.tutorial) || [];
      if (steps[tutStepIdx] && steps[tutStepIdx].id === "play_card") {
        tutStepIdx = 0;
        renderTutorialStep();
      }
    }
    renderBattle();
  };

  $("btn-play-again").onclick = () => startNewRun(false);
  $("btn-end-to-top").onclick = () => { renderLeaderboard(); showScreen("leaderboard"); };
  $("btn-share-score").onclick = () => {
    if (window.TelegramGameProxy && typeof window.TelegramGameProxy.shareScore === "function") {
      window.TelegramGameProxy.shareScore();
    } else if (window.Telegram && window.Telegram.WebApp) {
      window.Telegram.WebApp.close();
    } else {
      alert(`Твой результат: ${state ? state.score : 0} очков сохранён в рейтинге!`);
    }
  };

  window.addEventListener("resize", () => { if (tutActive) positionTutorialUI(); });
  window.addEventListener("DOMContentLoaded", init);
})();
