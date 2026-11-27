// Module: story_dossier.js
function renderStoryLinesHtml(lines) {
  return (lines || []).map((ln) => `
    <div class="story-line">
      <img class="story-line-avatar" src="${escHtml(ln.avatar)}" onerror="this.src='/game/assets/card_back.jpg'" alt="${escHtml(ln.speaker)}" />
      <div class="story-line-body">
        <b>${escHtml(ln.speaker)}</b> <span class="muted">(${escHtml(ln.role)})</span>: ${escHtml(ln.text)}
      </div>
    </div>
  `).join("");
}

let storyTab = "main";

function renderStoryChronicle() {
  if (!CONFIG || !CONFIG.story) return;
  const list = $("story-chronicle-list");
  if (!list) return;
  document.querySelectorAll("#story-tabs .db-filter-btn").forEach((tb) => {
    tb.classList.toggle("active", tb.dataset.storyTab === storyTab);
  });
  list.innerHTML = "";
  const story = CONFIG.story;

  const addSimpleCard = (sec) => {
    if (!sec) return;
    const card = document.createElement("div");
    card.className = "story-chapter-card";
    card.innerHTML = `
      <div class="story-chapter-head">
        <strong>${escHtml(sec.title)}</strong>
        <span class="rating-chip">${escHtml(sec.tag)}</span>
      </div>
      ${renderStoryLinesHtml(sec.lines)}
    `;
    list.appendChild(card);
  };

  if (storyTab === "raid") {
    const rStory = (CONFIG.raid_event && CONFIG.raid_event.story) || {};
    const order = [...((CONFIG.raid_event && CONFIG.raid_event.story_order) || []), "epilogue"];
    order.forEach((k) => addSimpleCard(rStory[k]));
    return;
  }

  addSimpleCard(story.prologue);

  CONFIG.bosses.forEach((b) => {
    const ch = story.chapters && story.chapters[b.id];
    const creepsHtml = (b.creeps || []).map((c, idx) => {
      const cScene = story.creeps && story.creeps[c.id];
      if (!cScene) return "";
      return `
        <div class="story-subhead">ШЕСТЁРКА ${idx + 1}/2 · ${escHtml(c.name)}</div>
        ${renderStoryLinesHtml(cScene.lines)}
      `;
    }).join("");
    const bossHtml = ch ? `
      <div class="story-subhead boss-subhead">БОСС ЭТАПА · ${escHtml(b.name)} (${b.rating}/10)</div>
      ${renderStoryLinesHtml(ch.lines)}
    ` : "";
    if (!creepsHtml && !bossHtml) return;

    const card = document.createElement("div");
    card.className = "story-chapter-card";
    card.innerHTML = `
      <div class="story-chapter-head">
        <strong>${escHtml((ch && ch.title) || b.name)}</strong>
        <span class="rating-chip">${escHtml((ch && ch.tag) || `${b.rating}/10`)}</span>
      </div>
      ${creepsHtml}
      ${bossHtml}
    `;
    list.appendChild(card);
  });

  addSimpleCard(story.epilogue);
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
  const canAllySkip = st.id === "call_ally" && state && Object.values(state.allies || {}).every((al) => al.cd > 0);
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

function describeEnemyMove(m, enemy) {
  const atkBonus = (enemy && enemy.atkBonus) || 0;
  const rawDmg = (m.dmg || 0) + atkBonus;
  const dmg = Math.max(0, enemy && enemy.weakTurns > 0 ? Math.round(rawDmg * 0.65) : rawDmg);
  switch (m.type) {
    case "attack": return `${dmg} урона`;
    case "heavy": return `${dmg} тяжёлого урона`;
    case "multi": return `${dmg} x${m.hits || 2} урона`;
    case "buff": return `+${m.block} Щита врагу и ${dmg} урона`;
    case "buff_atk": return `${dmg} ур. и +${m.atk_up} к атаке до конца боя`;
    case "poison": return `${dmg} ур. и +${m.poison} Яда` + (m.id === "chips" || m.id === "crunch_mic" ? " (лечение -50%!)" : "");
    case "burn": return `+${m.block || 0} Щита, ${dmg} ур. и Духота -${m.burn} HP/ход пока есть броня`;
    case "lock": return `${dmg} ур. и блокирует случайную карту на 1 ход`;
    case "evade": return `+${m.block} Щита, ${dmg} ур. и Уклонение (-40% от прямых атак)`;
    case "pierce": return `${dmg} урона СКВОЗЬ половину щита`;
    case "steal_card": return `${dmg} ур., лечится +10 HP и -1 карта на след. ход`;
    case "vulnerable": return `${dmg} ур. и Слухи (+25% урона по Тане на 2 хода)`;
    case "drain": return `${dmg} ур. и отхил врага на +${m.heal} HP`;
    case "tax": return `${dmg} ур. и следующая карта +1 ОД`;
    case "choke": return `${dmg} ур. и отнимает -1 ОД на следующий ход!`;
    case "buff_cheat": return `+${m.block} Щита и ${dmg} ур. сквозь половину щита`;
    case "attack_self": return `${dmg} ур. (сам теряет -${m.self_dmg} HP)`;
    case "attack_discard": return `${dmg} ур. (+6% Ярости Тане)`;
    default: return `${dmg} урона`;
  }
}

function openEnemyModal(enemy, overrideStage = null, isCreepFlag = null) {
  if (!enemy) return;
  const isCr = isCreepFlag !== null ? isCreepFlag : !!enemy.isCreep;
  const stageNum = overrideStage || enemy.stage || "?";
  $("enemy-modal-tag").textContent = ((state && state.mode === "raid") || enemy.isRaidBoss || enemy.isRaidKent)
    ? ((enemy.isKent || enemy.isRaidKent) ? "КЕНТ ВЛАДОСОСА" : `РЕЙД · ФАЗА ${enemy.phaseNum || 1}/5`)
    : (isCr
      ? `ШЕСТЁРКА ЭТАПА ${stageNum}`
      : `БОСС ${enemy.rating}/10 · ЭТАП ${stageNum}/8`);
  $("enemy-modal-avatar").src = enemy.avatar || "/game/assets/card_back.jpg";
  $("enemy-modal-name").textContent = enemy.name || "Враг";
  $("enemy-modal-sub").textContent = enemy.subtitle || "";
  $("enemy-modal-hp").textContent = enemy.hp !== undefined
    ? `HP: ${enemy.hp} / ${enemy.max_hp}${enemy.block ? ` | Щит: ${enemy.block}` : ""}`
    : `Макс. HP: ${enemy.max_hp}`;
  $("enemy-modal-trait").textContent = enemy.trait || "Коварный противник у подъезда.";
  $("enemy-modal-intro").textContent = enemy.intro || "";

  const movesList = $("enemy-modal-moves");
  movesList.innerHTML = "";
  (enemy.moves || []).forEach((m) => {
    const row = document.createElement("div");
    const isNext = !!(enemy.nextMove && enemy.nextMove.id === m.id);
    row.className = `enemy-move-row ${isNext ? "is-next" : ""}`;
    const nextMark = isNext ? " [СЛЕДУЮЩИЙ ХОД]" : "";
    row.innerHTML = `<strong>${escHtml(m.name)}${nextMark}</strong>: ${escHtml(describeEnemyMove(m, enemy))}`;
    movesList.appendChild(row);
  });

  const p2 = enemy.phase2Cfg || (typeof enemy.phase2 === "object" ? enemy.phase2 : null);
  if (p2) {
    const p2Row = document.createElement("div");
    p2Row.className = "enemy-move-row enemy-phase2-row";
    const pct = Math.round((p2.threshold || 0.5) * 100);
    p2Row.innerHTML = `<strong>ФАЗА 2 (&lt;=${pct}% HP · ${escHtml(p2.title || "ЯРОСТЬ")})</strong>: ${escHtml(p2.desc || "")}`;
    movesList.appendChild(p2Row);
    if (p2.extra_move && !(enemy.moves || []).some((m) => m.id === p2.extra_move.id)) {
      const em = p2.extra_move;
      const emRow = document.createElement("div");
      emRow.className = "enemy-move-row";
      emRow.innerHTML = `<strong>[ФАЗА 2] ${escHtml(em.name)}</strong>: ${escHtml(describeEnemyMove(em, enemy))}`;
      movesList.appendChild(emRow);
    }
  } else {
    if (enemy.antistun) {
      const asRow = document.createElement("div");
      asRow.className = "enemy-move-row enemy-phase2-row";
      asRow.innerHTML = `<strong>АНТИ-СТАН</strong>: После оглушения получает 1 ход невосприимчивости к новому стану.`;
      movesList.appendChild(asRow);
    }
    if (Array.isArray(enemy.mechanics) && enemy.mechanics.length) {
      enemy.mechanics.forEach((mc) => {
        const mRow = document.createElement("div");
        mRow.className = "enemy-move-row enemy-phase2-row";
        mRow.innerHTML = `<strong>МЕХАНИКА ФАЗЫ (${escHtml(mc.label || "")})</strong>: ${escHtml(mc.desc || "")}`;
        movesList.appendChild(mRow);
      });
    } else if (enemy.mechanic) {
      const mRow = document.createElement("div");
      mRow.className = "enemy-move-row enemy-phase2-row";
      mRow.innerHTML = `<strong>ОСОБАЯ МЕХАНИКА (${escHtml(enemy.mechanic.label || "")})</strong>: ${escHtml(enemy.mechanic.desc || "")}`;
      movesList.appendChild(mRow);
    }
  }

  $("modal-enemy").classList.remove("hidden");
}

let dossierTab = "main";

function renderDossier() {
  if (!CONFIG) return;
  const list = $("dossier-list");
  if (!list) return;
  document.querySelectorAll("#dossier-tabs .db-filter-btn").forEach((tb) => {
    tb.classList.toggle("active", tb.dataset.dossierTab === dossierTab);
  });
  list.innerHTML = "";
  if (dossierTab === "raid" && CONFIG.raid_event) {
    const rev = CONFIG.raid_event;
    const boss = rev.boss;
    if (boss) {
      const phases = boss.phases || [];
      const p0 = phases[0] || {};
      const bossDiv = document.createElement("div");
      bossDiv.className = "dossier-item clickable";
      bossDiv.innerHTML = `
        <img src="${escHtml(boss.art)}" onerror="this.src='/game/assets/card_back.jpg'" alt="${escHtml(boss.name)}" />
        <div class="dossier-meta">
          <div><strong>${escHtml(boss.name)} (Хаванов)</strong><span class="rating-chip">${boss.rating || 20}/10</span></div>
          <div style="color:#d8b870;margin:2px 0;">${escHtml(boss.rating_label || "Босс ивента")} · 5 фаз (${(RAID_STATE && RAID_STATE.max_hp || 500000).toLocaleString("ru-RU")} HP)</div>
          <div class="muted">${escHtml(boss.bio || "")}</div>
        </div>
      `;
      const mkPhaseEnemy = (ph) => ({
        id: boss.id,
        name: boss.name,
        rating: boss.rating || 20,
        isRaidBoss: true,
        phaseNum: ph.phase || 1,
        avatar: ph.art || boss.art,
        subtitle: ph.name,
        max_hp: (RAID_STATE && RAID_STATE.max_hp) || 500000,
        trait: boss.bio,
        intro: (ph.barks && ph.barks.length) ? `Реплики: «${ph.barks.join("» · «")}»` : "",
        moves: ph.moves || [],
        antistun: !!boss.antistun,
        mechanics: ph.mechanics || [],
      });
      bossDiv.onclick = () => {
        window.GameSFX.click();
        openEnemyModal(mkPhaseEnemy(p0), 1, false);
      };
      if (phases.length) {
        const meta = bossDiv.children[1] || bossDiv;
        const phRow = document.createElement("div");
        phRow.className = "dossier-creeps-row";
        phases.forEach((ph) => {
          const btn = document.createElement("button");
          btn.className = "dossier-creep-btn";
          btn.innerHTML = `<img src="${escHtml(ph.art || boss.art)}" alt="Фаза ${ph.phase}" /><span>Фаза ${ph.phase} (${ph.max_pct}%-${ph.min_pct}%)</span>`;
          btn.onclick = (e) => {
            if (e && e.stopPropagation) e.stopPropagation();
            window.GameSFX.click();
            openEnemyModal(mkPhaseEnemy(ph), ph.phase, false);
          };
          phRow.appendChild(btn);
        });
        meta.appendChild(phRow);
      }
      list.appendChild(bossDiv);
    }

    (rev.kents || []).forEach((k, idx) => {
      const kEnemy = {
        id: k.id,
        name: k.name,
        rating: k.rating,
        isKent: true,
        isRaidKent: true,
        avatar: k.art,
        subtitle: `${k.rating_label} · Кент Владососа`,
        max_hp: k.max_hp,
        trait: k.desc,
        intro: (k.barks && k.barks.length) ? `Фразы: «${k.barks.join("» · «")}»` : "",
        moves: k.moves || [],
        mechanic: { label: "Механика кента", desc: k.mech || "" },
      };
      const kDiv = document.createElement("div");
      kDiv.className = "dossier-item clickable";
      kDiv.innerHTML = `
        <img src="${escHtml(k.art)}" onerror="this.src='/game/assets/card_back.jpg'" alt="${escHtml(k.name)}" />
        <div class="dossier-meta">
          <div><strong>Кент #${idx + 1}. ${escHtml(k.name)}</strong><span class="rating-chip">${escHtml(k.rating_label || `${k.rating}/10`)}</span></div>
          <div style="color:#d8b870;margin:2px 0;">${escHtml(k.mech || "")}</div>
          <div class="muted">${escHtml(k.desc || "")} (HP: ${k.max_hp})</div>
        </div>
      `;
      kDiv.onclick = () => {
        window.GameSFX.click();
        openEnemyModal(kEnemy, 1, true);
      };
      list.appendChild(kDiv);
    });
    return;
  }
  CONFIG.bosses.forEach((b) => {
    const div = document.createElement("div");
    div.className = "dossier-item clickable";
    div.innerHTML = `
      <img src="${b.avatar}" onerror="this.src='/game/assets/card_back.jpg'" alt="${b.name}" />
      <div class="dossier-meta">
        <div><strong>${b.stage}. ${b.name}</strong><span class="rating-chip">${b.rating}/10</span></div>
        <div style="color:#d8b870;margin:2px 0;">${b.subtitle}</div>
        <div class="muted">${b.trait} (HP: ${b.max_hp})</div>
      </div>
    `;
    div.onclick = () => {
      window.GameSFX.click();
      openEnemyModal(b, b.stage, false);
    };
    if (b.creeps && b.creeps.length) {
      const meta = div.children[1] || div;
      const crRow = document.createElement("div");
      crRow.className = "dossier-creeps-row";
      b.creeps.forEach((cr) => {
        const btn = document.createElement("button");
        btn.className = "dossier-creep-btn";
        btn.innerHTML = `<img src="${cr.avatar}" alt="${escHtml(cr.name)}" /><span>${escHtml(cr.name)}</span>`;
        btn.onclick = (e) => {
          if (e && e.stopPropagation) e.stopPropagation();
          window.GameSFX.click();
          openEnemyModal(cr, b.stage, true);
        };
        crRow.appendChild(btn);
      });
      meta.appendChild(crRow);
    }
    list.appendChild(div);
  });
}

let RAID_STATE = { event_id: "sonya_syphilis", active: true, title: "Бывшая Артёма", boss_name: "Соня Сифилисная", max_hp: 600000, current_hp: 600000 };
let RAID_PARTICIPANT = null;
let RAID_LEADERBOARD = [];
let lbTab = "global";
let crownBurstTimer = null;

function renderRaidMenuBanner() {
  const btn = $("btn-raid-event");
  const bar = $("menu-raid-bar");
  if (!btn || !bar) return;
  const ev = RAID_STATE || {};
  const active = ev.active !== false;
  btn.classList.toggle("hidden", !active);
  bar.classList.toggle("hidden", !active);
  if (!active) return;
  const maxHp = Math.max(1, ev.max_hp || 500000);
  const curHp = Math.max(0, ev.current_hp ?? maxHp);
  const pct = Math.max(0, Math.min(100, (curHp / maxHp) * 100));
  const evTitle = ev.title || "Ивент";
  const bossName = ev.boss_name || "Босс";
  if ($("btn-raid-label")) {
    $("btn-raid-label").textContent = curHp <= 0 ? "ИВЕНТ ПРОЙДЕН · ТОП-3 И КОРОНЫ" : `ИВЕНТ: ${evTitle.toUpperCase()}`;
  }
  if ($("menu-raid-title")) {
    if (curHp <= 0) {
      $("menu-raid-title").textContent = `${bossName} ПОВЕРЖЕН!`;
    } else {
      const myBest = RAID_PARTICIPANT ? RAID_PARTICIPANT.best_run_damage : 0;
      $("menu-raid-title").textContent = myBest > 0 ? `${bossName} · Твой рекорд: ${myBest.toLocaleString("ru-RU")}` : bossName;
    }
  }
  if ($("menu-raid-hp-txt")) $("menu-raid-hp-txt").textContent = `${curHp.toLocaleString("ru-RU")} / ${maxHp.toLocaleString("ru-RU")}`;
  if ($("menu-raid-hp-fill")) $("menu-raid-hp-fill").style.width = `${pct}%`;
}

function spawnCrownBurst(count = 24) {
  const layer = $("crown-burst-layer");
  if (!layer) return;
  layer.innerHTML = "";
  for (let i = 0; i < count; i++) {
    const img = document.createElement("img");
    img.src = "/game/assets/icons/icon_crown.png";
    img.className = "flying-crown";
    img.alt = "";
    const angle = (Math.PI * 2 * i) / count + (Math.random() - 0.5) * 0.35;
    const dist = 120 + Math.random() * 210;
    const dx = Math.round(Math.cos(angle) * dist);
    const dy = Math.round(Math.sin(angle) * dist);
    const rot = Math.round((Math.random() - 0.5) * 540);
    const sc = (0.85 + Math.random() * 0.85).toFixed(2);
    const dur = (1.4 + Math.random() * 1.1).toFixed(2);
    const delay = (Math.random() * 0.45).toFixed(2);
    img.style.cssText = `--dx:${dx}px;--dy:${dy}px;--rot:${rot}deg;--sc:${sc};--dur:${dur}s;animation-delay:${delay}s;`;
    layer.appendChild(img);
  }
}

function closeRaidVictoryModal() {
  if (crownBurstTimer && typeof clearInterval === "function") {
    clearInterval(crownBurstTimer);
    crownBurstTimer = null;
  }
  const modal = $("modal-raid-victory");
  if (modal) modal.classList.add("hidden");
  const layer = $("crown-burst-layer");
  if (layer) layer.innerHTML = "";
}

function openRaidVictoryModal() {
  const modal = $("modal-raid-victory");
  const topBox = $("raid-victory-top3");
  if (!modal || !topBox) return;
  const top3 = (RAID_LEADERBOARD || []).slice(0, 3);
  if (!top3.length) {
    topBox.innerHTML = `<div class="victory-podium-row"><span class="muted">Нет данных о победителях.</span></div>`;
  } else {
    topBox.innerHTML = top3.map((r, i) => {
      const rank = r.rank || (i + 1);
      const uname = r.username ? ` <span class="muted">(@${escHtml(r.username)})</span>` : "";
      return `
        <div class="victory-podium-row top-${rank}">
          <div>
            <div class="victory-podium-name">
              <strong>#${rank} ${escHtml(r.display_name || "Игрок")}</strong>${uname}
              <img src="/game/assets/icons/icon_crown.png" class="px-ico-sm crown-ico" alt="Корона" />
            </div>
            <div class="muted">Макс заход: ${(r.best_run_damage || 0).toLocaleString("ru-RU")} · Кентов: ${r.kents_killed || 0}</div>
          </div>
          <div class="victory-podium-dmg">${(r.total_damage || 0).toLocaleString("ru-RU")}</div>
        </div>
      `;
    }).join("");
  }
  modal.classList.remove("hidden");
  spawnCrownBurst(28);
  if (crownBurstTimer && typeof clearInterval === "function") clearInterval(crownBurstTimer);
  if (typeof setInterval === "function") {
    crownBurstTimer = setInterval(() => {
      if (!modal.classList.contains("hidden")) spawnCrownBurst(22);
    }, 2100);
  }
}

function showRaidVictoryWithEpilogue() {
  const ep = CONFIG && CONFIG.raid_event && CONFIG.raid_event.story && CONFIG.raid_event.story.epilogue;
  const seen = getRaidStorySeenSet();
  if (ep && ep.lines && ep.lines.length && !seen.has("epilogue")) {
    openStoryScene(ep, "К ИТОГАМ!", () => {
      markRaidStorySeen("epilogue");
      openRaidVictoryModal();
    });
    return;
  }
  openRaidVictoryModal();
}

function renderLeaderboard() {
  const list = $("leaderboard-list");
  list.innerHTML = "";

  const tabBtns = document.querySelectorAll("#lb-tabs .db-filter-btn");
  tabBtns.forEach((tb) => {
    const k = tb.dataset.lbtab || "global";
    tb.classList.toggle("active", k === lbTab);
    tb.onclick = () => {
      sfx("click");
      lbTab = k;
      renderLeaderboard();
    };
  });

  if (lbTab === "endless") {
    const head = document.createElement("div");
    head.className = "dossier-item";
    head.innerHTML = `<div class="dossier-meta">Бесконечный режим · Отдельный рейтинг по волнам и очкам</div>`;
    list.appendChild(head);
    const rows = ENDLESS_LEADERBOARD || [];
    if (!rows.length) {
      const empty = document.createElement("div");
      empty.className = "dossier-item";
      empty.innerHTML = `<div class="dossier-meta">Пока пусто. Зайди в Бесконечный режим и поставь рекорд!</div>`;
      list.appendChild(empty);
      return;
    }
    rows.forEach((r) => {
      const isMe = PLAYER.user_id && r.user_id === PLAYER.user_id;
      const div = document.createElement("div");
      div.className = `lb-item ${isMe ? "lb-me" : ""}`;
      const uname = r.username ? ` (@${escHtml(r.username)})` : "";
      const crown = r.raid_crown ? ` <img src="/game/assets/icons/icon_crown.png" class="px-ico-sm crown-ico" title="Топ-${r.raid_crown} рейда" alt="Корона" />` : "";
      div.innerHTML = `
        <div>
          <strong>#${r.rank} ${escHtml(r.display_name)}${uname}${crown}</strong>
          <div class="muted">Макс волна: ${r.endless_best_wave || 0}</div>
        </div>
        <div style="text-align:right;">
          <strong style="color:#c49bff;font-size:15px;font-family:var(--font-pixel);">${r.endless_best_score || 0}</strong>
          <div class="muted">очков</div>
        </div>
      `;
      list.appendChild(div);
    });
    return;
  }

  if (lbTab === "raid") {
    const ev = RAID_STATE || {};
    const head = document.createElement("div");
    head.className = "dossier-item";
    head.innerHTML = `<div class="dossier-meta">Рейд «${escHtml(ev.title || "Бывший Муж Риты")}» · Осталось HP: ${(ev.current_hp ?? 500000).toLocaleString("ru-RU")} / ${(ev.max_hp || 500000).toLocaleString("ru-RU")} (учитывается макс. урон за день)</div>`;
    list.appendChild(head);

    if (!RAID_LEADERBOARD.length) {
      const empty = document.createElement("div");
      empty.className = "dossier-item";
      empty.innerHTML = `<div class="dossier-meta">Пока никто не бил босса ивента. Будь первым!</div>`;
      list.appendChild(empty);
      return;
    }
    RAID_LEADERBOARD.forEach((r) => {
      const isMe = PLAYER.user_id && r.user_id === PLAYER.user_id;
      const div = document.createElement("div");
      div.className = `lb-item ${isMe ? "lb-me" : ""}`;
      const uname = r.username ? ` (@${escHtml(r.username)})` : "";
      const crown = r.rank <= 3 ? ` <img src="/game/assets/icons/icon_crown.png" class="px-ico-sm crown-ico" alt="Корона" />` : "";
      div.innerHTML = `
        <div>
          <strong>#${r.rank} ${escHtml(r.display_name)}${uname}${crown}</strong>
          <div class="muted">Макс заход: ${r.best_run_damage.toLocaleString("ru-RU")} · Кентов: ${r.kents_killed}</div>
        </div>
        <div style="text-align:right;">
          <strong style="color:#ff7ac6;font-size:15px;font-family:var(--font-pixel);">${r.total_damage.toLocaleString("ru-RU")}</strong>
          <div class="muted">урон за рейд</div>
        </div>
      `;
      list.appendChild(div);
    });
    return;
  }

  const metaParts = [`Общий рейтинг по всем чатам · Игроков: ${TOTAL_PLAYERS || LEADERBOARD.length}`];
  if (PLAYER_RANK) metaParts.push(`Твоё место: #${PLAYER_RANK}`);
  const headCard = document.createElement("div");
  headCard.className = "dossier-item";
  headCard.innerHTML = `<div class="dossier-meta">${escHtml(metaParts.join(" · "))}</div>`;
  list.appendChild(headCard);

  if (!LEADERBOARD.length) {
    const emptyCard = document.createElement("div");
    emptyCard.className = "dossier-item";
    emptyCard.innerHTML = `<div class="dossier-meta">Пока пусто. Стань первым, кто разъебёт Никиту (10/10)!</div>`;
    list.appendChild(emptyCard);
    return;
  }
  LEADERBOARD.forEach((r) => {
    const isMe = PLAYER.user_id && r.user_id === PLAYER.user_id;
    const div = document.createElement("div");
    div.className = `lb-item ${isMe ? "lb-me" : ""}`;
    const uname = r.username ? ` (@${escHtml(r.username)})` : "";
    const turns = r.best_turns ? ` · ${ico("energy", "px-ico-sm")} ${r.best_turns}х` : "";
    const rankBadge = r.rank === 1 ? `${ico("trophy", "px-ico-sm")} #1` : `#${r.rank}`;
    const crown = r.raid_crown ? ` <img src="/game/assets/icons/icon_crown.png" class="px-ico-sm crown-ico" title="Топ-${r.raid_crown} рейда" alt="Корона" />` : "";
    div.innerHTML = `
      <div>
        <strong>${rankBadge} ${escHtml(r.display_name)}${uname}${crown}</strong>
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

function getCardLevel(cardId) {
  return (state && state.cardLevels && state.cardLevels[cardId]) || 1;
}

