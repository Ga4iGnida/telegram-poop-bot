// Module: deck.js
function getCardView(cardId, explicitLvl = null) {
  const card = CONFIG.cards[cardId];
  const lvl = explicitLvl || getCardLevel(cardId);
  const st = (card.levels && card.levels[Math.max(0, Math.min(card.levels.length - 1, lvl - 1))]) || {};
  return {
    ...card,
    lvl,
    stats: st,
    short_desc: st.short_desc || card.short_desc,
    desc: st.desc || card.desc,
    displayName: lvl > 1 ? `${card.name} +${lvl - 1}` : card.name
  };
}

let SERVER_SAVED_RUN = null;

function getRunSaveKey() {
  const uid = (PLAYER && PLAYER.user_id) ? PLAYER.user_id : "guest";
  return `tanya_saved_run_${uid}`;
}

function saveRunProgress() {
  if (!state || !state.hero || state.hero.hp <= 0) return;
  if (state.mode === "raid") {
    syncRaidToServer(false);
    return;
  }
  try {
    const payload = {
      v: 1,
      mode: state.mode || "story",
      endlessWave: state.endlessWave || 1,
      stageIndex: state.stageIndex || 0,
      waveIndex: state.waveIndex || 0,
      score: state.score || 0,
      totalTurns: state.totalTurns || 0,
      totalDamage: state.totalDamage || 0,
      deck: state.deck || [],
      cardLevels: state.cardLevels || {},
      hero: state.hero,
      allies: state.allies,
      boss: state.boss,
      drawPile: state.drawPile || [],
      hand: state.hand || [],
      discardPile: state.discardPile || [],
      lockedCardIdx: state.lockedCardIdx ?? -1,
      battleTurn: state.battleTurn || 1,
      pendingReward: state.pendingReward || null
    };
    SERVER_SAVED_RUN = payload;
    localStorage.setItem(getRunSaveKey(), JSON.stringify(payload));
    if (TOKEN && typeof fetch === "function") {
      fetch("/api/game/save", {
        method: "POST",
        keepalive: true,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: TOKEN, save: payload })
      }).catch(() => {});
    }
  } catch (_) {}
}

function loadSavedRun() {
  if (SERVER_SAVED_RUN && SERVER_SAVED_RUN.hero && SERVER_SAVED_RUN.hero.hp > 0 && SERVER_SAVED_RUN.boss) {
    return SERVER_SAVED_RUN;
  }
  try {
    const raw = localStorage.getItem(getRunSaveKey());
    if (!raw) return null;
    const data = JSON.parse(raw);
    if (!data || !data.hero || data.hero.hp <= 0 || !data.boss) return null;
    return data;
  } catch (_) {
    return null;
  }
}

function clearSavedRun() {
  SERVER_SAVED_RUN = null;
  try {
    localStorage.removeItem(getRunSaveKey());
  } catch (_) {}
  if (TOKEN && typeof fetch === "function") {
    try {
      fetch("/api/game/save", {
        method: "POST",
        keepalive: true,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: TOKEN, clear: true })
      }).catch(() => {});
    } catch (_) {}
  }
  updateContinueButton();
}

function updateContinueButton() {
  const btn = $("btn-continue-run");
  const lbl = $("btn-continue-label");
  if (!btn) return;
  const saved = loadSavedRun();
  if (!saved) {
    btn.classList.add("hidden");
    return;
  }
  btn.classList.remove("hidden");
  if (lbl) {
    const hpTxt = `${saved.hero.hp}/${saved.hero.maxHp} HP`;
    lbl.textContent = saved.mode === "endless"
      ? `ПРОДОЛЖИТЬ (БЕСК. ${saved.endlessWave || 1} · ${hpTxt})`
      : `ПРОДОЛЖИТЬ (ЭТ. ${(saved.stageIndex || 0) + 1}/8 · ${hpTxt})`;
  }
}

function resumeSavedRun() {
  const saved = loadSavedRun();
  if (!saved) return;
  state = {
    ...saved,
    busy: false
  };
  selectedHandIdx = null;
  previewingUlt = false;
  dealAnimationNeeded = false;
  if (state.pendingReward) {
    openRewardScreen(state.pendingReward, state.pendingReward.earned || 0);
  } else {
    sortHandCards();
    showScreen("battle");
    renderBattle();
    logMsg("Прогресс забега восстановлен!");
  }
}

function getDefaultStarterDeck() {
  const out = [];
  if (!CONFIG || !CONFIG.cards) return out;
  Object.values(CONFIG.cards).forEach((card) => {
    if (card.starter) {
      for (let i = 0; i < (card.copies || 1); i++) out.push(card.id);
    }
  });
  return out;
}

function getDefaultStarterDeckObj() {
  return { cards: getDefaultStarterDeck(), legendary: null };
}

function getDeckSaveKey() {
  const uid = (PLAYER && PLAYER.user_id) ? PLAYER.user_id : "guest";
  return `tanya_custom_deck_${uid}`;
}

function normalizeCustomDeck(rawObj) {
  const fallback = getDefaultStarterDeckObj();
  if (!CONFIG || !CONFIG.cards || !rawObj) return fallback;
  if (Array.isArray(rawObj)) {
    const cards = [];
    let legendary = null;
    for (const cid of rawObj) {
      const c = CONFIG.cards[cid];
      if (!c) return fallback;
      if (c.rarity === "legendary") {
        if (legendary) return fallback;
        legendary = cid;
      } else {
        cards.push(cid);
      }
    }
    if (cards.length !== 10) return fallback;
    return { cards, legendary };
  }
  if (typeof rawObj === "object" && Array.isArray(rawObj.cards)) {
    const cards = [];
    for (const cid of rawObj.cards) {
      const c = CONFIG.cards[cid];
      if (!c || c.rarity === "legendary") return fallback;
      cards.push(cid);
    }
    if (cards.length !== 10) return fallback;
    let legendary = null;
    if (rawObj.legendary) {
      const lc = CONFIG.cards[rawObj.legendary];
      if (!lc || lc.rarity !== "legendary") return fallback;
      legendary = rawObj.legendary;
    }
    return { cards, legendary };
  }
  return fallback;
}

function loadCustomDeck() {
  const fallback = getDefaultStarterDeckObj();
  if (!CONFIG || !CONFIG.cards) return fallback;
  try {
    const raw = localStorage.getItem(getDeckSaveKey());
    if (!raw) return fallback;
    return normalizeCustomDeck(JSON.parse(raw));
  } catch (_) {
    return fallback;
  }
}

function getStartingDeckList(forceTut = false) {
  if (forceTut) return getDefaultStarterDeck();
  const d = loadCustomDeck();
  return d.legendary ? [...d.cards, d.legendary] : d.cards.slice();
}

function saveCustomDeck(deckObj) {
  const payload = {
    cards: Array.isArray(deckObj.cards) ? deckObj.cards.slice() : [],
    legendary: deckObj.legendary || null
  };
  try {
    localStorage.setItem(getDeckSaveKey(), JSON.stringify(payload));
  } catch (_) {}
  if (TOKEN) {
    try {
      fetch("/api/game/deck", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: TOKEN, deck: payload })
      }).catch(() => {});
    } catch (_) {}
  }
  updateDeckButtonLabel();
}

function updateDeckButtonLabel() {
  const lbl = $("btn-deck-label");
  if (!lbl || !CONFIG) return;
  const deck = loadCustomDeck();
  lbl.textContent = deck.legendary
    ? `КОЛОДА (${deck.cards.length}/10 + ЛЕГ)`
    : `КОЛОДА (${deck.cards.length}/10)`;
}

let workingDeck = null;
let dbFilter = "all";
let dbPresetHintTimer = null;

function getDeckPresetsKey() {
  const uid = (PLAYER && PLAYER.user_id) ? PLAYER.user_id : "guest";
  return `tanya_deck_presets_${uid}`;
}

function loadDeckPresets() {
  try {
    const raw = localStorage.getItem(getDeckPresetsKey());
    if (!raw) return [];
    const arr = JSON.parse(raw);
    if (!Array.isArray(arr)) return [];
    return arr
      .filter((p) => p && typeof p.name === "string" && p.name.trim() && Array.isArray(p.cards) && p.cards.length === 10)
      .slice(0, 5)
      .map((p) => {
        const norm = normalizeCustomDeck({ cards: p.cards, legendary: p.legendary || null });
        return { name: p.name.trim().slice(0, 20), cards: norm.cards, legendary: norm.legendary };
      });
  } catch (_) {
    return [];
  }
}

function saveDeckPresets(presets) {
  try {
    localStorage.setItem(getDeckPresetsKey(), JSON.stringify((presets || []).slice(0, 5)));
  } catch (_) {}
}

function showDeckPresetHint(msg) {
  const el = $("db-preset-hint");
  if (!el) return;
  el.textContent = msg;
  el.classList.remove("hidden");
  if (dbPresetHintTimer) clearTimeout(dbPresetHintTimer);
  dbPresetHintTimer = setTimeout(() => {
    el.classList.add("hidden");
  }, 2600);
}

function isSameDeckObj(a, b) {
  if (!a || !b || (a.legendary || null) !== (b.legendary || null)) return false;
  if (!Array.isArray(a.cards) || !Array.isArray(b.cards) || a.cards.length !== b.cards.length) return false;
  const sa = a.cards.slice().sort().join(",");
  const sb = b.cards.slice().sort().join(",");
  return sa === sb;
}

function renderDeckPresets() {
  const listEl = $("db-presets-list");
  const saveBtn = $("btn-db-save-preset");
  if (saveBtn) saveBtn.disabled = !workingDeck || workingDeck.cards.length !== 10;
  if (!listEl) return;
  const presets = loadDeckPresets();
  listEl.innerHTML = "";
  if (!presets.length) {
    const empty = document.createElement("span");
    empty.className = "muted";
    empty.style.fontSize = "11.5px";
    empty.textContent = "Нет сохранённых колод (макс. 5). Собери 10 карт и назови колоду.";
    listEl.appendChild(empty);
    return;
  }
  presets.forEach((p, idx) => {
    const chip = document.createElement("div");
    chip.className = `db-preset-chip ${isSameDeckObj(workingDeck, p) ? "active" : ""}`;
    const loadBtn = document.createElement("button");
    loadBtn.type = "button";
    loadBtn.className = "db-preset-load";
    loadBtn.textContent = p.legendary ? `${p.name} [+ЛЕГ]` : p.name;
    loadBtn.onclick = () => {
      sfx("cardSelect");
      workingDeck = { cards: p.cards.slice(), legendary: p.legendary || null };
      saveCustomDeck(workingDeck);
      renderDeckBuilder();
      showDeckPresetHint(`Колода «${p.name}» выбрана!`);
    };
    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "db-preset-del";
    delBtn.title = "Удалить колоду";
    delBtn.textContent = "×";
    delBtn.onclick = (e) => {
      if (e && e.stopPropagation) e.stopPropagation();
      sfx("cardCancel");
      const next = loadDeckPresets().filter((_, i) => i !== idx);
      saveDeckPresets(next);
      renderDeckPresets();
    };
    chip.appendChild(loadBtn);
    chip.appendChild(delBtn);
    listEl.appendChild(chip);
  });
}

function saveCurrentDeckAsPreset() {
  if (!workingDeck || workingDeck.cards.length !== 10) {
    sfx("cardCancel");
    showDeckPresetHint("Сначала выбери ровно 10 обычных карт!");
    return;
  }
  const input = $("db-preset-name");
  const rawName = (input ? input.value : "").trim().slice(0, 20);
  if (!rawName) {
    sfx("cardCancel");
    showDeckPresetHint("Введи название колоды (например: Сюжет, Ивент)!");
    return;
  }
  const presets = loadDeckPresets();
  const existingIdx = presets.findIndex((p) => p.name.toLowerCase() === rawName.toLowerCase());
  const entry = {
    name: rawName,
    cards: workingDeck.cards.slice(),
    legendary: workingDeck.legendary || null
  };
  if (existingIdx >= 0) {
    presets[existingIdx] = entry;
  } else if (presets.length >= 5) {
    sfx("cardCancel");
    showDeckPresetHint("Максимум 5 колод! Удали одну, чтобы сохранить новую.");
    return;
  } else {
    presets.push(entry);
  }
  saveDeckPresets(presets);
  saveCustomDeck(workingDeck);
  if (input) input.value = "";
  sfx("cardSelect");
  renderDeckPresets();
  showDeckPresetHint(`Колода «${rawName}» сохранена!`);
}

function matchesDeckFilter(card, filterKey) {
  const isLeg = card.rarity === "legendary";
  if (filterKey === "all") return true;
  if (filterKey === "legendary") return isLeg;
  if (isLeg) return false;
  if (filterKey === "support") return card.type === "support" || card.type === "heal";
  return card.type === filterKey;
}

function renderDeckBuilder() {
  if (!CONFIG || !CONFIG.cards) return;
  if (!workingDeck || !Array.isArray(workingDeck.cards)) {
    const loaded = loadCustomDeck();
    workingDeck = { cards: loaded.cards.slice(), legendary: loaded.legendary || null };
  }
  const list = $("deckbuilder-list");
  if (!list) return;
  list.innerHTML = "";

  const filterBtns = document.querySelectorAll("#db-filters .db-filter-btn");
  filterBtns.forEach((fbtn) => {
    const fk = fbtn.dataset.filter || "all";
    fbtn.classList.toggle("active", fk === dbFilter);
    fbtn.onclick = () => {
      sfx("click");
      dbFilter = fk;
      renderDeckBuilder();
    };
  });

  if ($("db-count-badge")) $("db-count-badge").textContent = `Обычные: ${workingDeck.cards.length} / 10`;
  if ($("db-leg-badge")) $("db-leg-badge").textContent = `Легенда: ${workingDeck.legendary ? 1 : 0} / 1`;
  renderDeckPresets();

  const allCards = Object.values(CONFIG.cards).slice().sort((a, b) => {
    const al = a.rarity === "legendary" ? 0 : 1;
    const bl = b.rarity === "legendary" ? 0 : 1;
    if (al !== bl) return al - bl;
    return (a.cost || 0) - (b.cost || 0);
  }).filter((c) => matchesDeckFilter(c, dbFilter));

  allCards.forEach((c) => {
    const isLeg = c.rarity === "legendary";
    const pickedCount = isLeg
      ? (workingDeck.legendary === c.id ? 1 : 0)
      : workingDeck.cards.filter((id) => id === c.id).length;

    const wrap = document.createElement("div");
    wrap.className = `db-card ${pickedCount > 0 ? "is-picked" : ""} ${isLeg ? "is-legendary" : ""}`;
    const badge = pickedCount > 0 ? ` [${pickedCount}]` : "";
    const tag = isLeg ? "ЛЕГЕНДА · " : "";

    if (isLeg) {
      const legHead = document.createElement("div");
      legHead.className = "db-card-head";
      legHead.innerHTML = `
        <img src="${c.art}" onerror="this.src='/game/assets/card_back.jpg'" alt="" />
        <div style="flex:1">
          <div class="db-card-title">${escHtml(c.name)}${badge} (${c.cost} ОД)</div>
          <div class="muted">${tag}${escHtml(c.short_desc)}</div>
        </div>
      `;
      const legDesc = document.createElement("div");
      legDesc.className = "db-card-desc";
      legDesc.textContent = c.desc;
      const legCtrls = document.createElement("div");
      legCtrls.className = "db-card-controls";
      const legBtn = document.createElement("button");
      legBtn.type = "button";
      legBtn.className = "db-step-btn db-leg-toggle";
      legBtn.textContent = pickedCount > 0 ? "УБРАТЬ" : "ВЫБРАТЬ";
      legCtrls.appendChild(legBtn);
      wrap.appendChild(legHead);
      wrap.appendChild(legDesc);
      wrap.appendChild(legCtrls);

      const toggleLeg = () => {
        if (workingDeck.legendary === c.id) {
          workingDeck.legendary = null;
          sfx("cardCancel");
        } else {
          workingDeck.legendary = c.id;
          sfx("cardSelect");
        }
        if (workingDeck.cards.length === 10) saveCustomDeck(workingDeck);
        renderDeckBuilder();
      };
      legBtn.onclick = (e) => { if (e && e.stopPropagation) e.stopPropagation(); toggleLeg(); };
      wrap.onclick = toggleLeg;
    } else {
      const head = document.createElement("div");
      head.className = "db-card-head";
      head.innerHTML = `
        <img src="${c.art}" onerror="this.src='/game/assets/card_back.jpg'" alt="" />
        <div style="flex:1">
          <div class="db-card-title">${escHtml(c.name)}${badge} (${c.cost} ОД)</div>
          <div class="muted">${escHtml(c.short_desc)}</div>
        </div>
      `;
      const descEl = document.createElement("div");
      descEl.className = "db-card-desc";
      descEl.textContent = c.desc;

      const ctrls = document.createElement("div");
      ctrls.className = "db-card-controls";
      const subBtn = document.createElement("button");
      subBtn.type = "button";
      subBtn.className = "db-step-btn";
      subBtn.textContent = "-";
      subBtn.disabled = pickedCount <= 0;
      const countPill = document.createElement("span");
      countPill.className = "db-count-pill";
      countPill.textContent = `x${pickedCount}`;
      const addBtn = document.createElement("button");
      addBtn.type = "button";
      addBtn.className = "db-step-btn";
      addBtn.textContent = "+";
      addBtn.disabled = workingDeck.cards.length >= 10;
      ctrls.appendChild(subBtn);
      ctrls.appendChild(countPill);
      ctrls.appendChild(addBtn);

      wrap.appendChild(head);
      wrap.appendChild(descEl);
      wrap.appendChild(ctrls);

      const addCopy = () => {
        if (workingDeck.cards.length >= 10) {
          sfx("cardCancel");
          return;
        }
        workingDeck.cards.push(c.id);
        sfx("cardSelect");
        if (workingDeck.cards.length === 10) saveCustomDeck(workingDeck);
        renderDeckBuilder();
      };
      const subCopy = () => {
        const idx = workingDeck.cards.lastIndexOf(c.id);
        if (idx === -1) {
          sfx("cardCancel");
          return;
        }
        workingDeck.cards.splice(idx, 1);
        sfx("cardCancel");
        if (workingDeck.cards.length === 10) saveCustomDeck(workingDeck);
        renderDeckBuilder();
      };
      subBtn.onclick = (e) => { if (e && e.stopPropagation) e.stopPropagation(); subCopy(); };
      addBtn.onclick = (e) => { if (e && e.stopPropagation) e.stopPropagation(); addCopy(); };
      wrap.onclick = addCopy;
    }
    list.appendChild(wrap);
  });
}

