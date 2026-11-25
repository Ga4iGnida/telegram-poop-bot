(() => {
  const params = new URLSearchParams(window.location.search);
  const TOKEN = params.get("token") || "";

  let CONFIG = null;
  let PLAYER = { user_id: 0, username: "", display_name: "Гость", authorized: false, stats: null };
  let LEADERBOARD = [];

  let state = null;
  let selectedHandIdx = null;
  let activeAllyId = null;

  const $ = (id) => document.getElementById(id);

  const screens = {
    menu: $("screen-menu"),
    dossier: $("screen-dossier"),
    leaderboard: $("screen-leaderboard"),
    battle: $("screen-battle"),
    reward: $("screen-reward"),
    end: $("screen-end")
  };

  function showScreen(name) {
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

  function shakeBoss() {
    const box = $("boss-zone");
    box.classList.remove("shake");
    void box.offsetWidth;
    box.classList.add("shake");
  }

  function shakeApp() {
    const app = $("app");
    app.classList.remove("shake");
    void app.offsetWidth;
    app.classList.add("shake");
  }

  function logMsg(txt) {
    const log = $("battle-log");
    log.textContent = txt;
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
    renderDossier();
    renderLeaderboard();
  }

  function renderMenuProfile() {
    const nameTxt = PLAYER.username ? `${PLAYER.display_name} (@${PLAYER.username})` : PLAYER.display_name;
    $("player-name-label").textContent = `👤 ${nameTxt}`;
    const best = PLAYER.stats ? PLAYER.stats.best_score : 0;
    const wins = PLAYER.stats ? PLAYER.stats.wins_count : 0;
    $("player-best-label").textContent = `Рекорд: ${best} · Побед: ${wins}`;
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
          <div style="color:#c7a967;margin:2px 0;">${b.subtitle}</div>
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
    const medals = { 1: "🥇", 2: "🥈", 3: "🥉" };
    LEADERBOARD.forEach((r) => {
      const isMe = PLAYER.user_id && r.user_id === PLAYER.user_id;
      const div = document.createElement("div");
      div.className = `lb-item ${isMe ? "lb-me" : ""}`;
      const uname = r.username ? ` (@${r.username})` : "";
      const turns = r.best_turns ? ` · ⚡${r.best_turns}х` : "";
      div.innerHTML = `
        <div>
          <strong>${medals[r.rank] || `${r.rank}.`} ${r.display_name}${uname}</strong>
          <div class="muted">Макс этап: ${r.max_stage}/8 · Побед: ${r.wins_count}${turns}</div>
        </div>
        <div style="text-align:right;">
          <strong style="color:#c7a967;font-size:15px;">${r.best_score}</strong>
          <div class="muted">очков</div>
        </div>
      `;
      list.appendChild(div);
    });
  }

  // --- RUN LIFECYCLE ---

  function startNewRun() {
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
        passiveUsed: false
      },
      allies: {
        liza: { cd: 0 },
        rita: { cd: 0 }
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
    selectedHandIdx = null;
    state.lockedCardIdx = -1;

    // Сброс временных дебаффов между боями
    state.hero.block = 0;
    state.hero.poison = 0;
    state.hero.burn = 0;
    state.hero.vulnerableTurns = 0;
    state.hero.cardTax = 0;
    state.hero.healCut = false;
    state.hero.energyPenaltyNext = 0;
    state.hero.reflectTurns = 0;
    state.hero.energy = state.hero.maxEnergy;

    state.allies.liza.cd = 0;
    state.allies.rita.cd = 0;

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
    pickNextBossMove();

    logMsg(`${tpl.name} (${tpl.rating}/10): ${tpl.intro}`);
    showScreen("battle");
    renderBattle();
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
      b.nextMove = moves[0]; // Два толчка первые 2 хода
    } else if (b.id === "nikita" && state.battleTurn % 4 === 3) {
      b.nextMove = moves[2]; // Попытка задушить каждый 4й ход!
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

    // Босс-триггеры фазы 2
    if (b.id === "vlad2" && !b.phase2 && b.hp > 0 && b.hp <= b.max_hp * 0.5) {
      b.phase2 = true;
      b.atkBonus += 4;
      logMsg("💢 Влад №2 срывает маску и впадает в бешенство (+4 к урону)!");
    }
    if (b.id === "nikita" && !b.phase2 && b.hp > 0 && b.hp <= b.max_hp * 0.4) {
      b.phase2 = true;
      b.atkBonus += 4;
      state.hero.rage = Math.min(100, state.hero.rage + 35);
      logMsg("🔥 Лиза: «Он маленький, ему ещё жить!» · Таня: «Пиздеть меньше будет!» (+35% Ярости)");
    }

    shakeBoss();
    return actualDmg;
  }

  function dealDamageToHero(rawDmg, { pierceHalf = false } = {}) {
    const h = state.hero;
    let dmg = rawDmg + (state.boss.atkBonus || 0);
    if (state.boss.weakTurns > 0) dmg = Math.round(dmg * 0.65);
    if (h.vulnerableTurns > 0) dmg = Math.round(dmg * 1.25);
    dmg = Math.max(0, dmg);

    let effectiveBlock = pierceHalf ? Math.floor(h.block / 2) : h.block;
    const blocked = Math.min(effectiveBlock, dmg);
    h.block = Math.max(0, h.block - blocked);
    const hpLost = Math.max(0, dmg - blocked);
    h.hp = Math.max(0, h.hp - hpLost);

    if (hpLost > 0) {
      h.rage = Math.min(100, h.rage + Math.min(25, Math.ceil(hpLost * 1.2)));
      shakeApp();
      window.GameSFX.bossHit();
    } else {
      window.GameSFX.shield();
    }

    // Отражение щита Лизы
    if (h.reflectTurns > 0 && dmg > 0 && state.boss.hp > 0) {
      const refl = Math.max(3, Math.round(dmg * 0.5));
      dealDamageToBoss(refl, { pierce: true, direct: false });
    }

    // Пассивка Лизы «Лиза, не плакать» (<30 HP один раз за бой)
    if (h.hp > 0 && h.hp <= 30 && !h.passiveUsed) {
      h.passiveUsed = true;
      h.hp = Math.min(h.maxHp, h.hp + 12);
      h.energy += 1;
      logMsg("😭 Лиза запаниковала! Таня: «Лиза, не плакать!» (+12 HP и +1 ⚡)");
    }

    return hpLost;
  }

  function healHero(amount) {
    const h = state.hero;
    const actual = h.healCut ? Math.floor(amount * 0.5) : amount;
    h.healCut = false;
    h.hp = Math.min(h.maxHp, h.hp + actual);
    window.GameSFX.heal();
    return actual;
  }

  function getCardCost(card) {
    return card.cost + (state.hero.cardTax || 0);
  }

  function playHandCard(idx) {
    if (state.busy) return;
    if (idx === state.lockedCardIdx) {
      logMsg("🔒 Денис заблокировал эту карту на этот ход!");
      return;
    }

    const cardId = state.hand[idx];
    const card = CONFIG.cards[cardId];
    const cost = getCardCost(card);

    if (state.hero.energy < cost) {
      logMsg("⚡ Не хватает энергии!");
      return;
    }

    state.hero.energy -= cost;
    state.hero.cardTax = 0;
    state.hand.splice(idx, 1);
    if (state.lockedCardIdx > idx) state.lockedCardIdx--;
    else if (state.lockedCardIdx === idx) state.lockedCardIdx = -1;
    state.discardPile.push(cardId);
    selectedHandIdx = null;

    const b = state.boss;
    const h = state.hero;
    let msg = "";

    switch (cardId) {
      case "chair_pgvgv": {
        const dealt = dealDamageToBoss(20);
        h.rage = Math.min(100, h.rage + 15);
        window.GameSFX.heavyHit();
        if (Math.random() < 0.45 && b.hp > 0) {
          b.stunned = true;
          msg = `🪑 Стул из ПГВГВ! -${dealt} HP + ${b.name} ОГЛУШЁН!`;
        } else {
          msg = `🪑 Стулом по хребту! ${b.name} получил ${dealt} урона.`;
        }
        break;
      }
      case "idi_v_pen": {
        const dealt = dealDamageToBoss(9);
        h.block += 10;
        if (b.atkBonus > 0) b.atkBonus = Math.max(0, b.atkBonus - 3);
        h.rage = Math.min(100, h.rage + 8);
        window.GameSFX.hit();
        msg = `🪵 «Иди в пень!» -${dealt} HP врагу, +10 Брони.`;
        break;
      }
      case "fact": {
        const dealt = dealDamageToBoss(8, { pierce: true, direct: false });
        window.GameSFX.hit();
        if (b.hp <= b.max_hp * 0.5) {
          h.energy += 1;
          msg = `📌 «Факт!» ${dealt} чистого урона + 1⚡ (у бывшего <50% HP)!`;
        } else {
          msg = `📌 «Факт!» ${dealt} урона сквозь броню.`;
        }
        break;
      }
      case "tarelochnitsa": {
        b.weakTurns = Math.max(b.weakTurns, 2);
        const dealt = dealDamageToBoss(6, { pierce: true, direct: false });
        window.GameSFX.click();
        msg = `🍽 «Я тарелочница!» ${b.name} в ужасе (-35% урона на 2 хода, -${dealt} HP).`;
        break;
      }
      case "steal_plates": {
        const stolen = b.block;
        b.block = 0;
        h.block += stolen + 6;
        const dealt = dealDamageToBoss(12);
        window.GameSFX.heavyHit();
        msg = `🚗 Номера спизжены! Украдено ${stolen} брони, ещё +6 себе и -${dealt} HP!`;
        break;
      }
      case "balms_6": {
        b.poison += 6;
        window.GameSFX.click();
        msg = `💄 Оставлены 6 бальзамов! Наложено 6 стаков Яда.`;
        break;
      }
      case "true_crime": {
        const healed = healHero(14);
        h.block += 7;
        h.rage = Math.min(100, h.rage + 18);
        msg = `💀 Тру-крайм перед сном: +${healed} HP, +7 Брони, +18% Ярости.`;
        break;
      }
      case "upsell_inflave": {
        h.block += 12;
        const healed = healHero(10);
        drawCards(2);
        msg = `💨 План 22к выполнен! +12 Брони, +${healed} HP и +2 карты.`;
        break;
      }
      case "threat_contract": {
        const dmg = 14 + b.rating * 2;
        const dealt = dealDamageToBoss(dmg, { direct: false });
        h.rage = Math.min(100, h.rage + 15);
        window.GameSFX.heavyHit();
        msg = `🔪 Угроза по контракту! Урон по ${b.rating}/10: -${dealt} HP!`;
        break;
      }
      case "biysk_bar": {
        const dealt = dealDamageToBoss(16);
        h.hp = Math.max(1, h.hp - 4);
        h.energy += 2;
        h.rage = Math.min(100, h.rage + 30);
        window.GameSFX.heavyHit();
        msg = `🍻 Бар в Бийске! -${dealt} HP врагу, +2⚡ и +30% Ярости!`;
        break;
      }
      case "poop_stamp": {
        b.vulnTurns = Math.max(b.vulnTurns, 2);
        drawCards(1);
        window.GameSFX.click();
        msg = `💩 Метка Ботяры поставлена! ${b.name} получает +35% урона.`;
        break;
      }
      case "pohui": {
        h.block += 22;
        h.poison = 0;
        h.burn = 0;
        h.vulnerableTurns = 0;
        h.healCut = false;
        drawCards(1);
        window.GameSFX.shield();
        msg = `🛡 Железный похуизм: +22 Брони, все дебаффы сняты!`;
        break;
      }
    }

    logMsg(msg);
    if (!checkBattleOutcome()) {
      renderBattle();
    }
  }

  function triggerUlt() {
    if (state.busy || state.hero.rage < 100) return;
    state.hero.rage = 0;
    const isHighScum = state.boss.rating >= 8;
    const dmg = isHighScum ? 45 : 32;
    const dealt = dealDamageToBoss(dmg, { pierce: true, direct: false });
    state.hero.block += 14;
    state.boss.stunned = true;
    window.GameSFX.heavyHit();
    logMsg(`🔥 УЛЬТА «БИЙСКИЙ РАЗНОС»! -${dealt} чистого урона, +14 Брони и СТАН!`);
    if (!checkBattleOutcome()) {
      renderBattle();
    }
  }

  function openAllyModal(allyId) {
    if (state.busy) return;
    if (state.allies[allyId].cd > 0) return;
    activeAllyId = allyId;
    const ally = CONFIG.allies[allyId];
    $("modal-ally-title").textContent = `${allyId === "liza" ? "👱‍♀️" : "🐥"} ${ally.name} — ${ally.title}`;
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
  }

  function executeAllySkill(allyId, skillId) {
    $("modal-ally").classList.add("hidden");
    state.allies[allyId].cd = CONFIG.allies[allyId].cooldown;
    const b = state.boss;
    const h = state.hero;
    let msg = "";

    if (skillId === "liza_shield") {
      h.block += 18;
      h.reflectTurns = 2;
      const dealt = dealDamageToBoss(10, { pierce: true, direct: false });
      window.GameSFX.shield();
      msg = `👱‍♀️ Лиза: «Я бессердечная черствая тварь!» (+18 Брони, Отражение 2х, -${dealt} HP)`;
    } else if (skillId === "liza_table") {
      b.block = 0;
      b.atkBonus = 0;
      b.weakTurns = Math.max(b.weakTurns, 2);
      const dealt = dealDamageToBoss(12, { pierce: true, direct: false });
      window.GameSFX.hit();
      msg = `📋 Лиза: «Где табличка?! А минусы будут?! Ц.» (сняты баффы, -${dealt} HP, враг ослаблен)`;
    } else if (skillId === "rita_bat") {
      const base = b.rating >= 8 ? 36 : 22;
      const dealt = dealDamageToBoss(base, { pierce: true, direct: false });
      b.weakTurns = Math.max(b.weakTurns, 2);
      window.GameSFX.heavyHit();
      msg = `🏏 Рита достаёт биту от бабушки! -${dealt} HP сквозь броню + самооценка ${b.name} снижена!`;
    } else if (skillId === "rita_carbonara") {
      const healed = healHero(26);
      h.poison = 0;
      h.burn = 0;
      h.vulnerableTurns = 0;
      h.healCut = false;
      msg = `🍝 Рита отобрала кириешки и принесла карбонару! +${healed} HP и чистка дебаффов!`;
    }

    logMsg(msg);
    if (!checkBattleOutcome()) {
      renderBattle();
    }
  }

  async function endTurn() {
    if (state.busy) return;
    state.busy = true;
    selectedHandIdx = null;
    renderBattle();

    const h = state.hero;
    const b = state.boss;

    // Сброс оставшейся руки
    state.discardPile.push(...state.hand);
    state.hand = [];
    state.lockedCardIdx = -1;

    // Духота / Яд на Тане
    if (h.burn > 0) {
      if (b.block <= 0 && b.id === "denis") {
        h.burn = 0;
        logMsg("💨 Броня Дениса пробита — вентилятор отбит обратно!");
      } else {
        h.hp = Math.max(0, h.hp - h.burn);
      }
    }
    if (h.poison > 0) {
      h.hp = Math.max(0, h.hp - h.poison);
      h.poison = Math.max(0, h.poison - 1);
    }

    if (checkBattleOutcome()) return;

    // Тик яда на боссе
    if (b.poison > 0) {
      const pdmg = b.poison;
      b.hp = Math.max(0, b.hp - pdmg);
      b.poison = Math.max(0, b.poison - 1);
      if (checkBattleOutcome()) return;
    }

    await new Promise((r) => setTimeout(r, 320));

    // Ход босса
    if (b.stunned) {
      b.stunned = false;
      logMsg(`💫 ${b.name} оглушён и пропускает ход!`);
    } else {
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
          break;
        case "poison":
          dealDamageToHero(m.dmg);
          h.poison += m.poison;
          if (m.id === "chips") h.healCut = true;
          break;
        case "burn":
          dealDamageToHero(m.dmg);
          h.burn = Math.max(h.burn, m.burn);
          break;
        case "lock":
          dealDamageToHero(m.dmg);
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

      // Вова выдыхается с 3-го хода
      if (b.id === "vova" && state.battleTurn === 2) {
        b.atkBonus = Math.max(-4, b.atkBonus - 4);
        bossMsg += " (Вова выдохся! -4 к урону)";
      }

      logMsg(bossMsg);
    }

    if (checkBattleOutcome()) return;

    // Новый ход Тани
    state.battleTurn++;
    state.totalTurns++;
    h.block = 0;
    h.energy = Math.max(1, h.maxEnergy - h.energyPenaltyNext);
    h.energyPenaltyNext = 0;
    if (h.reflectTurns > 0) h.reflectTurns--;
    if (h.vulnerableTurns > 0) h.vulnerableTurns--;

    if (b.weakTurns > 0) b.weakTurns--;
    if (b.vulnTurns > 0) b.vulnTurns--;
    if (b.evadeTurns > 0) b.evadeTurns--;

    if (state.allies.liza.cd > 0) state.allies.liza.cd--;
    if (state.allies.rita.cd > 0) state.allies.rita.cd--;

    drawCards(4);
    if (b.nextMove && b.nextMove.type === "lock" && state.hand.length > 0) {
      state.lockedCardIdx = Math.floor(Math.random() * state.hand.length);
    }
    pickNextBossMove();

    state.busy = false;
    renderBattle();
  }

  function checkBattleOutcome() {
    if (state.hero.hp <= 0) {
      state.busy = false;
      finishRun(false);
      return true;
    }

    if (state.boss.hp <= 0) {
      state.busy = false;
      $("boss-poop-stamp").classList.remove("hidden");
      const b = state.boss;
      const speedBonus = Math.max(20, 180 - state.battleTurn * 18);
      const earned = b.score_reward + speedBonus + state.hero.hp;
      state.score += earned;
      window.GameSFX.win();

      // Промежуточное сохранение прогресса
      submitScoreToServer(false, state.stageIndex + 1);

      if (state.stageIndex >= CONFIG.bosses.length - 1) {
        setTimeout(() => finishRun(true), 650);
      } else {
        setTimeout(() => openRewardScreen(b, earned), 650);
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
          <strong>🃏 +Карта: ${card.name} (${card.cost}⚡)</strong>
          <div class="muted">${card.desc}</div>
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
        <strong>🍝 Кухня с Ритой (Отдых)</strong>
        <div class="muted">+30 HP сейчас и +10 к макс. Выдержке до конца забега!</div>
      </div>
    `;
    restBtn.onclick = () => {
      state.hero.maxHp += 10;
      state.hero.hp = Math.min(state.hero.maxHp, state.hero.hp + 30);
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
      $("end-badge").textContent = "👑 ПОЛНАЯ ПОБЕДА!";
      $("end-title").textContent = "ВСЕ БЫВШИЕ ОПУЩЕНЫ В 💩!";
      $("end-desc").textContent = "Никита 10/10 повержен, Лиза и Рита празднуют на Немировича, а в Бийске снова спокойно.";
    } else {
      window.GameSFX.lose();
      $("end-badge").textContent = "💀 ЗАБЕГ ОКОНЧЕН";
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
      $("boss-block-badge").textContent = `🛡 ${b.block}`;
      $("boss-block-badge").classList.remove("hidden");
    } else {
      $("boss-block-badge").classList.add("hidden");
    }

    const bSt = [];
    if (b.poison > 0) bSt.push(`💄 Яд: ${b.poison}`);
    if (b.weakTurns > 0) bSt.push(`📉 Слабость (${b.weakTurns})`);
    if (b.vulnTurns > 0) bSt.push(`💩 Уязвим (${b.vulnTurns})`);
    if (b.evadeTurns > 0) bSt.push(`🌫 Дистанция`);
    if (b.atkBonus !== 0) bSt.push(`💢 АТК ${b.atkBonus > 0 ? "+" : ""}${b.atkBonus}`);
    if (b.stunned) bSt.push(`💫 ОГЛУШЁН`);
    $("boss-statuses").innerHTML = bSt.map((s) => `<span class="status-chip">${s}</span>`).join("");

    if (b.stunned) {
      $("boss-intent").textContent = "💫 Оглушён: пропускает ход!";
    } else if (b.nextMove) {
      const m = b.nextMove;
      const calcDmg = Math.max(0, Math.round((m.dmg + (b.atkBonus || 0)) * (b.weakTurns > 0 ? 0.65 : 1)));
      const hitsLabel = m.type === "multi" ? ` ×${m.hits}` : "";
      $("boss-intent").textContent = `⚠️ ${m.name} (${calcDmg}${hitsLabel} ур.)`;
    }

    // Hero
    const hPct = Math.max(0, Math.min(100, (h.hp / h.maxHp) * 100));
    $("hero-hp-fill").style.width = `${hPct}%`;
    $("hero-hp-text").textContent = `${h.hp} / ${h.maxHp}`;
    $("energy-badge").textContent = `⚡ ${h.energy}/${h.maxEnergy}`;

    if (h.block > 0) {
      $("hero-block-badge").textContent = `🛡 ${h.block}`;
      $("hero-block-badge").classList.remove("hidden");
    } else {
      $("hero-block-badge").classList.add("hidden");
    }

    $("hero-rage-fill").style.width = `${h.rage}%`;
    $("hero-rage-text").textContent = h.rage >= 100 ? "🔥 УЛЬТА ГОТОВА (100%)!" : `🔥 Ярость Бийска: ${h.rage}%`;
    $("btn-ult").disabled = h.rage < 100 || state.busy;

    const hSt = [];
    if (h.reflectTurns > 0) hSt.push(`🪞 Отражение (${h.reflectTurns})`);
    if (h.poison > 0) hSt.push(`☠️ Яд ${h.poison}`);
    if (h.burn > 0) hSt.push(`🥵 Духота -${h.burn}`);
    if (h.vulnerableTurns > 0) hSt.push(`💔 Слухи (${h.vulnerableTurns})`);
    if (h.healCut) hSt.push(`🍟 Чипсы (-50% хил)`);
    if (h.cardTax > 0) hSt.push(`📞 Налог +1⚡`);
    $("hero-statuses").innerHTML = hSt.map((s) => `<span class="status-chip">${s}</span>`).join("");

    // Allies
    ["liza", "rita"].forEach((id) => {
      const cd = state.allies[id].cd;
      const btn = $(`btn-ally-${id}`);
      const txt = $(`${id}-cd-txt`);
      btn.disabled = cd > 0 || state.busy;
      txt.textContent = cd > 0 ? `КД: ${cd} х.` : "Готова!";
    });

    // Hand
    const handEl = $("hand-cards");
    handEl.innerHTML = "";
    state.hand.forEach((cid, idx) => {
      const card = CONFIG.cards[cid];
      const cost = getCardCost(card);
      const isLocked = idx === state.lockedCardIdx;
      const canAfford = h.energy >= cost;
      const div = document.createElement("div");
      div.className = `play-card ${selectedHandIdx === idx ? "selected" : ""} ${isLocked ? "locked" : ""} ${!canAfford ? "unaffordable" : ""}`;
      div.innerHTML = `
        <div class="card-top">
          <span>${card.type === "attack" ? "⚔️" : card.type === "defense" ? "🛡" : card.type === "heal" ? "❤️" : "🧪"}</span>
          <span class="card-cost">${isLocked ? "🔒" : cost}</span>
        </div>
        <img class="card-art" src="${card.art}" onerror="this.src='/game/assets/card_back.jpg'" alt="${card.name}" />
        <div class="card-name">${card.name}</div>
        <div class="card-short">${card.desc}</div>
      `;
      div.onclick = () => {
        if (state.busy) return;
        window.GameSFX.click();
        if (selectedHandIdx === idx) {
          playHandCard(idx);
        } else {
          selectedHandIdx = idx;
          renderCardPreview(card, cost, isLocked);
          renderBattle();
        }
      };
      handEl.appendChild(div);
    });

    if (selectedHandIdx === null || !state.hand[selectedHandIdx]) {
      $("card-preview").classList.add("hidden");
    } else {
      const card = CONFIG.cards[state.hand[selectedHandIdx]];
      renderCardPreview(card, getCardCost(card), selectedHandIdx === state.lockedCardIdx);
    }

    $("deck-counts").textContent = `Колода: ${state.drawPile.length} | Сброс: ${state.discardPile.length}`;
    $("btn-end-turn").disabled = state.busy;
  }

  function renderCardPreview(card, cost, isLocked) {
    $("card-preview").classList.remove("hidden");
    $("preview-title").textContent = `${card.name} (${cost}⚡)`;
    $("preview-desc").textContent = card.desc;
    $("preview-flavor").textContent = card.flavor;
    const playBtn = $("btn-play-selected");
    playBtn.disabled = isLocked || state.hero.energy < cost;
    playBtn.textContent = isLocked ? "ЗАБЛОК." : `СЫГРАТЬ (${cost}⚡)`;
  }

  // --- EVENTS ---
  $("btn-sound").onclick = () => {
    const on = window.GameSFX.toggle();
    $("btn-sound").textContent = on ? "🔊" : "🔇";
  };
  $("btn-home").onclick = () => {
    window.GameSFX.click();
    showScreen("menu");
  };
  $("btn-start-run").onclick = startNewRun;
  $("btn-dossier").onclick = () => { window.GameSFX.click(); showScreen("dossier"); };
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
  $("btn-close-ally").onclick = () => $("modal-ally").classList.add("hidden");
  $("btn-ult").onclick = triggerUlt;
  $("btn-end-turn").onclick = endTurn;

  $("btn-play-selected").onclick = () => {
    if (selectedHandIdx !== null) playHandCard(selectedHandIdx);
  };
  $("btn-cancel-selected").onclick = () => {
    selectedHandIdx = null;
    $("card-preview").classList.add("hidden");
    renderBattle();
  };

  $("btn-play-again").onclick = startNewRun;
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

  window.addEventListener("DOMContentLoaded", init);
})();
