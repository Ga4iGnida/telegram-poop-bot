// Module: battle.js
function cycleHandSort() {
  const order = ["none", "cost_desc", "cost_asc", "type"];
  const nextIdx = (order.indexOf(uiPrefs.handSort) + 1) % order.length;
  uiPrefs.handSort = order[nextIdx];
  saveUiPrefs();
  selectedHandIdx = null;
  sortHandCards();
  sfx("click");
  if (state) renderBattle();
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
  sortHandCards();
}

function pickNextBossMove() {
  const b = state.boss;
  const moves = b.moves;
  if (!b.isCreep && b.id === "vova" && state.battleTurn <= 2) {
    b.nextMove = moves[0];
  } else if (!b.isCreep && b.id === "nikita" && state.battleTurn % 4 === 3) {
    b.nextMove = moves[2];
  } else {
    const m = moves[b.moveIndex % moves.length];
    b.moveIndex++;
    b.nextMove = m;
  }
}

function getHeroCritChance(extraCrit = 0, isPreview = false) {
  const h = state && state.hero;
  const b = state && state.boss;
  if (!h) return 0.08;
  const comboStacks = isPreview ? (h.combo || 0) : Math.max(0, (h.combo || 0) - 1);
  let chance = 0.08 + comboStacks * 0.04 + (h.critNextBonus || 0);
  if (h.critBuffTurns > 0) chance += 0.20;
  if (h.berserkReady) chance += 0.20;
  if (b && b.vulnTurns > 0) chance += 0.20;
  if (b && b.phase2 && b.phase2Cfg && b.phase2Cfg.anti_crit && b.block > 0) {
    chance -= b.phase2Cfg.anti_crit;
  }
  if (b && b.mechanic && b.mechanic.id === "anti_crit") {
    chance -= b.mechanic.val;
  }
  const p3Anti = getBossMechVal(b, "p3_anti_crit");
  if (p3Anti) chance -= Number(p3Anti);
  if (state && state.mode === "raid" && state.raid && state.raid.bonuses && state.raid.bonuses.crit) {
    chance += state.raid.bonuses.crit;
  }
  chance += extraCrit;
  return Math.max(0.02, Math.min(1.0, chance));
}

function getHeroDmgMultiplier(isPreview = true) {
  const h = state && state.hero;
  const b = state && state.boss;
  if (!h) return 1.0;
  const comboStacks = isPreview ? (h.combo || 0) : Math.max(0, (h.combo || 0) - 1);
  let mult = 1.0;
  if (state && state.mode === "raid" && state.raid) {
    const bonusPct = ((state.raid.bonuses && state.raid.bonuses.dmg_pct) || 0) + ((state.raid.allyIdleDmgPct || 0) / 100);
    if (bonusPct > 0) mult *= (1 + bonusPct);
  }
  mult *= (1 + Math.min(0.20, comboStacks * 0.05));
  if (h.berserkReady) mult *= 1.30;
  if (h.depressionTurns > 0) mult *= 0.75;
  if (b && b.vulnTurns > 0) mult *= 1.35;
  return mult;
}

function getCardSynergyCategory(cardId) {
  if (cardId === "balms_6" || cardId === "tarelochnitsa" || cardId === "poop_stamp" || cardId === "pepper_spray" || cardId === "blacklist_ban" || cardId === "toxic_gossip" || cardId === "leg_venereal_storm") return "toxic";
  if (cardId === "chair_pgvgv" || cardId === "fact" || cardId === "threat_contract" || cardId === "biysk_bar" || cardId === "nokia_3310" || cardId === "kitchen_knife" || cardId === "biysk_fist" || cardId === "leg_biysk_queen" || cardId === "leg_grandma_bat") return "attack";
  if (cardId === "idi_v_pen" || cardId === "steal_plates" || cardId === "true_crime" || cardId === "upsell_inflave" || cardId === "pohui" || cardId === "support_tea" || cardId === "support_makeup" || cardId === "support_pep_talk" || cardId === "pelmeni_night" || cardId === "iron_nerves" || cardId === "energy_coffee" || cardId === "cassette_rewind" || cardId === "leg_iron_sisterhood" || cardId === "leg_vhs_glitch") return "guard";
  return null;
}

function triggerSynergyCategory(cat) {
  if (!cat || !state || !state.hero || !state.boss) return;
  const h = state.hero;
  const b = state.boss;
  if (!h.synergy) h.synergy = { toxic: 0, attack: 0, guard: 0 };
  h.synergy[cat] = (h.synergy[cat] || 0) + 1;
  if (h.synergy[cat] < 3) return;
  h.synergy[cat] = 0;

  if (cat === "toxic") {
    if (b.hp > 0) {
      const extraP = 5;
      b.poison += extraP;
      b.weakTurns = Math.max(b.weakTurns, 1);
      const sd = dealDamageToBoss(6, { pierce: true, direct: false, applyDepression: false });
      spawnFloat("boss-float-layer", `СУПЕР-ЯД +${extraP}!`, "crit");
      playAnimeFX("poison", "boss-float-layer", { label: "СУПЕР-ЯД!", color: "#a4ff54" });
      flashScreenOverlay("anime-speedlines", 500);
      sfx("poison");
      logMsg(`СИНЕРГИЯ «ЯДОВИТЫЙ КОКТЕЙЛЬ»! +${extraP} Яда, -${sd} HP сквозь броню и -35% АТК врага!`);
    }
  } else if (cat === "attack") {
    h.berserkReady = true;
    h.rage = Math.min(100, h.rage + 10);
    spawnFloat("hero-float-layer", "НАТИСК +30%!", "crit");
    playAnimeFX("energy", "hero-float-layer", { label: "НАТИСК +30%!", color: "#ffcf5c" });
    flashScreenOverlay("anime-speedlines", 460);
    sfx("energy");
    logMsg("СИНЕРГИЯ «БИЙСКИЙ НАТИСК»! Следующая атака: +30% урона, +20% Крита и +10% Ярости!");
  } else if (cat === "guard") {
    addHeroBlock(8);
    h.energy += 1;
    spawnFloat("hero-float-layer", "+1 ОД ОБОРОНА!", "shield");
    playAnimeFX("barrier", "hero-float-layer", { label: "ОБОРОНА +1 ОД!" });
    sfx("energy");
    logMsg("СИНЕРГИЯ «ГЛУХАЯ ОБОРОНА»! +8 Брони и +1 ОД!");
  }
}

function grantBossShield(b, amount) {
  if (!b || !amount || amount <= 0) return;
  b.block += amount;
  spawnFloat("boss-float-layer", `+${amount} ЩИТ`, "shield");
  playAnimeFX("barrier", "boss-float-layer");
  sfx("shield");
}

function maybeTriggerPhase2(b) {
  if (!b || b.isCreep || b.phase2 || b.hp <= 0) return;
  const p2 = b.phase2Cfg;
  if (!p2 || b.hp > b.max_hp * (p2.threshold || 0.5)) return;

  b.phase2 = true;
  if (p2.art) b.avatar = p2.art;
  if (p2.shield > 0) grantBossShield(b, p2.shield);
  if (p2.atk_up > 0) b.atkBonus += p2.atk_up;
  if (p2.reflect > 0) b.reflectTurns = 99;
  if (p2.rage_gift > 0) state.hero.rage = Math.min(100, state.hero.rage + p2.rage_gift);
  if (p2.extra_move && !(b.moves || []).some((m) => m.id === p2.extra_move.id)) {
    b.moves.push({ ...p2.extra_move });
  }

  sfx("bossBuff");
  playAnimeFX("boss_charge", "boss-float-layer", { label: `ФАЗА 2: ${p2.title || "ЯРОСТЬ"}!`, color: "#ff4733" });
  flashScreenOverlay("anime-speedlines", 620);
  flashScreenOverlay("anime-impact-flash", 240);
  shakeBoss();
  logMsg(`ФАЗА 2 — ${b.name} «${p2.title}»: ${p2.desc}`);
}

let activeAttackLabel = "";

function dealDamageToBoss(rawDmg, { pierce = false, direct = true, applyDepression = true, canCrit = direct, extraCrit = 0 } = {}) {
  const b = state.boss;
  const h = state.hero;
  let dmg = rawDmg;
  if (state.mode === "raid" && state.raid) {
    const bonusPct = ((state.raid.bonuses && state.raid.bonuses.dmg_pct) || 0) + ((state.raid.allyIdleDmgPct || 0) / 100);
    if (bonusPct > 0) {
      dmg = Math.round(dmg * (1 + bonusPct));
    }
  }
  if (direct && h.combo > 1) {
    dmg = Math.round(dmg * (1 + Math.min(0.20, (h.combo - 1) * 0.05)));
  }
  if (direct && h.berserkReady) {
    dmg = Math.round(dmg * 1.30);
  }
  if (applyDepression && h.depressionTurns > 0) dmg = Math.round(dmg * 0.75);
  if (b.vulnTurns > 0) dmg = Math.round(dmg * 1.35);
  if (direct && b.evadeTurns > 0) dmg = Math.round(dmg * 0.6);

  let isCrit = false;
  if (canCrit && (!tutActive || (h.critNextBonus || 0) >= 1)) {
    isCrit = Math.random() < getHeroCritChance(extraCrit, false);
    h.critNextBonus = 0;
    if (isCrit) dmg = Math.round(dmg * 1.55);
  }
  if (direct && h.berserkReady) {
    h.berserkReady = false;
  }
  const heavyArmVal = (b.mechanic && b.mechanic.id === "heavy_armor" && b.mechanic.val) || getBossMechVal(b, "p2_heavy_armor");
  if (direct && heavyArmVal) {
    dmg = Math.max(1, dmg - (Number(heavyArmVal) || 4));
  }
  dmg = Math.max(1, dmg);

  const wasBlock = b.block;
  let actualDmg = dmg;
  if (!pierce && b.block > 0) {
    const absorbed = Math.min(b.block, dmg);
    b.block -= absorbed;
    actualDmg -= absorbed;
  }
  applyBossDamageAndSync(b, actualDmg, { isCrit, isUlt: activeAttackLabel === "УЛЬТА", cardName: activeAttackLabel });
  if (direct && state.mode === "raid" && state.raid && state.raid.bonuses) {
    if (state.raid.bonuses.lifesteal > 0) {
      h.hp = Math.min(h.maxHp, h.hp + state.raid.bonuses.lifesteal);
    }
    if (state.raid.bonuses.on_hit_poison > 0) {
      b.poison = (b.poison || 0) + state.raid.bonuses.on_hit_poison;
    }
  }

  const floatLabel = actualDmg > 0 ? (isCrit ? `-${actualDmg} КРИТ!` : `-${actualDmg}`) : "БЛОК!";
  spawnFloat("boss-float-layer", floatLabel, isCrit || actualDmg >= 20 ? "crit" : "dmg");
  if (isCrit && actualDmg > 0) maybeSpawnEnemyBark(b, 0.28);
  triggerAnim($("hero-portrait-box"), "anime-hero-dash");
  shakeBoss();
  if (isCrit || actualDmg >= 18) {
    playAnimeFX("heavy", "boss-float-layer", { label: isCrit ? "КРИТ x1.55!" : "МОЩНО!", color: isCrit ? "#ffcf5c" : "#ff4733" });
    if (isCrit) sfx("heavyHit");
  } else if (actualDmg > 0) {
    playAnimeFX("slash", "boss-float-layer");
  }

  if (wasBlock > 0 && b.block === 0 && b.hp > 0) {
    const shatterBonus = (b.phase2 && b.id === "nikita") ? 14 : 4;
    applyBossDamageAndSync(b, shatterBonus, { cardName: "Пробитие щита" });
    h.rage = Math.min(100, h.rage + 10);
    spawnFloat("boss-float-layer", `ПРОБИТ ЩИТ -${shatterBonus}!`, "crit");
    playAnimeFX("heavy", "boss-float-layer", { label: "ЩИТ СЛОМАН!", color: "#ffcf5c" });
    flashScreenOverlay("anime-impact-flash", 220);
    sfx("heavyHit");
    logMsg(`Щит ${b.name} пробит! +${shatterBonus} ур. от осколков и +10% Ярости!`);
  }

  const p1Thorn = (b.block > 0) ? getBossMechVal(b, "p1_thorn_stamp") : 0;
  if (direct && (b.reflectTurns > 0 || (b.mechanic && b.mechanic.id === "thorns") || p1Thorn) && b.hp > 0 && actualDmg > 0) {
    const refl = p1Thorn
      ? Number(p1Thorn)
      : ((b.mechanic && b.mechanic.id === "thorns") ? (b.mechanic.val || 2) : ((b.phase2Cfg && b.phase2Cfg.reflect) || 3));
    const blocked = Math.min(h.block, refl);
    h.block = Math.max(0, h.block - blocked);
    const hpLost = Math.max(0, refl - blocked);
    h.hp = Math.max(0, h.hp - hpLost);
    if (hpLost > 0) spawnFloat("hero-float-layer", `-${hpLost} ОТРАЖ.`, "dmg");
    else spawnFloat("hero-float-layer", "БЛОК ОТРАЖ.", "shield");
    playAnimeFX("parry", "boss-float-layer", { label: "ШИПЫ!", color: "#ffcf5c" });
  }

  const p5Counter = getBossMechVal(b, "p5_noncrit_counter");
  if (direct && !isCrit && p5Counter && actualDmg > 0 && b.hp > 0) {
    const cVal = Number(p5Counter) || 4;
    const cEffBlk = Math.floor(h.block / 2);
    const cAbs = Math.min(cEffBlk, cVal);
    h.block = Math.max(0, h.block - cAbs);
    const cLost = Math.max(0, cVal - cAbs);
    h.hp = Math.max(0, h.hp - cLost);
    if (cLost > 0) spawnFloat("hero-float-layer", `-${cLost} ОТДАЧА`, "dmg");
  }

  if (direct && b.hp > 0 && actualDmg > 0 && b.mechanic) {
    if (b.mechanic.id === "enrage_on_hit") {
      b.atkBonus += (b.mechanic.val || 1);
      spawnFloat("boss-float-layer", "+1 АТК!", "crit");
    } else if (b.mechanic.id === "poison_on_hit" && h.block === 0 && !b.poisonOnHitUsed) {
      b.poisonOnHitUsed = true;
      h.poison += (b.mechanic.val || 1);
      spawnFloat("hero-float-layer", `+${b.mechanic.val || 1} ЯД`, "dmg");
    }
  }

  maybeTriggerPhase2(b);
  return actualDmg;
}

function dealDamageToHero(rawDmg, { pierceHalf = false } = {}) {
  const h = state.hero;
  const b = state.boss;
  const phasePierce = !!(b.phase2 && b.phase2Cfg && b.phase2Cfg.pierce_all && b.weakTurns === 0);
  pierceHalf = pierceHalf || phasePierce;
  let dmg = rawDmg + (b.atkBonus || 0) + (b.tempAtkBonus || 0);
  if (b.weakTurns > 0) dmg = Math.round(dmg * 0.65);
  if (h.vulnerableTurns > 0) dmg = Math.round(dmg * 1.25);
  dmg = Math.max(0, dmg);

  let shieldKeep = (b.mechanic && b.mechanic.id === "pierce_30") ? 0.70 : (b.mechanic && b.mechanic.id === "pierce_25") ? 0.75 : 1.0;
  const p5Pierce = getBossMechVal(b, "p5_pierce_35");
  if (p5Pierce) shieldKeep = Math.min(shieldKeep, 1 - Number(p5Pierce));
  const effectiveBlock = pierceHalf ? Math.floor(Math.floor(h.block / 2) * shieldKeep) : Math.floor(h.block * shieldKeep);
  const blocked = Math.min(effectiveBlock, dmg);
  h.block = Math.max(0, h.block - blocked);
  const hpLost = Math.max(0, dmg - blocked);
  h.hp = Math.max(0, h.hp - hpLost);

  triggerAnim($("boss-portrait-box"), "anime-boss-pounce");

  if (hpLost > 0) {
    h.rage = Math.min(100, h.rage + Math.min(25, Math.ceil(hpLost * 1.2)));
    if (b.mechanic && b.mechanic.id === "rage_drain_hit" && h.rage > 0) {
      const dr = Math.min(h.rage, b.mechanic.val || 8);
      h.rage -= dr;
      spawnFloat("hero-float-layer", `-${dr}% ЯР.`, "dmg");
    }
    const siphonPct = getBossMechVal(b, "p2_shield_siphon");
    if (siphonPct && b.hp > 0) {
      grantBossShield(b, Math.max(2, Math.round(hpLost * Number(siphonPct))));
    }
    spawnFloat("hero-float-layer", `-${hpLost}`, hpLost >= 20 ? "crit" : "dmg");
    shakeApp();
    playAnimeFX("enemy_slash", "hero-float-layer", { heavy: hpLost >= 16 });
    window.GameSFX.bossHit();
  } else {
    spawnFloat("hero-float-layer", "БЛОК!", "shield");
    triggerAnim($("hero-portrait-box"), "flash-shield");
    playAnimeFX("parry", "hero-float-layer", { label: "ПАРИР!", color: "#7cc9ff" });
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
    playAnimeFX("heal", "hero-float-layer", { label: "НЕ ПЛАКАТЬ!", color: "#6ae08c" });
    logMsg("Лиза запаниковала! Таня: «Лиза, не плакать!» (+12 HP и +1 ОД)");
  }

  return hpLost;
}

function addHeroBlock(amount) {
  state.hero.block += amount;
  spawnFloat("hero-float-layer", `+${amount} ЩИТ`, "shield");
  triggerAnim($("hero-portrait-box"), "flash-shield");
  playAnimeFX("barrier", "hero-float-layer");
  window.GameSFX.shield();
}

function healHero(amount) {
  const h = state.hero;
  let actual = h.healCut ? Math.floor(amount * 0.5) : amount;
  if (state.boss && state.boss.mechanic && state.boss.mechanic.id === "anti_heal") {
    actual = Math.max(1, Math.floor(actual * (1 - (state.boss.mechanic.val || 0.3))));
  }
  h.healCut = false;
  h.hp = Math.min(h.maxHp, h.hp + actual);
  spawnFloat("hero-float-layer", `+${actual} HP`, "heal");
  triggerAnim($("hero-portrait-box"), "flash-heal");
  playAnimeFX("heal", "hero-float-layer");
  window.GameSFX.heal();
  return actual;
}

function getCardCost(card) {
  return card.cost + (state.hero.cardTax || 0);
}

function playHandCard(idx) {
  if (state.busy) return;
  if (idx === state.lockedCardIdx) {
    logMsg("Карта заблокирована на этот ход!");
    return;
  }

  const cardId = state.hand[idx];
  const card = getCardView(cardId);
  const st = card.stats;
  const cost = getCardCost(card);
  if (state.cardCooldowns && state.cardCooldowns[cardId] > 0) {
    logMsg(`Карта «${card.name}» на перезарядке ещё ${state.cardCooldowns[cardId]} х.!`);
    return;
  }

  if (state.hero.energy < cost) {
    logMsg("Не хватает энергии!");
    return;
  }

  state.hero.energy -= cost;
  state.hero.cardTax = 0;
  if (card.cooldown > 0) {
    if (!state.cardCooldowns) state.cardCooldowns = {};
    state.cardCooldowns[cardId] = card.cooldown;
  }
  state.hand.splice(idx, 1);
  if (state.lockedCardIdx > idx) state.lockedCardIdx--;
  else if (state.lockedCardIdx === idx) state.lockedCardIdx = -1;
  if (!card.exhaust) state.discardPile.push(cardId);
  selectedHandIdx = null;
  previewingUlt = false;

  const b = state.boss;
  const h = state.hero;
  const prevRage = h.rage || 0;
  h.combo = (h.combo || 0) + 1;
  let msg = "";
  activeAttackLabel = card.name;

  switch (cardId) {
    case "chair_pgvgv": {
      const dealt = dealDamageToBoss(st.dmg ?? 15, { extraCrit: st.crit ?? 0.15 });
      h.rage = Math.min(100, h.rage + (st.rage ?? 15));
      sfx("heavyHit");
      playAnimeFX("heavy", "boss-float-layer", { label: "ХРЯСЬ!" });
      if (Math.random() < (st.stun ?? 0.25) && tryStunBoss(b, "СТАН!")) {
        spawnFloat("boss-float-layer", "СТАН!", "crit");
        msg = `${card.displayName}! -${dealt} HP + ${b.name} ОГЛУШЁН!`;
      } else {
        msg = `${card.displayName}: ${b.name} получил ${dealt} урона.`;
      }
      break;
    }
    case "idi_v_pen": {
      const dealt = dealDamageToBoss(st.dmg ?? 6);
      const blk = st.block ?? 7;
      addHeroBlock(blk);
      if (b.atkBonus > 0) b.atkBonus = Math.max(0, b.atkBonus - (st.atk_strip ?? 3));
      h.rage = Math.min(100, h.rage + (st.rage ?? 8));
      sfx("hit");
      msg = `«${card.displayName}!» -${dealt} HP врагу, +${blk} Брони.`;
      break;
    }
    case "fact": {
      const dealt = dealDamageToBoss(st.dmg ?? 5, { pierce: true, direct: true });
      sfx("hit");
      const hpPct = st.hp_pct ?? 0.5;
      if (b.hp <= b.max_hp * hpPct) {
        const eGain = st.energy ?? 1;
        const cNext = st.crit_next ?? 0.6;
        h.energy += eGain;
        h.critNextBonus = Math.max(h.critNextBonus || 0, cNext);
        sfx("energy");
        const cPct = Math.round(cNext * 100);
        playAnimeFX("energy", "hero-float-layer", { label: `+${eGain} ОД / +${cPct}% КРИТ!` });
        msg = `«${card.displayName}!» ${dealt} чистого урона + ${eGain} ОД и +${cPct}% к Криту на след. удар!`;
      } else {
        msg = `«${card.displayName}!» ${dealt} урона сквозь броню.`;
      }
      break;
    }
    case "tarelochnitsa": {
      const w = st.weak ?? 2;
      b.weakTurns = Math.max(b.weakTurns, w);
      const dealt = dealDamageToBoss(st.dmg ?? 4, { pierce: true, direct: true });
      sfx("debuff");
      playAnimeFX("debuff", "boss-float-layer", { label: "-35% АТК!", color: "#ff2a6d" });
      msg = `«${card.displayName}!» ${b.name} ослаблен (-35% на ${w} х., -${dealt} HP).`;
      break;
    }
    case "steal_plates": {
      const stolen = b.block;
      b.block = 0;
      const extraBlk = st.block ?? 5;
      addHeroBlock(stolen + extraBlk);
      const dealt = dealDamageToBoss(st.dmg ?? 9);
      sfx("heavyHit");
      sfx("debuff");
      playAnimeFX("debuff", "boss-float-layer", { label: "СКРУЧЕНО!", color: "#7cc9ff" });
      msg = `${card.displayName}! Украдено ${stolen} брони, ещё +${extraBlk} себе и -${dealt} HP!`;
      break;
    }
    case "balms_6": {
      const p = st.poison ?? 5;
      b.poison += p;
      spawnFloat("boss-float-layer", `ЯД +${p}`, "dmg");
      sfx("poison");
      playAnimeFX("poison", "boss-float-layer", { label: `+${p} ЯД!`, color: "#a4ff54" });
      msg = `${card.displayName}! Наложено ${p} стаков Яда.`;
      break;
    }
    case "true_crime": {
      const healed = healHero(st.heal ?? 6);
      const blk = st.block ?? 5;
      const rg = st.rage ?? 15;
      const critT = st.crit_turns ?? st.crit_buff ?? 2;
      h.critBuffTurns = Math.max(h.critBuffTurns || 0, critT);
      addHeroBlock(blk);
      h.rage = Math.min(100, h.rage + rg);
      playAnimeFX("energy", "hero-float-layer", { label: "+25% КРИТ!", color: "#ffcf5c" });
      msg = `${card.displayName}: +${healed} HP, +${blk} Брони, +${rg}% Ярости и +25% Крита (${critT} х.).`;
      break;
    }
    case "upsell_inflave": {
      const blk = st.block ?? 10;
      addHeroBlock(blk);
      const healed = healHero(st.heal ?? 8);
      const dr = st.draw ?? 2;
      drawCards(dr);
      dealAnimationNeeded = true;
      msg = `${card.displayName}: +${blk} Брони, +${healed} HP и +${dr} карты.`;
      break;
    }
    case "threat_contract": {
      const ratingScale = b.isCreep ? Math.max(1, b.stage) : b.rating;
      const dmg = Math.round((st.base ?? 12) + ratingScale * (st.mult ?? 1.5));
      const dealt = dealDamageToBoss(dmg, { direct: true });
      h.rage = Math.min(100, h.rage + (st.rage ?? 15));
      sfx("heavyHit");
      playAnimeFX("heavy", "boss-float-layer", { label: "УГРОЗА!" });
      msg = `${card.displayName}: -${dealt} HP!`;
      break;
    }
    case "biysk_bar": {
      const dealt = dealDamageToBoss(st.dmg ?? 13);
      const selfD = st.self_dmg ?? 5;
      const eGain = st.energy ?? 2;
      const rg = st.rage ?? 25;
      h.hp = Math.max(1, h.hp - selfD);
      h.energy += eGain;
      h.rage = Math.min(100, h.rage + rg);
      spawnFloat("hero-float-layer", `-${selfD} HP`, "dmg");
      sfx("heavyHit");
      sfx("energy");
      playAnimeFX("energy", "hero-float-layer", { label: `+${eGain} ОД!` });
      msg = `${card.displayName}! -${dealt} HP врагу, +${eGain} ОД и +${rg}% Ярости!`;
      break;
    }
    case "poop_stamp": {
      if ((st.dmg ?? 0) > 0) dealDamageToBoss(st.dmg, { pierce: true, direct: true });
      const vl = st.vuln ?? 2;
      const dr = st.draw ?? 1;
      b.vulnTurns = Math.max(b.vulnTurns, vl);
      drawCards(dr);
      dealAnimationNeeded = true;
      spawnFloat("boss-float-layer", "+35% УР.", "crit");
      sfx("debuff");
      playAnimeFX("debuff", "boss-float-layer", { label: "МЕТКА!", color: "#ffcf5c" });
      msg = `${card.displayName} на ${vl} х.! ${b.name} получает +35% урона (+${dr} к.).`;
      break;
    }
    case "pohui": {
      const blk = st.block ?? 15;
      const dr = st.draw ?? 1;
      addHeroBlock(blk);
      h.poison = 0;
      h.burn = 0;
      h.vulnerableTurns = 0;
      h.depressionTurns = 0;
      h.healCut = false;
      if ((st.rage ?? 0) > 0) h.rage = Math.min(100, h.rage + st.rage);
      drawCards(dr);
      dealAnimationNeeded = true;
      msg = `${card.displayName}: +${blk} Брони, все дебаффы сняты, +${dr} к.!`;
      break;
    }
    case "support_tea": {
      const healed = healHero(st.heal ?? 7);
      const blk = st.block ?? 4;
      addHeroBlock(blk);
      msg = `${card.displayName}: +${healed} HP и +${blk} Брони!`;
      break;
    }
    case "support_makeup": {
      const blk = st.block ?? 6;
      const critT = st.crit_turns ?? st.crit_buff ?? 2;
      const rg = st.rage ?? 10;
      addHeroBlock(blk);
      h.critBuffTurns = Math.max(h.critBuffTurns || 0, critT);
      h.rage = Math.min(100, h.rage + rg);
      playAnimeFX("energy", "hero-float-layer", { label: "+20% КРИТ!", color: "#ffcf5c" });
      msg = `${card.displayName}: +${blk} Брони, +20% Крита (${critT} х.) и +${rg}% Ярости!`;
      break;
    }
    case "support_pep_talk": {
      const blk = st.block ?? 5;
      const healed = healHero(st.heal ?? 4);
      const critT = st.crit_turns ?? st.crit_buff ?? 2;
      const dr = st.draw ?? 1;
      addHeroBlock(blk);
      h.critBuffTurns = Math.max(h.critBuffTurns || 0, critT);
      drawCards(dr);
      dealAnimationNeeded = true;
      playAnimeFX("energy", "hero-float-layer", { label: "+20% КРИТ!", color: "#ffcf5c" });
      msg = `${card.displayName}: +${blk} Брони, +${healed} HP, +20% Крита и +${dr} к.!`;
      break;
    }
    case "pepper_spray": {
      const dealt = dealDamageToBoss(st.dmg ?? 5, { pierce: true });
      const p = st.poison ?? 4;
      const w = st.weak ?? 1;
      b.poison += p;
      b.weakTurns = Math.max(b.weakTurns, w);
      sfx("poison");
      playAnimeFX("poison", "boss-float-layer", { label: `+${p} ЯД!`, color: "#a4ff54" });
      msg = `${card.displayName}: -${dealt} HP, +${p} Яда и -35% АТК!`;
      break;
    }
    case "nokia_3310": {
      const dealt = dealDamageToBoss(st.dmg ?? 16);
      h.rage = Math.min(100, h.rage + (st.rage ?? 14));
      sfx("heavyHit");
      playAnimeFX("heavy", "boss-float-layer", { label: "КИРПИЧ!" });
      if (Math.random() < (st.stun ?? 0.3) && tryStunBoss(b, "СТАН!")) {
        msg = `${card.displayName}: -${dealt} HP и СТАН!`;
      } else {
        msg = `${card.displayName}: -${dealt} HP!`;
      }
      break;
    }
    case "kitchen_knife": {
      const dealt = dealDamageToBoss(st.dmg ?? 9, { pierce: true, extraCrit: st.crit ?? 0.15 });
      sfx("hit");
      msg = `${card.displayName}: -${dealt} чистого урона!`;
      break;
    }
    case "pelmeni_night": {
      const healed = healHero(st.heal ?? 8);
      const eGain = st.energy ?? 1;
      h.energy += eGain;
      sfx("energy");
      playAnimeFX("energy", "hero-float-layer", { label: `+${eGain} ОД!` });
      msg = `${card.displayName}: +${healed} HP и +${eGain} ОД!`;
      break;
    }
    case "iron_nerves": {
      const blk = st.block ?? 11;
      addHeroBlock(blk);
      h.reflectTurns = Math.max(h.reflectTurns, st.reflect ?? 1);
      msg = `${card.displayName}: +${blk} Брони и Отражение 50%!`;
      break;
    }
    case "blacklist_ban": {
      const stripped = Math.round(b.block * (st.strip_pct ?? 0.6));
      b.block = Math.max(0, b.block - stripped);
      const blk = st.block ?? 3;
      addHeroBlock(blk);
      playAnimeFX("debuff", "boss-float-layer", { label: "В ЧС!", color: "#ff2a6d" });
      msg = `${card.displayName}: снято ${stripped} щита врага и +${blk} Брони!`;
      break;
    }
    case "energy_coffee": {
      const eGain = st.energy ?? 1;
      const dr = st.draw ?? 2;
      const rg = st.rage ?? 10;
      h.energy += eGain;
      h.rage = Math.min(100, h.rage + rg);
      drawCards(dr);
      dealAnimationNeeded = true;
      sfx("energy");
      playAnimeFX("energy", "hero-float-layer", { label: `+${eGain} ОД!` });
      msg = `${card.displayName}: +${eGain} ОД, +${dr} карты и +${rg}% Ярости!`;
      break;
    }
    case "cassette_rewind": {
      const blk = st.block ?? 7;
      const dr = st.draw ?? 1;
      const critT = st.crit_turns ?? st.crit_buff ?? 2;
      addHeroBlock(blk);
      h.critBuffTurns = Math.max(h.critBuffTurns || 0, critT);
      drawCards(dr);
      dealAnimationNeeded = true;
      msg = `${card.displayName}: +${blk} Брони, +${dr} карта и +20% Крита!`;
      break;
    }
    case "biysk_fist": {
      const dealt = dealDamageToBoss(st.dmg ?? 18, { extraCrit: st.crit ?? 0.2 });
      if (b.atkBonus > 0) b.atkBonus = Math.max(0, b.atkBonus - (st.atk_strip ?? 3));
      sfx("heavyHit");
      playAnimeFX("heavy", "boss-float-layer", { label: "ХУК!" });
      msg = `${card.displayName}: -${dealt} HP и сбит бонус АТК!`;
      break;
    }
    case "toxic_gossip": {
      const dealt = dealDamageToBoss(st.dmg ?? 4, { pierce: true });
      const vl = st.vuln ?? 2;
      const p = st.poison ?? 4;
      b.vulnTurns = Math.max(b.vulnTurns, vl);
      b.poison += p;
      sfx("poison");
      playAnimeFX("poison", "boss-float-layer", { label: "СЛИВ!", color: "#a4ff54" });
      msg = `${card.displayName}: -${dealt} HP, Уязвимость и +${p} Яда!`;
      break;
    }
    case "leg_biysk_queen": {
      h.critNextBonus = Math.max(h.critNextBonus || 0, 1.0);
      const dealt = dealDamageToBoss(st.dmg ?? 30, { pierce: true });
      addHeroBlock(st.block ?? 14);
      h.rage = Math.min(100, h.rage + (st.rage ?? 25));
      sfx("ult");
      playAnimeFX("heavy", "boss-float-layer", { label: "ЛЕГЕНДА!", color: "#ffd24d" });
      flashScreenOverlay("anime-speedlines", 520);
      msg = `ЛЕГЕНДА «${card.name}»! -${dealt} чистого урона, +${st.block ?? 14} Брони и +${st.rage ?? 25}% Ярости!`;
      break;
    }
    case "leg_venereal_storm": {
      const dealt = dealDamageToBoss(st.dmg ?? 16, { pierce: true });
      b.poison += (st.poison ?? 10);
      b.weakTurns = Math.max(b.weakTurns, st.weak ?? 2);
      b.vulnTurns = Math.max(b.vulnTurns, st.vuln ?? 2);
      sfx("poison");
      playAnimeFX("poison", "boss-float-layer", { label: "БУКЕТ x10!", color: "#a4ff54" });
      flashScreenOverlay("anime-speedlines", 520);
      msg = `ЛЕГЕНДА «${card.name}»! -${dealt} HP, +10 Яда, -35% АТК и Уязвимость!`;
      break;
    }
    case "leg_grandma_bat": {
      const dealt = dealDamageToBoss(st.dmg ?? 26, { pierce: true });
      const stunned = tryStunBoss(b, "СТАН 100%!");
      b.atkBonus = 0;
      sfx("ult");
      flashScreenOverlay("anime-speedlines", 520);
      msg = stunned
        ? `ЛЕГЕНДА «${card.name}»! -${dealt} HP, 100% СТАН и обнуление АТК врага!`
        : `ЛЕГЕНДА «${card.name}»! -${dealt} HP и обнуление АТК (АНТИ-СТАН)!`;
      break;
    }
    case "leg_iron_sisterhood": {
      const healed = healHero(st.heal ?? 20);
      const blk = st.block ?? 18;
      addHeroBlock(blk);
      h.poison = 0;
      h.burn = 0;
      h.vulnerableTurns = 0;
      h.depressionTurns = 0;
      h.healCut = false;
      h.energy += (st.energy ?? 1);
      sfx("allyUlt");
      playAnimeFX("energy", "hero-float-layer", { label: "СЕСТРЫ!", color: "#ffd24d" });
      msg = `ЛЕГЕНДА «${card.name}»! +${healed} HP, +${blk} Брони, чистка дебаффов и +1 ОД!`;
      break;
    }
    case "leg_vhs_glitch": {
      const eGain = st.energy ?? 2;
      const dr = st.draw ?? 3;
      h.energy += eGain;
      h.critBuffTurns = Math.max(h.critBuffTurns || 0, st.crit_turns ?? 2);
      h.rage = Math.min(100, h.rage + (st.rage ?? 20));
      drawCards(dr);
      dealAnimationNeeded = true;
      sfx("ult");
      playAnimeFX("energy", "hero-float-layer", { label: "VHS ГЛИТЧ!", color: "#ffd24d" });
      msg = `ЛЕГЕНДА «${card.name}»! +${eGain} ОД, +${dr} карты, +20% Крита и +20% Ярости!`;
      break;
    }
  }

  logMsg(msg);
  if (b.hp > 0 && b.mechanic && b.mechanic.id === "gossip_vuln" && h.combo === (b.mechanic.val || 3)) {
    h.vulnerableTurns = Math.max(h.vulnerableTurns, 1);
    spawnFloat("hero-float-layer", "СПЛЕТНИ!", "dmg");
    logMsg("Бабка у подъезда распустила сплетни за 3+ карты (+25% урона по Тане на 1 х.)!");
  }
  const p1ComboTax = getBossMechVal(b, "p1_combo_tax");
  if (b.hp > 0 && p1ComboTax && h.combo === Number(p1ComboTax)) {
    h.vulnerableTurns = Math.max(h.vulnerableTurns, 1);
    h.cardTax = (h.cardTax || 0) + 1;
    spawnFloat("hero-float-layer", "НАЛОГ + УЯЗВ.!", "dmg");
    logMsg("Владосос заметил серию из 3+ карт: Уязвимость и Налог +1 ОД!");
  }
  triggerSynergyCategory(getCardSynergyCategory(cardId));
  activeAttackLabel = "";
  const rageMult = (state.mode === "raid" && state.raid && state.raid.bonuses && state.raid.bonuses.rage_mult) || 0;
  if (rageMult > 0 && h.rage > prevRage) {
    h.rage = Math.min(100, h.rage + Math.round((h.rage - prevRage) * rageMult));
  }
  if (!checkBattleOutcome()) {
    renderBattle();
    saveRunProgress();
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

function isSecretRitaReady() {
  return Boolean(state && state.mode === "raid" && state.raid && state.boss && !state.boss.isKent && (state.raid.ritaUses || 0) >= 5);
}

function renderUltPreview() {
  const ult = getUltInfo();
  const rage = state.hero.rage;
  const isReady = rage >= 100;
  const ritaMode = isSecretRitaReady();
  $("card-preview").classList.remove("hidden");
  if (ritaMode) {
    const su = CONFIG.raid_event.secret_ult;
    $("preview-title").innerHTML = `${ico("crown", "px-ico-sm")} ${escHtml(su.name)} (${rage}% / 100%)`;
    $("preview-desc").textContent = `Ульта Тани заменена! ${su.desc}`;
    $("preview-flavor").textContent = su.subtitle;
  } else {
    const expectedDmg = state.boss && state.boss.rating >= 8 ? ult.dmg_high : ult.dmg;
    const raidNote = (state.mode === "raid" && state.raid && !state.boss.isKent)
      ? ` [Рита: ${state.raid.ritaUses || 0}/5 до Страпоннессы]`
      : "";
    $("preview-title").innerHTML = `${ico("rage", "px-ico-sm")} ${escHtml(ult.name)} (${rage}% / 100%)`;
    $("preview-desc").textContent = `Сейчас по боссу: ${expectedDmg} ур. сквозь броню, +${ult.block} Щита, СТАН (1 ход). ${ult.desc}${raidNote}`;
    $("preview-flavor").textContent = ult.flavor;
  }
  const playBtn = $("btn-play-selected");
  playBtn.disabled = !isReady || state.busy;
  playBtn.innerHTML = isReady
    ? (ritaMode ? `${ico("crown", "px-ico-sm")} РИТА-СТРАПОННЕССА!` : `${ico("rage", "px-ico-sm")} УЛЬТА!`)
    : `${ico("lock", "px-ico-sm")} НАКОПИ 100%`;
}

function showUltFx(dealt) {
  const overlay = $("ult-overlay");
  if (!overlay) return;
  const fxDesc = $("ult-fx-desc");
  if (fxDesc) {
    const ult = getUltInfo();
    fxDesc.textContent = `-${dealt} ур. сквозь броню · +${ult.block} Щит · СТАН (1 ход)`;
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
  if (state.mode === "raid" && state.raid && !state.boss.isKent && (state.raid.ritaUses || 0) >= 5) {
    const su = CONFIG.raid_event.secret_ult;
    state.raid.ritaUses = 0;
    const mult = (1 + ((state.raid.bonuses && state.raid.bonuses.ult_mult) || 0)) * (state.boss.phaseNum === 5 ? 1.25 : 1);
    activeAttackLabel = "УЛЬТА";
    const dealt = dealDamageToBoss(Math.round(su.dmg * mult), { pierce: true, direct: false, applyDepression: false });
    activeAttackLabel = "";
    addHeroBlock(su.block);
    tryStunBoss(state.boss, "СТАН!");
    sfx("allyUlt");
    const sov = $("secret-ult-overlay");
    if (sov) {
      sov.classList.remove("hidden");
      setTimeout(() => sov.classList.add("hidden"), su.duration_ms || 5000);
    }
    logMsg(`СЕКРЕТНЫЙ ПРИЁМ «${su.name}»! -${dealt} чистого урона, +${su.block} Щита!`);
    if (!checkBattleOutcome(1200)) {
      renderBattle();
      syncRaidToServer(false);
    }
    return;
  }
  const isHighScum = !state.boss.isCreep && state.boss.rating >= 8;
  const dmgBase = isHighScum ? ult.dmg_high : ult.dmg;
  const ultMult = (state.mode === "raid" && state.raid && state.raid.bonuses)
    ? ((1 + (state.raid.bonuses.ult_mult || 0)) * (state.boss.phaseNum === 5 ? 1.25 : 1))
    : 1;
  const dmg = Math.round(dmgBase * ultMult);
  activeAttackLabel = "УЛЬТА";
  const dealt = dealDamageToBoss(dmg, { pierce: true, direct: false, applyDepression: false });
  activeAttackLabel = "";
  addHeroBlock(ult.block);
  const stunned = tryStunBoss(state.boss, "СТАН!");
  showUltFx(dealt);
  playAnimeFX("heavy", "boss-float-layer", { label: "РАЗНОС!" });
  spawnFloat("boss-float-layer", `-${dealt} РАЗНОС!`, "crit");
  if (stunned) spawnFloat("boss-float-layer", "СТАН!", "crit");
  sfx("ult");
  logMsg(`УЛЬТА «БИЙСКИЙ РАЗНОС»! -${dealt} чистого урона, +${ult.block} Брони${stunned ? " и СТАН" : " (АНТИ-СТАН)"}!`);
  if (!checkBattleOutcome(1150)) {
    renderBattle();
    saveRunProgress();
  }
}

function openAllyModal(allyId) {
  if (state.busy) return;
  const al = state.allies[allyId];
  if (!al) return;
  if (al.cd > 0 && !al.ultReady) return;
  const ally = CONFIG.allies[allyId];
  const usesTxt = al.ultReady ? "УЛЬТА ГОТОВА!" : `Заряд Ульты: ${al.uses || 0}/3`;
  $("modal-ally-title").textContent = `${ally.name} · ${usesTxt}`;
  $("modal-ally-quote").textContent = ally.quote;

  const container = $("modal-ally-skills");
  container.innerHTML = "";

  if (al.ultReady && ally.ult) {
    const u = ally.ult;
    const ubtn = document.createElement("button");
    ubtn.className = "ally-skill-choice ally-ult-choice";
    ubtn.innerHTML = `
      <img class="ally-skill-art" src="${u.art}" onerror="this.src='/game/assets/card_back.jpg'" alt="${escHtml(u.name)}" />
      <div class="ally-skill-text">
        <div class="ally-ult-tag">УЛЬТА ПОДРУГИ · 1 РАЗ</div>
        <strong>${escHtml(u.name)}</strong>
        <span>${escHtml(u.desc)}</span>
      </div>
    `;
    ubtn.onclick = () => executeAllySkill(allyId, u.id);
    container.appendChild(ubtn);
  }

  ally.skills.forEach((sk) => {
    const btn = document.createElement("button");
    btn.className = "ally-skill-choice";
    btn.disabled = al.cd > 0;
    const cdSuffix = al.cd > 0 ? ` (КД: ${al.cd} х.)` : "";
    btn.innerHTML = `
      <img class="ally-skill-art" src="${sk.art}" onerror="this.src='/game/assets/card_back.jpg'" alt="${escHtml(sk.name)}" />
      <div class="ally-skill-text">
        <strong>${escHtml(sk.name)}${cdSuffix}</strong>
        <span>${escHtml(sk.desc)}</span>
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
  previewingUlt = false;
  if (state.mode === "raid" && state.raid) {
    if (allyId === "liza") state.raid.lizaUsedThisTurn = true;
    if (allyId === "rita") state.raid.ritaUsedThisTurn = true;
    if ((state.raid.allyIdleDmgPct || 0) > 0) {
      state.raid.allyIdleDmgPct = 0;
      spawnFloat("hero-float-layer", "БОНУС ПОДРУГ СБРОШЕН!", "dmg");
    }
  }

  const al = state.allies[allyId];
  const ally = CONFIG.allies[allyId];
  const b = state.boss;
  const h = state.hero;
  let msg = "";
  let cutinTitle = "";
  let cutinEffect = "";
  activeAttackLabel = ally.name || "Подруга";
  const allyJamVal = getBossMechVal(b, "p3_ally_jam");
  if (allyJamVal && b.hp > 0) {
    b.atkBonus += Number(allyJamVal);
    grantBossShield(b, 10);
    spawnFloat("boss-float-layer", `РЕВНОСТЬ +${allyJamVal} АТК!`, "crit");
  }

  if (skillId === "liza_ult") {
    const u = ally.ult;
    al.ultReady = false;
    h.depressionTurns = Math.max(h.depressionTurns, u.depression_turns || 3);
    const dealt = dealDamageToBoss(u.poison_instant || 20, { pierce: true, direct: false, applyDepression: false });
    const stacks = u.poison_stacks || 6;
    b.poison += stacks;
    spawnFloat("boss-float-layer", `БУКЕТ -${dealt} / +${stacks} ЯД`, "crit");
    spawnFloat("hero-float-layer", "ДЕПРЕССИЯ -25%", "dmg");
    sfx("allyUlt");
    sfx("poison");
    playAnimeFX("poison", "boss-float-layer", { label: "БУКЕТ!", color: "#a4ff54" });
    playAnimeFX("debuff", "boss-float-layer");
    flashScreenOverlay("anime-speedlines", 380);
    cutinTitle = `УЛЬТА · ${u.name}`;
    cutinEffect = `Венерический букет: -${dealt} ядом + ${stacks} Яда! Тане депрессия -25% (3 х.)`;
    msg = `УЛЬТА ЛИЗЫ «${u.name}»! Боссу -${dealt} ядом и +${stacks} Яда, Таня в депрессии (-25% ур., 3 х.)!`;
    triggerSynergyCategory("toxic");
  } else if (skillId === "rita_ult") {
    if (state.mode === "raid" && state.raid) {
      state.raid.ritaUses = (state.raid.ritaUses || 0) + 1;
    }
    const u = ally.ult;
    al.ultReady = false;
    const healed = healHero(u.heal || 16);
    const blk = u.block || 12;
    addHeroBlock(blk);
    h.energy += (u.energy || 1);
    h.poison = 0;
    h.burn = 0;
    h.vulnerableTurns = 0;
    h.depressionTurns = 0;
    h.healCut = false;
    h.cardTax = 0;
    const dmg = (!b.isCreep && b.rating >= 8) ? (u.dmg_high || 26) : (u.dmg || 20);
    const dealt = dealDamageToBoss(dmg, { pierce: true, direct: false, applyDepression: false });
    const stunned = tryStunBoss(b, "СТАН!");
    spawnFloat("boss-float-layer", `-${dealt} БИТА!`, "crit");
    sfx("allyUlt");
    playAnimeFX("heavy", "boss-float-layer", { label: "БАНКЕТ!" });
    playAnimeFX("energy", "hero-float-layer");
    cutinTitle = `УЛЬТА · ${u.name}`;
    cutinEffect = `+${healed} HP, +${blk} Щит, чистка, -${dealt} ур.${stunned ? " и СТАН!" : "!"}`;
    msg = `УЛЬТА РИТЫ «${u.name}»! +${healed} HP, +${blk} Щит, +1 ОД, чистка дебаффов, -${dealt} HP${stunned ? " и СТАН!" : " (АНТИ-СТАН)!"}`;
  } else {
    const cdRed = (state.mode === "raid" && state.raid && state.raid.bonuses) ? (state.raid.bonuses.ally_cd_reduce || 0) : 0;
    al.cd = Math.max(1, ally.cooldown - cdRed);
    if (state.mode === "raid" && state.raid && allyId === "rita") {
      state.raid.ritaUses = (state.raid.ritaUses || 0) + 1;
    }
    al.uses = (al.uses || 0) + 1;
    const req = (ally.ult && ally.ult.required_uses) || 3;
    let ultNote = ` (${al.uses}/${req} к ульте)`;
    if (al.uses >= req) {
      al.uses = 0;
      al.ultReady = true;
      ultNote = " -> УЛЬТА ПОДРУГИ ГОТОВА!";
    }

    const sk = (ally.skills || []).find((s) => s.id === skillId) || {};
    if (skillId === "liza_shield") {
      const blk = sk.block ?? 11;
      const dmgVal = sk.dmg ?? 5;
      addHeroBlock(blk);
      h.reflectTurns = 1;
      const dealt = dealDamageToBoss(dmgVal, { pierce: true, direct: false, applyDepression: false });
      sfx("ally", "liza");
      cutinTitle = "Черствая тварь";
      cutinEffect = `+${blk} Щита, Отражение 50% и -${dealt} HP!${ultNote}`;
      msg = `Лиза: «Я бессердечная черствая тварь!» (+${blk} Брони, Отражение, -${dealt} HP)${ultNote}`;
    } else if (skillId === "liza_table") {
      b.block = 0;
      b.atkBonus = 0;
      b.weakTurns = Math.max(b.weakTurns, 2);
      const dmgVal = sk.dmg ?? 7;
      const dealt = dealDamageToBoss(dmgVal, { pierce: true, direct: false, applyDepression: false });
      sfx("ally", "liza");
      sfx("debuff");
      playAnimeFX("debuff", "boss-float-layer", { label: "ТАБЛИЧКА!", color: "#ffd24d" });
      cutinTitle = "Где табличка?!";
      cutinEffect = `Сняла броню/ярость, -${dealt} HP и -35% АТК!${ultNote}`;
      msg = `Лиза: «Где табличка?! А минусы будут?!» (снята броня/ярость, -${dealt} HP, враг ослаблен)${ultNote}`;
    } else if (skillId === "rita_bat") {
      const base = (!b.isCreep && b.rating >= 8) ? (sk.dmg_high ?? 21) : (sk.dmg ?? 15);
      const dealt = dealDamageToBoss(base, { pierce: true, direct: false, applyDepression: false });
      b.weakTurns = Math.max(b.weakTurns, 2);
      sfx("ally", "rita");
      sfx("heavyHit");
      playAnimeFX("heavy", "boss-float-layer", { label: "БИТОЙ!" });
      cutinTitle = "Бита от бабушки";
      cutinEffect = `-${dealt} HP сквозь броню и -35% АТК врага!${ultNote}`;
      msg = `Рита с битой от бабушки! -${dealt} HP сквозь броню + враг ослаблен!${ultNote}`;
    } else if (skillId === "rita_carbonara") {
      const healed = healHero(sk.heal ?? 14);
      sfx("ally", "rita");
      h.poison = 0;
      h.burn = 0;
      h.vulnerableTurns = 0;
      h.depressionTurns = 0;
      h.healCut = false;
      cutinTitle = "Домашняя карбонара";
      cutinEffect = `+${healed} HP и сняла все дебаффы!${ultNote}`;
      msg = `Рита отобрала кириешки и принесла карбонару! +${healed} HP и чистка дебаффов!${ultNote}`;
    }
  }

  activeAttackLabel = "";
  showAllyCutin(allyId, cutinTitle, cutinEffect);
  logMsg(msg);
  if (!checkBattleOutcome()) {
    renderBattle();
    saveRunProgress();
    advanceTutorial("call_ally");
  }
}

async function endTurn() {
  if (!state || state.busy) return;
  sfx("endTurn");
  triggerAnim($("app"), "anime-turn-sweep");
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
      applyBossDamageAndSync(b, pdmg, { cardName: "Яд" });
      spawnFloat("boss-float-layer", `-${pdmg} ЯД`, "dmg");
      playAnimeFX("poison", "boss-float-layer");
      sfx("poison");
      b.poison = Math.max(0, b.poison - 1);
      if (checkBattleOutcome()) {
        finished = true;
        return;
      }
    }

    await new Promise((r) => setTimeout(r, 520));

    let didLockAttack = false;
    const p2EnergyPunish = (h.energy === 0) ? getBossMechVal(b, "p2_empty_energy_punish") : 0;
    if (b.stunned) {
      b.stunned = false;
      if (b.antistun) b.stunImmuneTurns = 1;
      logMsg(`${b.name} оглушён и пропускает ход!`);
    } else {
      if (b.stunImmuneTurns > 0) b.stunImmuneTurns--;
      maybeSpawnEnemyBark(b, 0.50);
      if (b.nextMove) {
      const m = b.nextMove;
      let bossMsg = m.msg || m.intent || m.name;
      const moveKind = m.type || m.kind;
      switch (moveKind) {
        case "attack":
          dealDamageToHero(m.dmg);
          break;
        case "attack_self":
          dealDamageToHero(m.dmg);
          b.hp = Math.max(1, b.hp - m.self_dmg);
          break;
        case "buff":
        case "attack_block":
          grantBossShield(b, m.block || 0);
          playAnimeFX("boss_charge", "boss-float-layer");
          dealDamageToHero(m.dmg);
          break;
        case "multi":
        case "multi_attack":
          for (let k = 0; k < (m.hits || 2); k++) {
            dealDamageToHero(m.dmg);
          }
          break;
        case "buff_atk":
          sfx("bossBuff");
          playAnimeFX("boss_charge", "boss-float-layer", { label: `+${m.atk_up} АТК!`, color: "#ff4733" });
          dealDamageToHero(m.dmg);
          b.atkBonus += m.atk_up;
          break;
        case "attack_discard":
          dealDamageToHero(m.dmg);
          h.rage = Math.min(100, h.rage + 6);
          break;
        case "tax":
        case "attack_tax":
          sfx("debuff");
          dealDamageToHero(m.dmg);
          h.cardTax = m.tax || 1;
          break;
        case "drain":
          sfx("bossBuff");
          playAnimeFX("boss_charge", "boss-float-layer", { label: "ВАМПИРИЗМ!", color: "#6ae08c" });
          dealDamageToHero(m.dmg);
          b.hp = Math.min(b.max_hp, b.hp + m.heal);
          spawnFloat("boss-float-layer", `+${m.heal}`, "heal");
          break;
        case "poison":
          sfx("poison");
          playAnimeFX("poison", "hero-float-layer", { label: "ЯД!", color: "#a4ff54" });
          dealDamageToHero(m.dmg);
          h.poison += m.poison;
          if (m.id === "chips" || m.id === "crunch_mic") h.healCut = true;
          break;
        case "burn":
          grantBossShield(b, m.block || 0);
          playAnimeFX("boss_charge", "boss-float-layer", { label: "ЖАР!", color: "#ff7a2b" });
          dealDamageToHero(m.dmg);
          h.burn = Math.max(h.burn, m.burn);
          break;
        case "poison_burn":
          sfx("poison");
          playAnimeFX("poison", "hero-float-layer", { label: "ЯД + ЖАР!", color: "#a4ff54" });
          dealDamageToHero(m.dmg);
          h.poison += (m.poison || 0);
          h.burn = Math.max(h.burn, m.burn || 0);
          break;
        case "lock":
          sfx("debuff");
          playAnimeFX("debuff", "hero-float-layer", { label: "БЛОК КАРТЫ!" });
          dealDamageToHero(m.dmg);
          didLockAttack = true;
          break;
        case "lock_ally_cd":
          sfx("debuff");
          playAnimeFX("debuff", "hero-float-layer", { label: "ЗАМОК + КД!" });
          dealDamageToHero(m.dmg);
          didLockAttack = true;
          if (state.allies && state.allies.liza) state.allies.liza.cd += 1;
          if (state.allies && state.allies.rita) state.allies.rita.cd += 1;
          break;
        case "steal_block_hit": {
          const stolen = Math.floor((h.block || 0) * 0.5);
          if (stolen > 0) {
            h.block -= stolen;
            grantBossShield(b, stolen);
            spawnFloat("boss-float-layer", `+${stolen} КРАЖА!`, "dmg");
          }
          dealDamageToHero(m.dmg);
          break;
        }
        case "evade":
          grantBossShield(b, m.block || 0);
          b.evadeTurns = 1;
          playAnimeFX("boss_charge", "boss-float-layer", { label: "УКЛОН!", color: "#7cc9ff" });
          dealDamageToHero(m.dmg);
          break;
        case "pierce":
        case "pierce_attack":
          playAnimeFX("enemy_slash", "hero-float-layer", { heavy: true, label: "ПРОБИВ!", color: "#ff4733" });
          dealDamageToHero(m.dmg, { pierceHalf: true });
          break;
        case "steal_card":
          dealDamageToHero(m.dmg);
          b.hp = Math.min(b.max_hp, b.hp + 10);
          h.handPenaltyNext = 1;
          playAnimeFX("debuff", "hero-float-layer", { label: "-1 КАРТА!" });
          spawnFloat("boss-float-layer", "+10 HP", "heal");
          break;
        case "vulnerable":
        case "debuff_vuln":
          playAnimeFX("debuff", "hero-float-layer", { label: "УЯЗВИМОСТЬ!" });
          dealDamageToHero(m.dmg);
          h.vulnerableTurns = Math.max(h.vulnerableTurns, m.vuln || 2);
          break;
        case "debuff_depress":
          sfx("debuff");
          playAnimeFX("debuff", "hero-float-layer", { label: "ДЕПРЕССИЯ!" });
          dealDamageToHero(m.dmg);
          h.depressionTurns = Math.max(h.depressionTurns, 2);
          break;
        case "heavy":
          playAnimeFX("boss_charge", "boss-float-layer", { label: "МОЩНЫЙ!" });
          dealDamageToHero(m.dmg);
          break;
        case "choke":
        case "attack_energy_drain":
          playAnimeFX("debuff", "hero-float-layer", { label: "-1 ОД!" });
          dealDamageToHero(m.dmg);
          h.energyPenaltyNext = m.drain || 1;
          break;
        case "buff_cheat":
          grantBossShield(b, m.block || 0);
          playAnimeFX("boss_charge", "boss-float-layer", { label: "ЧИТЫ!", color: "#ff2a6d" });
          dealDamageToHero(m.dmg, { pierceHalf: true });
          break;
      }

      if (b.phase2 && b.phase2Cfg && b.hp > 0) {
        const p2 = b.phase2Cfg;
        if (p2.extra_hit && m.dmg > 0 && h.hp > 0) {
          dealDamageToHero(Math.max(4, Math.round(m.dmg * 0.6)));
          b.hp = Math.max(1, b.hp - 3);
          bossMsg += " (+добив -3 HP!)";
        }
        if (p2.rage_drain > 0 && m.dmg > 0 && h.rage > 0) {
          const drained = Math.min(h.rage, p2.rage_drain);
          h.rage -= drained;
          spawnFloat("hero-float-layer", `-${drained}% ЯР.`, "dmg");
        }
        if (p2.shield_steal > 0 && h.hp > 0) {
          if (h.block >= 15) {
            const stolen = Math.min(h.block, p2.shield_steal);
            h.block -= stolen;
            grantBossShield(b, stolen);
            bossMsg += ` (+${stolen} щита украдено!)`;
          } else {
            h.vulnerableTurns = Math.max(h.vulnerableTurns, 2);
          }
        }
        if (p2.passive_burn > 0 && b.block > 0) {
          h.burn = Math.max(h.burn, p2.passive_burn);
        }
        if (p2.regen_shield > 0 && (b.id !== "egor" || b.block > 0)) {
          grantBossShield(b, p2.regen_shield);
        }
        if (p2.cleanse_poison > 0 && b.poison > 0) {
          b.poison = Math.max(0, b.poison - p2.cleanse_poison);
        }
        if (p2.auto_evade && state.battleTurn % 2 === 0) {
          b.evadeTurns = Math.max(b.evadeTurns, 1);
        }
      }

      if (b.id === "vova" && state.battleTurn === 2) {
        b.atkBonus = Math.max(-4, b.atkBonus - 4);
        bossMsg += " (Вова выдохся! -4 к урону)";
      }

      if (b.hp > 0 && b.mechanic) {
        if (b.mechanic.id === "no_shield_ping" && h.block === 0) {
          const ping = b.mechanic.val || 2;
          h.hp = Math.max(0, h.hp - ping);
          spawnFloat("hero-float-layer", `-${ping} ЗВОНОК`, "dmg");
        } else if (b.mechanic.id === "regen_hp") {
          const rh = b.mechanic.val || 5;
          b.hp = Math.min(b.max_hp, b.hp + rh);
          spawnFloat("boss-float-layer", `+${rh} HP`, "heal");
        } else if (b.mechanic.id === "shield_every_turn") {
          grantBossShield(b, b.mechanic.val || 6);
        } else if (b.mechanic.id === "cleanse_debuff") {
          if (b.poison > 0) b.poison = Math.max(0, b.poison - 1);
          if (b.vulnTurns > 0) b.vulnTurns = Math.max(0, b.vulnTurns - 1);
        } else if (b.mechanic.id === "shield_regen_hp" && b.block > 0) {
          const rh = b.mechanic.val || 6;
          b.hp = Math.min(b.max_hp, b.hp + rh);
          spawnFloat("boss-float-layer", `+${rh} HP`, "heal");
        } else if (b.mechanic.id === "enrage_turn" && !b.stunned && b.weakTurns === 0) {
          b.atkBonus += (b.mechanic.val || 2);
          spawnFloat("boss-float-layer", `+${b.mechanic.val || 2} АТК`, "crit");
        }
      }
      if (b.hp > 0) {
        if (p2EnergyPunish) {
          const dr = Math.min(h.rage || 0, Number(p2EnergyPunish) || 8);
          h.rage = Math.max(0, (h.rage || 0) - dr);
          grantBossShield(b, 8);
          if (dr > 0) spawnFloat("hero-float-layer", `-${dr}% ЯР.`, "dmg");
        }
        if (getBossMechVal(b, "p3_card_shackle") && state.battleTurn % 2 === 1) {
          didLockAttack = true;
        }
        if (getBossMechVal(b, "p4_cleanse_debuff")) {
          if (b.poison > 0) b.poison = Math.max(0, b.poison - 2);
          if (b.weakTurns > 0) b.weakTurns = Math.max(0, b.weakTurns - 1);
          if (b.vulnTurns > 0) b.vulnTurns = Math.max(0, b.vulnTurns - 1);
        }
        if (getBossMechVal(b, "p4_auto_evade") && state.battleTurn % 2 === 0) {
          b.evadeTurns = Math.max(b.evadeTurns, 1);
        }
        if (getBossMechVal(b, "p4_burn_fury") && (h.poison > 0 || h.burn > 0)) {
          const dr = Math.min(h.rage || 0, 6);
          h.rage = Math.max(0, (h.rage || 0) - dr);
          h.burn = (h.burn || 0) + 1;
          if (dr > 0) spawnFloat("hero-float-layer", `-${dr}% ЯР. +ЖАР`, "dmg");
        }
        if (getBossMechVal(b, "p5_berserk_turn")) {
          b.atkBonus += 3;
          grantBossShield(b, 14);
          spawnFloat("boss-float-layer", "+3 АТК +14 ЩИТ!", "crit");
        }
      }
      b.tempAtkBonus = 0;
      b.poisonOnHitUsed = false;

      logMsg(bossMsg);
      await new Promise((r) => setTimeout(r, 340));
    }
    }

    if (checkBattleOutcome()) {
      finished = true;
      return;
    }

    // Новый ход Тани
    state.battleTurn++;
    state.totalTurns++;
    h.block = (state.mode === "raid" && state.raid && state.raid.bonuses) ? (state.raid.bonuses.turn_block || 0) : 0;
    h.combo = 0;
    const bonusEnergy = (state.mode === "raid" && state.raid && state.raid.bonuses) ? (state.raid.bonuses.energy || 0) : 0;
    h.energy = Math.max(1, h.maxEnergy + bonusEnergy - h.energyPenaltyNext);
    if (state.mode === "raid" && state.raid) {
      let idleGain = 0;
      if (!state.raid.lizaUsedThisTurn) idleGain += 1;
      if (!state.raid.ritaUsedThisTurn) idleGain += 1;
      state.raid.allyIdleDmgPct = (state.raid.allyIdleDmgPct || 0) + idleGain;
      state.raid.lizaUsedThisTurn = false;
      state.raid.ritaUsedThisTurn = false;
      if (!b.isKent) {
        state.raid.turnsOnVlad = (state.raid.turnsOnVlad || 0) + 1;
      }
      state.raid._endAction = null;
      await syncRaidToServer(false);
      if ((RAID_STATE.current_hp ?? 1) <= 0) {
        finished = true;
        await finishRun(true);
        return;
      }
      if (!b.isKent) {
        const srvHp = Math.max(0, RAID_STATE.current_hp ?? b.hp);
        const srvMax = Math.max(1, RAID_STATE.max_hp || b.maxHp || 500000);
        if (srvHp !== b.hp) {
          b.hp = srvHp;
          b.max_hp = srvMax;
          b.maxHp = srvMax;
          syncBossRaidPhaseUI(b);
        }
        const gBracket = getRaidBracket(RAID_STATE.current_hp, RAID_STATE.max_hp);
        const myKents = state.raid.kentsKilled || 0;
        if ((state.raid.turnsOnVlad || 0) >= 5) {
          state.raid.turnsOnVlad = 0;
          state.raid._endAction = myKents < gBracket ? "reward_then_kent" : "reward_resume_vlad";
        } else if (state.raid.caughtUpMode && myKents < gBracket) {
          state.raid._endAction = "spawn_kent";
        }
      }
    }
    h.energyPenaltyNext = 0;
    const drawCount = Math.max(2, 4 - h.handPenaltyNext);
    h.handPenaltyNext = 0;

    if (h.reflectTurns > 0) h.reflectTurns--;
    if (h.vulnerableTurns > 0) h.vulnerableTurns--;
    if (h.depressionTurns > 0) h.depressionTurns--;
    if (h.critBuffTurns > 0) h.critBuffTurns--;

    if (b.weakTurns > 0) b.weakTurns--;
    if (b.vulnTurns > 0) b.vulnTurns--;
    if (b.evadeTurns > 0) b.evadeTurns--;

    if (state.allies.liza.cd > 0) state.allies.liza.cd--;
    if (state.allies.rita.cd > 0) state.allies.rita.cd--;
    if (state.cardCooldowns) {
      Object.keys(state.cardCooldowns).forEach((cid) => {
        if (state.cardCooldowns[cid] > 0) state.cardCooldowns[cid]--;
        if (state.cardCooldowns[cid] <= 0) delete state.cardCooldowns[cid];
      });
    }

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
      const endAct = (state.mode === "raid" && state.raid) ? state.raid._endAction : null;
      if (state.raid) state.raid._endAction = null;
      if (endAct === "spawn_kent") {
        state.busy = true;
        renderBattle();
        logMsg("Владосос потерял 5% HP — выходит глобальный кент!");
        setTimeout(() => startRaidEncounter(true), 450);
      } else {
        state.busy = false;
        renderBattle();
        if (state.mode !== "raid") saveRunProgress();
        advanceTutorial("end_turn");
        if (endAct === "reward_then_kent" || endAct === "reward_resume_vlad") {
          state.raid.afterRewardTarget = (endAct === "reward_then_kent") ? "kent" : "resume_vlad";
          openRewardScreen({ isCreep: true, name: "Прокачка (5 ходов)", rating: 0 }, 0);
        }
      }
    }
  }
}

function advanceAfterReward() {
  state.pendingReward = null;
  if (state.mode === "raid") {
    const target = (state.raid && state.raid.afterRewardTarget) || "resume_vlad";
    if (state.raid) state.raid.afterRewardTarget = "resume_vlad";
    if (RAID_STATE && (RAID_STATE.current_hp ?? 1) <= 0) {
      finishRun(true);
      return;
    }
    if (target === "kent") {
      startRaidEncounter(true);
      return;
    }
    if (target === "vlad") {
      startRaidEncounter(false);
      if (state.boss && state.boss.phaseNum) enqueueRaidStoryUpTo(state.boss.phaseNum);
      return;
    }
    state.busy = false;
    showScreen("battle");
    renderBattle();
    syncRaidToServer(false);
    return;
  }
  if (state.mode === "endless") {
    state.endlessWave = (state.endlessWave || 1) + 1;
    startEncounter(0, 0);
    return;
  }
  if (state.boss && state.boss.isCreep) {
    startEncounter(state.stageIndex, state.waveIndex + 1);
  } else {
    startEncounter(state.stageIndex + 1, 0);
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
    if (state.mode === "raid") {
      state.busy = true;
      $("boss-poop-stamp").classList.remove("hidden");
      window.GameSFX.win();
      if (state.boss.isKent) {
        state.raid.kentsKilled = (state.raid.kentsKilled || 0) + 1;
        playAnimeFX("ko", "boss-float-layer", { label: "КЕНТ ПОВЕРЖЕН!" });
        logMsg(`Кент повержен! (${state.raid.kentsKilled}/19 порогов). Крутим рулетку!`);
        syncRaidToServer(false);
        setTimeout(() => openRaidRoulette(), victoryDelayMs);
      } else {
        setTimeout(async () => {
          await syncRaidToServer(false);
          if ((RAID_STATE.current_hp ?? 0) <= 0) {
            await finishRun(true);
          } else {
            state.boss.hp = Math.max(1, RAID_STATE.current_hp);
            state.busy = false;
            logMsg(`Достигнут лимит урона за сегодня (UTC+7). У Владососа ещё ${state.boss.hp.toLocaleString("ru-RU")} HP.`);
            renderBattle();
          }
        }, victoryDelayMs);
      }
      return true;
    }
    state.busy = true;
    closeTutorial(true);
    $("boss-poop-stamp").classList.remove("hidden");
    playAnimeFX("ko", "boss-float-layer", { label: state.boss.isCreep ? "ВЫНЕСЕН!" : "ОПУЩЕН!" });
    const b = state.boss;
    const speedBonus = Math.max(15, 160 - state.battleTurn * 15);
    const earned = b.score_reward + speedBonus + (b.isCreep ? Math.floor(state.hero.hp / 2) : state.hero.hp);
    state.score += earned;
    window.GameSFX.win();

    const progressStage = b.isCreep ? state.stageIndex : state.stageIndex + 1;
    submitScoreToServer(false, Math.max(1, progressStage));

    const isFinalBoss = state.mode !== "endless" && !b.isCreep && state.stageIndex >= CONFIG.bosses.length - 1;
    if (isFinalBoss) {
      setTimeout(() => finishRun(true), victoryDelayMs);
    } else {
      setTimeout(() => openRewardScreen(b, earned), victoryDelayMs);
    }
    return true;
  }
  return false;
}

function openRewardScreen(defeatedEnemy, earned) {
  state.pendingReward = {
    isCreep: !!defeatedEnemy.isCreep,
    name: defeatedEnemy.name,
    rating: defeatedEnemy.rating,
    earned
  };
  saveRunProgress();
  const stampEl = $("reward-stamp");
  if (stampEl) {
    stampEl.innerHTML = defeatedEnemy.isCreep
      ? `ШЕСТЁРКА ВЫНЕСЕНА!`
      : `ОПУЩЕН В ${ico("poop", "px-ico-lg", "говно")}!`;
  }
  $("reward-title").textContent = defeatedEnemy.isCreep
    ? `${defeatedEnemy.name} повержен!`
    : `${defeatedEnemy.name} (${defeatedEnemy.rating}/10) повержен!`;
  $("reward-summary").textContent = state.mode === "raid" && state.raid
    ? `Урон за рейд: ${(state.raid.runDamage || 0).toLocaleString("ru-RU")} · Кентов: ${state.raid.kentsKilled || 0}`
    : `+${earned} очков · Текущий счёт: ${state.score}`;

  const upgradePool = shuffle(
    state.deck
      .filter((cid, i, arr) => arr.indexOf(cid) === i)
      .map((cid) => CONFIG.cards[cid])
      .filter((c) => c && c.rarity !== "legendary" && getCardLevel(c.id) < 3)
  );
  const newPool = shuffle(
    Object.values(CONFIG.cards).filter((c) => c.rarity !== "legendary" && !state.deck.includes(c.id))
  );
  const options = [];
  const usedIds = new Set();
  for (let slot = 0; slot < 2; slot++) {
    const wantUpgrade = Math.random() < 0.60;
    const primary = wantUpgrade ? upgradePool : newPool;
    const fallback = wantUpgrade ? newPool : upgradePool;
    let pick = primary.find((c) => !usedIds.has(c.id));
    if (!pick) pick = fallback.find((c) => !usedIds.has(c.id));
    if (pick) {
      usedIds.add(pick.id);
      options.push(pick);
    }
  }

  const container = $("reward-options");
  container.innerHTML = "";

  options.forEach((baseCard) => {
    const owned = state.deck.includes(baseCard.id);
    const curLvl = getCardLevel(baseCard.id);
    const nextLvl = owned ? Math.min(3, curLvl + 1) : 1;
    const view = getCardView(baseCard.id, nextLvl);
    const btn = document.createElement("button");
    btn.className = owned ? "reward-choice reward-upgrade" : "reward-choice";
    const badgeHtml = owned
      ? `<div class="reward-upgrade-tag">ПРОКАЧКА · Ур.${curLvl} -> Ур.${nextLvl} (+${nextLvl - 1})</div>`
      : "";
    const titleTxt = owned
      ? `${baseCard.name} +${nextLvl - 1} (${baseCard.cost}`
      : `+Карта: ${baseCard.name} (${baseCard.cost}`;
    btn.innerHTML = `
      <img src="${baseCard.art}" onerror="this.src='/game/assets/card_back.jpg'" />
      <div>
        ${badgeHtml}
        <strong>${escHtml(titleTxt)} ${ico("energy", "px-ico-sm")})</strong>
        <div class="muted">${escHtml(view.desc)}</div>
      </div>
    `;
    btn.onclick = () => {
      if (owned) {
        state.cardLevels[baseCard.id] = nextLvl;
        window.GameSFX.shield();
      } else {
        state.deck.push(baseCard.id);
        state.cardLevels[baseCard.id] = 1;
        if (state.mode === "raid") {
          if (state.raid) {
            if (!Array.isArray(state.raid.extraCards)) state.raid.extraCards = [];
            state.raid.extraCards.push(baseCard.id);
          }
          if (Array.isArray(state.drawPile)) {
            const insertIdx = Math.floor(Math.random() * (state.drawPile.length + 1));
            state.drawPile.splice(insertIdx, 0, baseCard.id);
          }
        }
        window.GameSFX.click();
      }
      if (state.mode === "raid") syncRaidToServer(false);
      advanceAfterReward();
    };
    container.appendChild(btn);
  });

  const restHeal = defeatedEnemy.isCreep ? 12 : 22;
  const restBtn = document.createElement("button");
  restBtn.className = "reward-choice";
  restBtn.innerHTML = `
    <img src="/game/assets/cards/card_carbonara.jpg" onerror="this.src='/game/assets/card_back.jpg'" />
    <div>
      <strong>Кухня с Ритой (Отдых)</strong>
      <div class="muted">Восстанавливает +${restHeal} HP Выдержки перед следующим боем!</div>
    </div>
  `;
  restBtn.onclick = () => {
    state.hero.hp = Math.min(state.hero.maxHp, state.hero.hp + restHeal);
    window.GameSFX.heal();
    advanceAfterReward();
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
        damage: state.totalDamage,
        mode: state.mode || "story",
        endless_wave: state.endlessWave || 0
      })
    });
    const data = await resp.json();
    if (data.ok) {
      if (data.stats) PLAYER.stats = data.stats;
      if (data.leaderboard) LEADERBOARD = data.leaderboard;
      if (data.endless_leaderboard) ENDLESS_LEADERBOARD = data.endless_leaderboard;
      if (data.total_players) TOTAL_PLAYERS = data.total_players;
      if (data.player_rank) PLAYER_RANK = data.player_rank;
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
  clearSavedRun();
  stopRaidFeedPolling();
  if (state.mode === "raid") {
    const prevTodayBest = (RAID_PARTICIPANT && RAID_PARTICIPANT.today_best_damage) || 0;
    await syncRaidToServer(true);
    const runDmg = state.raid.runDamage || 0;
    const addedToday = Math.max(0, runDmg - prevTodayBest);
    window.GameSFX[won ? "win" : "lose"]();
    $("end-badge").textContent = won ? "ВЛАДОСОС ПОВЕРЖЕН!" : "РЕЙД ЗАВЕРШЁН";
    $("end-title").textContent = won ? "Владосос 20/10 опущен всем чатом!" : `${state.boss.name} дожал Таню`;
    $("end-desc").textContent = `Урон за заход: ${runDmg.toLocaleString("ru-RU")}. В зачёт сегодня (UTC+7): +${addedToday.toLocaleString("ru-RU")} (учитывается 1 лучший заход в день; баффы и прокачка сохранены).`;
    $("end-stats-grid").innerHTML = `
      <div class="stat-cell"><strong>${runDmg.toLocaleString("ru-RU")}</strong><div class="muted">Урон за заход</div></div>
      <div class="stat-cell"><strong>+${addedToday.toLocaleString("ru-RU")}</strong><div class="muted">В пул сегодня</div></div>
      <div class="stat-cell"><strong>${state.raid.kentsKilled || 0}</strong><div class="muted">Кентов убито</div></div>
      <div class="stat-cell"><strong>${((RAID_PARTICIPANT && RAID_PARTICIPANT.best_run_damage) || runDmg).toLocaleString("ru-RU")}</strong><div class="muted">Личный рекорд</div></div>
    `;
    showScreen("end");
    if (won || (RAID_STATE && (RAID_STATE.current_hp ?? 1) <= 0)) {
      showRaidVictoryWithEpilogue();
    }
    return;
  }
  const stageReached = won
    ? CONFIG.bosses.length
    : (state.mode === "endless"
      ? Math.min(CONFIG.bosses.length, Math.max(1, state.endlessWave || 1))
      : (state.boss && state.boss.isCreep ? state.stageIndex : state.stageIndex + 1));
  if (won) {
    const scoreMult = (CONFIG.multipliers && CONFIG.multipliers.score != null) ? CONFIG.multipliers.score : 1;
    state.score += Math.round(500 * scoreMult);
    window.GameSFX.win();
    $("end-badge").innerHTML = `${ico("trophy", "px-ico-sm")} ПОЛНАЯ ПОБЕДА!`;
    $("end-title").innerHTML = `ВСЕ БЫВШИЕ ОПУЩЕНЫ В ${ico("poop", "px-ico-md")}!`;
    $("end-desc").textContent = "Никита 10/10 повержен, Лиза и Рита празднуют на Немировича, а в Бийске снова спокойно.";
  } else {
    window.GameSFX.lose();
    $("end-badge").textContent = "ЗАБЕГ ОКОНЧЕН";
    const enemyTag = state.boss.isCreep ? `Шестёрка этапа ${state.stageIndex + 1}` : `${state.boss.rating}/10`;
    $("end-title").textContent = `${state.boss.name} (${enemyTag}) дожал`;
    $("end-desc").textContent = "Таня отдохнёт после смены и вернётся с новой битой от бабушки.";
  }

  await submitScoreToServer(won, Math.max(1, stageReached));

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

  $("stage-badge").textContent = state.mode === "raid"
    ? (b.isKent ? `КЕНТ ВЛАДОСОСА` : `РЕЙД · ФАЗА ${b.phaseNum || 1}/5`)
    : (state.mode === "endless"
      ? `БЕСК. ВОЛНА ${state.endlessWave || 1}`
      : (b.isCreep ? `ЭТ.${b.stage}/8 · КРИП ${b.waveIndex + 1}/2` : `ЭТ.${b.stage}/8 · БОСС`));
  $("score-badge").textContent = state.mode === "raid" && state.raid
    ? `Урон: ${(state.raid.runDamage || 0).toLocaleString("ru-RU")}`
    : `Очки: ${state.score}`;
  $("rating-badge").textContent = b.isKent ? (b.rating_label || "КЕНТ") : (b.isCreep ? "ШЕСТЁРКА" : `${b.rating}/10`);
  $("rating-badge").classList.toggle("creep-badge", !!b.isCreep);
  const raidBar = $("raid-battle-bar");
  if (raidBar) {
    const isRaid = state.mode === "raid";
    raidBar.classList.toggle("hidden", !isRaid);
    if (isRaid) {
      if ($("raid-bonuses-btn-txt")) $("raid-bonuses-btn-txt").textContent = `Мои бонусы (${countActiveRaidBonuses()})`;
      if ($("raid-daily-hint")) $("raid-daily-hint").textContent = getRaidDailyHintText();
    }
  }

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
  if (b.phase2 && b.phase2Cfg) {
    bSt.push(`<span class="status-chip boss-phase-chip">${ico("rage", "px-ico-sm")} ФАЗА 2: ${escHtml(b.phase2Cfg.title || "")}</span>`);
  }
  if (b.poison > 0) bSt.push(`<span class="status-chip">${ico("poison", "px-ico-sm")} Яд: ${b.poison}</span>`);
  if (Array.isArray(b.mechanics) && b.mechanics.length) {
    b.mechanics.forEach((mc) => {
      bSt.push(`<span class="status-chip">${ico("rage", "px-ico-sm")} ${escHtml(mc.label)}</span>`);
    });
  } else if (b.mechanic && b.mechanic.label) {
    bSt.unshift(`<span class="status-chip">${ico("rage", "px-ico-sm")} ${escHtml(b.mechanic.label)}</span>`);
  }
  if (b.antistun && b.stunImmuneTurns > 0) bSt.push(`<span class="status-chip">${ico("shield", "px-ico-sm")} Анти-стан</span>`);
  if (b.weakTurns > 0) bSt.push(`<span class="status-chip">${ico("shield", "px-ico-sm")} -35% АТК (${b.weakTurns})</span>`);
  if (b.vulnTurns > 0) bSt.push(`<span class="status-chip">${ico("poop", "px-ico-sm")} Уязвим (${b.vulnTurns})</span>`);
  if (b.evadeTurns > 0) bSt.push(`<span class="status-chip">Дистанция (${b.evadeTurns})</span>`);
  if (b.reflectTurns > 0) bSt.push(`<span class="status-chip">${ico("shield", "px-ico-sm")} Шипы ${b.phase2Cfg && b.phase2Cfg.reflect ? b.phase2Cfg.reflect : 3}</span>`);
  if (b.atkBonus !== 0) bSt.push(`<span class="status-chip">${ico("sword", "px-ico-sm")} АТК ${b.atkBonus > 0 ? "+" : ""}${b.atkBonus}</span>`);
  if (b.stunned) bSt.push(`<span class="status-chip">${ico("rage", "px-ico-sm")} ОГЛУШЁН</span>`);
  $("boss-statuses").innerHTML = bSt.join("");

  if (b.stunned) {
    $("boss-intent").innerHTML = `${ico("rage", "px-ico-sm")} Оглушён: пропускает ход!`;
  } else if (b.nextMove) {
    const m = b.nextMove;
    const mKind = m.type || m.kind;
    const calcDmg = Math.max(0, Math.round((m.dmg + (b.atkBonus || 0) + (b.tempAtkBonus || 0)) * (b.weakTurns > 0 ? 0.65 : 1)));
    const hitsLabel = (mKind === "multi" || mKind === "multi_attack") ? ` x${m.hits || 2}` : "";
    const extras = [];
    if (m.block > 0) extras.push(`+${m.block} щита`);
    if (m.heal > 0) extras.push(`+${m.heal} HP`);
    if (m.poison > 0) extras.push(`+${m.poison} яда`);
    if (m.burn > 0) extras.push(`жар -${m.burn}`);
    if (mKind === "pierce" || mKind === "pierce_attack" || mKind === "buff_cheat" || (b.phase2 && b.phase2Cfg && b.phase2Cfg.pierce_all && b.weakTurns === 0) || (b.mechanic && b.mechanic.id === "pierce_30") || getBossMechVal(b, "p5_pierce_35")) {
      extras.push("пробив");
    }
    if (mKind === "attack_tax") extras.push(`налог +${m.tax || 1} ОД`);
    if (mKind === "steal_block_hit") extras.push("кража щита");
    if (mKind === "lock_ally_cd") extras.push("замок + КД");
    if (mKind === "debuff_depress") extras.push("депрессия");
    if (b.phase2 && b.phase2Cfg && b.phase2Cfg.extra_hit && m.dmg > 0) extras.push("+добив");
    const extraTxt = extras.length ? ` · ${extras.join(", ")}` : "";
    $("boss-intent").innerHTML = `${ico("sword", "px-ico-sm")} ${escHtml(m.name)} (${calcDmg}${hitsLabel} ур.${extraTxt})`;
  }

  const hPct = Math.max(0, Math.min(100, (h.hp / h.maxHp) * 100));
  $("hero-hp-fill").style.width = `${hPct}%`;
  $("hero-hp-text").textContent = `${h.hp} / ${h.maxHp}`;
  const effMaxEnergy = h.maxEnergy + ((state.mode === "raid" && state.raid && state.raid.bonuses && state.raid.bonuses.energy) || 0);
  $("energy-badge").innerHTML = `${ico("energy", "px-ico-sm")} ${h.energy}/${effMaxEnergy}`;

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

  const dmgPct = Math.round(getHeroDmgMultiplier(true) * 100);
  const critPct = Math.round(getHeroCritChance(0, true) * 100);
  const statDmgEl = $("stat-dmg-mult");
  const statCritEl = $("stat-crit-chance");
  if (statDmgEl) {
    statDmgEl.textContent = `УРОН: ${dmgPct}%`;
    statDmgEl.classList.toggle("is-buff", dmgPct > 100);
    statDmgEl.classList.toggle("is-debuff", dmgPct < 100);
  }
  if (statCritEl) {
    statCritEl.textContent = `КРИТ: ${critPct}%`;
    statCritEl.classList.toggle("is-buff", critPct > 8);
    statCritEl.classList.toggle("is-debuff", critPct < 8);
  }

  const synEl = $("hero-synergies");
  if (synEl) {
    const syn = h.synergy || { toxic: 0, attack: 0, guard: 0 };
    const mkSyn = (lbl, val, title) => `<span class="synergy-chip ${val >= 2 ? "is-primed" : ""}" title="${title}">${lbl} ${val}/3</span>`;
    synEl.innerHTML = [
      mkSyn("ЯД", syn.toxic || 0, "3 дебафф/яд карты = Супер-Яд"),
      mkSyn("АТК", syn.attack || 0, "3 атаки = Натиск +45% ур. и +30% крит"),
      mkSyn("ЩИТ", syn.guard || 0, "3 защиты/хила = +10 Щит, +4 HP, +1 ОД")
    ].join("");
  }

  const btnUlt = $("btn-ult");
  const ritaReady = isSecretRitaReady();
  btnUlt.disabled = state.busy;
  btnUlt.classList.toggle("ult-ready", h.rage >= 100);
  btnUlt.classList.toggle("ult-locked", h.rage < 100);
  if (ritaReady) {
    btnUlt.innerHTML = h.rage >= 100
      ? `${ico("crown", "px-ico-sm")} <span>СТРАПОН!</span>`
      : `${ico("crown", "px-ico-sm")} <span>РИТА 5/5</span>`;
  } else {
    btnUlt.innerHTML = h.rage >= 100
      ? `${ico("rage", "px-ico-sm")} <span>УЛЬТА!</span>`
      : `${ico("rage", "px-ico-sm")} <span>УЛЬТА ?</span>`;
  }

  const hSt = [];
  if (h.combo > 0) hSt.push(`Комбо x${h.combo}`);
  if (state.mode === "raid" && state.raid && state.raid.allyIdleDmgPct > 0) {
    hSt.push(`Без подруг +${state.raid.allyIdleDmgPct}%`);
  }
  if (h.berserkReady) hSt.push(`${ico("sword", "px-ico-sm")} Натиск +45%`);
  if (h.reflectTurns > 0) hSt.push(`${ico("shield", "px-ico-sm")} Отражение (${h.reflectTurns})`);
  if (h.poison > 0) hSt.push(`${ico("poison", "px-ico-sm")} Яд ${h.poison}`);
  if (h.burn > 0) hSt.push(`${ico("rage", "px-ico-sm")} Духота -${h.burn}`);
  if (h.depressionTurns > 0) hSt.push(`Депрессия -25% (${h.depressionTurns})`);
  if (h.vulnerableTurns > 0) hSt.push(`Слухи (${h.vulnerableTurns})`);
  if (h.healCut) hSt.push(`Чипсы (-50% хил)`);
  if (h.cardTax > 0) hSt.push(`${ico("energy", "px-ico-sm")} Налог +1 ОД`);
  $("hero-statuses").innerHTML = hSt.map((s) => `<span class="status-chip">${s}</span>`).join("");

  ["liza", "rita"].forEach((id) => {
    const al = state.allies[id];
    const cd = al.cd;
    const uses = al.uses || 0;
    const req = (CONFIG.allies[id].ult && CONFIG.allies[id].ult.required_uses) || 3;
    const btn = $(`btn-ally-${id}`);
    const txt = $(`${id}-cd-txt`);
    btn.disabled = state.busy || (cd > 0 && !al.ultReady);
    btn.classList.toggle("ally-ult-ready", !!al.ultReady);
    if (al.ultReady) {
      txt.textContent = cd > 0 ? "УЛЬТА!" : "УЛЬТА + КД!";
    } else {
      txt.textContent = cd > 0 ? `КД:${cd} (${uses}/${req})` : `Готова ${uses}/${req}`;
    }
  });

  const handEl = $("hand-cards");
  handEl.innerHTML = "";
  const shouldDeal = dealAnimationNeeded;
  dealAnimationNeeded = false;
  if (shouldDeal) sfx("deal");

  state.hand.forEach((cid, idx) => {
    const card = getCardView(cid);
    const cost = getCardCost(card);
    const isLocked = idx === state.lockedCardIdx;
    const cardCd = (state.cardCooldowns && state.cardCooldowns[cid]) || 0;
    const canAfford = h.energy >= cost && cardCd === 0;
    const typeIco = card.type === "attack" ? "sword" : card.type === "defense" ? "shield" : (card.type === "heal" || card.type === "support") ? "hp" : "poison";
    const div = document.createElement("div");
    const lvlCls = card.lvl >= 3 ? "lvl-3" : card.lvl === 2 ? "lvl-2" : "";
    const costCls = `cost-${Math.min(2, card.cost)}`;
    const typeCls = `type-${card.type || "attack"}`;
    const legCls = card.rarity === "legendary" ? "is-legendary" : "";
    const cdCls = cardCd > 0 ? "on-cd" : "";
    div.className = `play-card ${lvlCls} ${costCls} ${typeCls} ${legCls} ${cdCls} ${shouldDeal ? "deal-in" : ""} ${selectedHandIdx === idx ? "selected" : ""} ${isLocked ? "locked" : ""} ${!canAfford ? "unaffordable" : ""}`;
    if (shouldDeal) div.style.animationDelay = `${idx * 55}ms`;
    const lvlBadge = card.lvl > 1 ? `<span class="card-lvl-pill">+${card.lvl - 1}</span>` : "";
    div.innerHTML = `
      <div class="card-top">
        <span>${ico(typeIco, "px-ico")}${lvlBadge ? " " + lvlBadge : ""}</span>
        <span class="card-cost">${isLocked ? ico("lock", "px-ico-sm") : (cardCd > 0 ? `КД:${cardCd}` : cost)}</span>
      </div>
      <img class="card-art" src="${card.art}" onerror="this.src='/game/assets/card_back.jpg'" alt="${card.name}" />
      <div class="card-name">${card.displayName}</div>
      <div class="card-short">${card.short_desc}</div>
    `;
    div.onclick = () => {
      if (state.busy) return;
      previewingUlt = false;
      if (selectedHandIdx === idx) {
        playHandCard(idx);
      } else {
        sfx("cardSelect");
        selectedHandIdx = idx;
        renderCardPreview(card, cost, isLocked, cardCd);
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
    const card = getCardView(state.hand[selectedHandIdx]);
    const cardCd = (state.cardCooldowns && state.cardCooldowns[card.id]) || 0;
    renderCardPreview(card, getCardCost(card), selectedHandIdx === state.lockedCardIdx, cardCd);
  }

  $("deck-counts").textContent = `Колода: ${state.drawPile.length} | Сброс: ${state.discardPile.length}`;
  if ($("btn-hand-sort")) {
    const sortLabels = {
      none: "Сорт: Порядок",
      cost_desc: "Сорт: Цена ↓",
      cost_asc: "Сорт: Цена ↑",
      type: "Сорт: Тип"
    };
    $("btn-hand-sort").textContent = sortLabels[uiPrefs.handSort] || "Сорт: Порядок";
  }
  $("btn-end-turn").disabled = state.busy;
  if (tutActive) positionTutorialUI();
}

function renderCardPreview(card, cost, isLocked, cardCd = 0) {
  $("card-preview").classList.remove("hidden");
  $("preview-title").innerHTML = `${escHtml(card.displayName || card.name)} (${cost} ${ico("energy", "px-ico-sm")})`;
  $("preview-desc").textContent = card.desc;
  $("preview-flavor").textContent = card.flavor;
  const playBtn = $("btn-play-selected");
  playBtn.disabled = isLocked || cardCd > 0 || state.hero.energy < cost;
  playBtn.innerHTML = isLocked
    ? `${ico("lock", "px-ico-sm")} ЗАБЛОК.`
    : (cardCd > 0 ? `КД: ${cardCd} Х.` : `СЫГРАТЬ (${cost} ${ico("energy", "px-ico-sm")})`);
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
  sfx("unlockAudio");
  const on = window.GameSFX.toggle();
  syncSoundButtonIcon();
  if (on) sfx("click");
};
if ($("btn-settings")) $("btn-settings").onclick = openSettingsModal;
if ($("btn-menu-settings")) $("btn-menu-settings").onclick = openSettingsModal;
if ($("btn-close-settings")) $("btn-close-settings").onclick = closeSettingsModal;
if ($("btn-close-settings-done")) $("btn-close-settings-done").onclick = closeSettingsModal;

if ($("set-sfx-vol")) {
  $("set-sfx-vol").oninput = (e) => {
    sfx("setSfxVolume", Number(e.target.value) / 100);
    syncSettingsUI();
  };
  $("set-sfx-vol").onchange = () => { sfx("unlockAudio"); sfx("click"); };
}
if ($("btn-sfx-down")) $("btn-sfx-down").onclick = () => { sfx("setSfxVolume", (sfx("getSfxVolume") ?? 0.75) - 0.1); syncSettingsUI(); sfx("click"); };
if ($("btn-sfx-up")) $("btn-sfx-up").onclick = () => { sfx("unlockAudio"); sfx("setSfxVolume", (sfx("getSfxVolume") ?? 0.75) + 0.1); syncSettingsUI(); sfx("click"); };

if ($("set-music-vol")) {
  $("set-music-vol").oninput = (e) => {
    sfx("unlockAudio");
    sfx("setMusicVolume", Number(e.target.value) / 100);
    syncSettingsUI();
  };
}
if ($("btn-music-down")) $("btn-music-down").onclick = () => { sfx("setMusicVolume", (sfx("getMusicVolume") ?? 0.45) - 0.1); syncSettingsUI(); };
if ($("btn-music-up")) $("btn-music-up").onclick = () => { sfx("unlockAudio"); sfx("setMusicVolume", (sfx("getMusicVolume") ?? 0.45) + 0.1); syncSettingsUI(); };

if ($("btn-font-pixel")) $("btn-font-pixel").onclick = () => setFontMode("pixel");
if ($("btn-font-normal")) $("btn-font-normal").onclick = () => setFontMode("normal");

if ($("set-font-scale")) {
  $("set-font-scale").oninput = (e) => setFontScalePct(e.target.value);
  $("set-font-scale").onchange = () => sfx("click");
}
if ($("btn-font-smaller")) $("btn-font-smaller").onclick = () => { setFontScalePct(uiPrefs.fontScalePct - 5); sfx("click"); };
if ($("btn-font-larger")) $("btn-font-larger").onclick = () => { setFontScalePct(uiPrefs.fontScalePct + 5); sfx("click"); };
if ($("font-presets") && $("font-presets").children) {
  Array.from($("font-presets").children).forEach((btn) => {
    btn.onclick = () => {
      if (btn.dataset && btn.dataset.scale) {
        setFontScalePct(btn.dataset.scale);
        sfx("click");
      }
    };
  });
}
if ($("btn-intro-on")) $("btn-intro-on").onclick = () => setIntroEnabled(true);
if ($("btn-intro-off")) $("btn-intro-off").onclick = () => setIntroEnabled(false);

if ($("btn-reset-settings")) {
  $("btn-reset-settings").onclick = () => {
    sfx("setSfxVolume", 0.75);
    sfx("setMusicVolume", 0.45);
    uiPrefs = { fontMode: "pixel", fontScalePct: 100, introEnabled: true };
    saveUiPrefs();
    applyUiSettings();
    sfx("click");
  };
}
$("btn-home").onclick = () => {
  window.GameSFX.click();
  saveRunProgress();
  updateContinueButton();
  showScreen("menu");
};
if ($("btn-continue-run")) $("btn-continue-run").onclick = () => {
  window.GameSFX.click();
  resumeSavedRun();
};
$("btn-start-run").onclick = () => startNewRun(false, "story");
if ($("btn-raid-event")) $("btn-raid-event").onclick = startRaidRun;
if ($("btn-endless")) $("btn-endless").onclick = () => startNewRun(false, "endless");
if ($("btn-deckbuilder")) $("btn-deckbuilder").onclick = () => {
  window.GameSFX.click();
  const loaded = loadCustomDeck();
  workingDeck = { cards: loaded.cards.slice(), legendary: loaded.legendary || null };
  dbFilter = "all";
  renderDeckBuilder();
  showScreen("deckbuilder");
};
if ($("btn-db-reset")) $("btn-db-reset").onclick = () => {
  window.GameSFX.click();
  workingDeck = getDefaultStarterDeckObj();
  saveCustomDeck(workingDeck);
  renderDeckBuilder();
};
if ($("btn-db-save-preset")) $("btn-db-save-preset").onclick = saveCurrentDeckAsPreset;
if ($("db-preset-name")) $("db-preset-name").onkeydown = (e) => {
  if (e && e.key === "Enter") {
    e.preventDefault();
    saveCurrentDeckAsPreset();
  }
};
if ($("btn-hand-sort")) $("btn-hand-sort").onclick = cycleHandSort;
