// Module: profile_tree.js — Profile, Pan/Zoom PoE Skill Tree, 12 Ascendancies, Wardrobe

let profileTab = "stats";
let selectedTreeNodeId = "origin";
let treePan = { x: 0, y: 0, zoom: 0.72, dragging: false, sx: 0, sy: 0 };

async function metaApiPost(url, body = {}) {
  try {
    const resp = await fetchWithTimeout(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token: TOKEN, ...body }),
    }, 8000);
    return await resp.json();
  } catch (e) {
    return { ok: false, error: "Ошибка соединения с сервером" };
  }
}

function renderProfileScreen() {
  if (!META || !META.profile) {
    const body = $("profile-tab-body");
    if (body) body.innerHTML = `<div class="muted">Авторизуйся через Telegram, чтобы сохранять профиль и дерево навыков.</div>`;
    return;
  }
  const p = META.profile;
  const t = META.talents || {};
  const mc = (CONFIG && CONFIG.meta_config) || {};
  const cos = mc.cosmetics || {};
  const selFrame = (cos.frames || []).find((f) => f.id === (p.selected_cosmetics && p.selected_cosmetics.frames)) || { css_class: "frame-default" };
  const selTitle = (cos.titles || []).find((x) => x.id === (p.selected_cosmetics && p.selected_cosmetics.titles)) || { name: "Новичок Дым'Ок" };
  const xpPct = p.xp_next > 0 ? Math.min(100, Math.round((p.xp / p.xp_next) * 100)) : 100;

  const hdr = $("profile-hero-header");
  if (hdr) {
    hdr.innerHTML = `
      <div class="profile-avatar-frame ${escHtml(selFrame.css_class || "frame-default")}">
        <img src="/game/assets/chars/tanya.jpg" alt="" />
      </div>
      <div class="profile-head-meta">
        <div class="profile-name-row">
          <strong>${escHtml(PLAYER.display_name || "Игрок")}</strong>
          <span class="meta-chip meta-chip-lv">Ур. ${p.level}</span>
        </div>
        <div class="profile-title-txt">${escHtml(selTitle.name)} · ID: <code>${p.user_id}</code>
          <button id="btn-copy-uid" class="btn-small">Копир.</button>
        </div>
        <div class="menu-xp-wrap profile-xp-bar"><div class="menu-xp-fill" style="width:${xpPct}%"></div><span>${p.xp_next > 0 ? `${p.xp} / ${p.xp_next} XP` : "MAX LEVEL"}</span></div>
        <div class="profile-res-row">
          <span class="meta-chip meta-chip-tug">${p.tugriki} Тугриков</span>
          <span class="meta-chip meta-chip-sp">SP: ${t.skill_points_avail || 0}/${t.skill_points_total || 0}</span>
          <span class="meta-chip meta-chip-ap">AP: ${t.ascendancy_points_avail || 0}/${t.ascendancy_points_total || 0}</span>
        </div>
      </div>
    `;
    const cpBtn = $("btn-copy-uid");
    if (cpBtn) {
      cpBtn.onclick = () => {
        sfx("click");
        if (navigator.clipboard) navigator.clipboard.writeText(String(p.user_id)).catch(() => {});
        cpBtn.textContent = "Скопир.!";
      };
    }
  }

  document.querySelectorAll("#profile-tabs .db-filter-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.ptab === profileTab);
    b.onclick = () => {
      sfx("click");
      profileTab = b.dataset.ptab || "stats";
      renderProfileScreen();
    };
  });

  const body = $("profile-tab-body");
  if (!body) return;
  if (profileTab === "stats") renderProfileStats(body, p, t);
  else if (profileTab === "tree") renderProfileTree(body, p, t, mc);
  else if (profileTab === "asc") renderProfileAscendancies(body, p, t, mc);
  else if (profileTab === "wardrobe") renderProfileWardrobe(body, p, mc);
}

const STAT_LABELS = {
  max_hp: "Макс. HP",
  start_block: "Старт. щит",
  start_energy: "Старт. ОД",
  dmg_pct: "Урон %",
  crit_chance: "Шанс крита",
  crit_mult: "Множ. крита",
  heal_pct: "Лечение %",
  poison_bonus: "Бонус яда",
  summon_atk: "АТК суммонов",
  summon_hp: "HP суммонов",
  tugriki_pct: "Тугрики %",
  xp_pct: "XP %",
  item_choices: "Выбор реликвий",
  every3_energy: "ОД раз в 3 хода",
  cost2_discount: "Скидка карт 2+ ОД",
  poison_instant_tick: "Мгновенный тик яда",
  stunned_bonus_dmg: "Урон по оглушённым",
  crit_heal: "Хил с крита",
};

function renderProfileStats(body, p, t) {
  const st = p.stats || {};
  const cardsOwned = Object.keys(META.cards || {}).length;
  const totalCards = Object.keys((CONFIG && CONFIG.cards) || {}).length;
  const achDone = (META.achievements || []).filter((a) => a.claimed || a.ready).length;
  const achTotal = (META.achievements || []).length;
  body.innerHTML = `
    <div class="stats-grid">
      <div class="stat-box"><span>Всего урона</span><strong>${(st.total_damage || 0).toLocaleString("ru-RU")}</strong></div>
      <div class="stat-box"><span>Побед в Сюжете</span><strong>${st.story_wins || 0}</strong></div>
      <div class="stat-box"><span>Макс. волна Беск.</span><strong>${st.max_endless_wave || 0}</strong></div>
      <div class="stat-box"><span>Открыто карт</span><strong>${cardsOwned} / ${totalCards}</strong></div>
      <div class="stat-box"><span>Открыто Героев</span><strong>${(p.unlocked_heroes || []).length} / 6</strong></div>
      <div class="stat-box"><span>Достижения</span><strong>${achDone} / ${achTotal}</strong></div>
    </div>
    <div class="profile-summary-box">
      <strong>Активные бонусы Дерева и Восхождения:</strong>
      <div class="muted">${Object.keys(t.computed_stats || {}).length ? Object.entries(t.computed_stats).map(([k, v]) => `${STAT_LABELS[k] || k}: ${v}`).join(" · ") : "Пока нет открытых узлов"}</div>
    </div>
  `;
}

function renderProfileTree(body, p, t, mc) {
  const nodes = mc.skill_tree || {};
  const unlocked = new Set(t.unlocked_nodes || ["origin"]);
  const avail = new Set();
  Object.values(nodes).forEach((n) => {
    if (!unlocked.has(n.id) && (n.edges || []).some((e) => unlocked.has(e))) avail.add(n.id);
  });

  const resetTxt = t.reset_cost === 0 ? "СБРОСИТЬ (БЕСПЛАТНО)" : `СБРОСИТЬ (${t.reset_cost} Тугр.)`;
  body.innerHTML = `
    <div class="tree-toolbar">
      <span>Доступно SP: <b>${t.skill_points_avail || 0}</b></span>
      <div class="tree-zoom-btns">
        <button id="btn-tree-zout" class="btn-small">-</button>
        <button id="btn-tree-center" class="btn-small">Центр</button>
        <button id="btn-tree-zin" class="btn-small">+</button>
        <button id="btn-tree-reset" class="btn-small btn-danger-sm">${resetTxt}</button>
      </div>
    </div>
    <div id="tree-viewport" class="tree-viewport">
      <div id="tree-canvas" class="tree-canvas">
        <svg id="tree-edges-svg" class="tree-edges-svg" viewBox="-650 -560 1300 1120"></svg>
        <div id="tree-nodes-layer" class="tree-nodes-layer"></div>
      </div>
    </div>
    <div id="tree-inspector" class="tree-inspector"></div>
  `;

  const svg = $("tree-edges-svg");
  const layer = $("tree-nodes-layer");
  const drawn = new Set();
  Object.values(nodes).forEach((n) => {
    (n.edges || []).forEach((otherId) => {
      const key = n.id < otherId ? `${n.id}|${otherId}` : `${otherId}|${n.id}`;
      if (drawn.has(key) || !nodes[otherId]) return;
      drawn.add(key);
      const o = nodes[otherId];
      const both = unlocked.has(n.id) && unlocked.has(o.id);
      const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
      line.setAttribute("x1", String(n.x));
      line.setAttribute("y1", String(n.y));
      line.setAttribute("x2", String(o.x));
      line.setAttribute("y2", String(o.y));
      line.setAttribute("class", both ? "tree-edge is-active" : "tree-edge");
      svg.appendChild(line);
    });

    const el = document.createElement("button");
    const isUnl = unlocked.has(n.id);
    const isAv = avail.has(n.id);
    el.className = `tree-node branch-${n.branch} tier-${n.tier} ${isUnl ? "is-unlocked" : isAv ? "is-available" : "is-locked"} ${selectedTreeNodeId === n.id ? "is-selected" : ""}`;
    el.style.left = `${n.x + 650}px`;
    el.style.top = `${n.y + 560}px`;
    el.title = n.name;
    el.textContent = n.tier === "keystone" ? "K" : n.tier === "notable" ? "N" : n.tier === "origin" ? "S" : "+";
    el.onclick = (e) => {
      e.stopPropagation();
      sfx("click");
      selectedTreeNodeId = n.id;
      renderTreeInspector(nodes[n.id], isUnl, isAv, t.skill_points_avail || 0);
      layer.querySelectorAll(".tree-node").forEach((x) => x.classList.remove("is-selected"));
      el.classList.add("is-selected");
    };
    layer.appendChild(el);
  });

  const vp = $("tree-viewport");
  const canvas = $("tree-canvas");
  const applyTransform = () => {
    canvas.style.transform = `translate(${treePan.x}px, ${treePan.y}px) scale(${treePan.zoom})`;
  };
  applyTransform();

  vp.onpointerdown = (e) => {
    if (e.target && e.target.classList && e.target.classList.contains("tree-node")) return;
    treePan.dragging = true;
    treePan.sx = e.clientX - treePan.x;
    treePan.sy = e.clientY - treePan.y;
  };
  vp.onpointermove = (e) => {
    if (!treePan.dragging) return;
    treePan.x = e.clientX - treePan.sx;
    treePan.y = e.clientY - treePan.sy;
    applyTransform();
  };
  vp.onpointerup = () => { treePan.dragging = false; };
  vp.onpointerleave = () => { treePan.dragging = false; };

  $("btn-tree-zin").onclick = () => { treePan.zoom = Math.min(1.4, +(treePan.zoom + 0.15).toFixed(2)); applyTransform(); };
  $("btn-tree-zout").onclick = () => { treePan.zoom = Math.max(0.35, +(treePan.zoom - 0.15).toFixed(2)); applyTransform(); };
  $("btn-tree-center").onclick = () => { treePan = { x: 0, y: 0, zoom: 0.72, dragging: false, sx: 0, sy: 0 }; applyTransform(); };
  $("btn-tree-reset").onclick = async () => {
    const res = await metaApiPost("/api/game/meta/talents/reset");
    if (!res.ok) return alert(res.error || "Ошибка сброса");
    META.talents = res.talents;
    META.profile.tugriki = res.tugriki;
    sfx("deal");
    renderProfileScreen();
    renderMenuProfile();
  };

  const selNode = nodes[selectedTreeNodeId] || nodes.origin;
  renderTreeInspector(selNode, unlocked.has(selNode.id), avail.has(selNode.id), t.skill_points_avail || 0);
}

function renderTreeInspector(node, isUnl, isAv, spAvail) {
  const box = $("tree-inspector");
  if (!box || !node) return;
  box.innerHTML = `
    <div class="tree-insp-text">
      <strong>${escHtml(node.name)}</strong>
      <div class="muted">${escHtml(node.desc)}</div>
    </div>
    ${isUnl ? `<span class="meta-chip meta-chip-lv">ОТКРЫТО</span>`
      : isAv && spAvail > 0 ? `<button id="btn-node-unlock" class="btn-play">ОТКРЫТЬ (-1 SP)</button>`
      : `<span class="muted">${isAv ? "Нет SP" : "Нужен сосед"}</span>`}
  `;
  const btn = $("btn-node-unlock");
  if (btn) {
    btn.onclick = async () => {
      const res = await metaApiPost("/api/game/meta/talents/unlock", { node_id: node.id });
      if (!res.ok) return alert(res.error || "Ошибка");
      META.talents = res.talents;
      sfx("ally");
      renderProfileScreen();
      renderMenuProfile();
    };
  }
}

function renderProfileAscendancies(body, p, t, mc) {
  const ascs = mc.ascendancies || {};
  const roster = mc.hero_roster || [];
  const ascMap = t.ascendancy_map || {};
  let html = `<div class="muted asc-intro">Доступно очков Восхождения (AP): <b>${t.ascendancy_points_avail || 0}</b> из <b>${t.ascendancy_points_total || 0}</b> (выдаются за вехи Сюжета, Бесконечного, Архива и Ур. 35).</div>`;

  roster.forEach((hero) => {
    const heroAscs = Object.values(ascs).filter((a) => a.hero_id === hero.id);
    if (!heroAscs.length) return;
    const entry = ascMap[hero.id] || {};
    const chosenAsc = entry.id || "";
    const unlSet = new Set(entry.nodes || []);
    const activeMark = p.active_hero === hero.id ? ` <span class="meta-chip meta-chip-lv">текущий ГГ</span>` : "";
    html += `<div class="asc-hero-group"><h4>${escHtml(hero.name)} · <span class="muted">${escHtml(hero.role)}</span>${activeMark}</h4><div class="asc-pair-grid">`;
    heroAscs.forEach((asc) => {
      const lockedOther = chosenAsc && chosenAsc !== asc.id;
      html += `<div class="asc-card ${chosenAsc === asc.id ? "is-active" : ""}">
        <strong>${escHtml(asc.name)}</strong>
        <div class="muted">${escHtml(asc.subtitle)}</div>
        <div class="asc-nodes-list">`;
      asc.nodes.forEach((n) => {
        const isUnl = unlSet.has(n.id);
        const reqOk = !n.requires.length || n.requires.some((r) => unlSet.has(r));
        const canBuy = !isUnl && !lockedOther && reqOk && (t.ascendancy_points_avail || 0) >= n.cost;
        html += `<div class="asc-node-row ${isUnl ? "is-unlocked" : ""}">
          <div><b>${escHtml(n.name)}</b> (${n.cost} AP)<div class="muted">${escHtml(n.desc)}</div></div>
          ${isUnl ? `<span class="meta-chip meta-chip-lv">ВКЛ</span>` : `<button class="btn-small btn-asc-buy" data-aid="${asc.id}" data-nid="${n.id}" ${canBuy ? "" : "disabled"}>ВЗЯТЬ</button>`}
        </div>`;
      });
      html += `</div></div>`;
    });
    html += `</div></div>`;
  });
  body.innerHTML = html;
  body.querySelectorAll(".btn-asc-buy").forEach((btn) => {
    btn.onclick = async () => {
      const res = await metaApiPost("/api/game/meta/talents/ascendancy", {
        ascendancy_id: btn.dataset.aid,
        node_id: btn.dataset.nid,
      });
      if (!res.ok) return alert(res.error || "Ошибка");
      META.talents = res.talents;
      sfx("ult");
      renderProfileScreen();
    };
  });
}

function renderProfileWardrobe(body, p, mc) {
  const cos = mc.cosmetics || {};
  const owned = new Set(p.owned_cosmetics || []);
  const selected = p.selected_cosmetics || {};
  const slotLabels = { frames: "Рамки профиля", titles: "Титулы", card_backs: "Рубашки карт", vfx: "Эффекты крита" };
  let html = "";
  Object.entries(slotLabels).forEach(([slot, title]) => {
    const items = cos[slot] || [];
    html += `<div class="wardrobe-sec"><h4>${title}</h4><div class="wardrobe-grid">`;
    items.forEach((it) => {
      const isOwned = owned.has(it.id);
      const isSel = selected[slot] === it.id;
      html += `<div class="cosmetic-card ${isSel ? "is-selected" : ""}">
        <strong>${escHtml(it.name)}</strong>
        <div class="muted">${escHtml(it.desc)}</div>
        <button class="btn-small btn-cos-act" data-slot="${slot}" data-cid="${it.id}">
          ${isSel ? "НАДЕТО" : isOwned ? "НАДЕТЬ" : `КУПИТЬ (${it.price})`}
        </button>
      </div>`;
    });
    html += `</div></div>`;
  });
  body.innerHTML = html;
  body.querySelectorAll(".btn-cos-act").forEach((btn) => {
    btn.onclick = async () => {
      const res = await metaApiPost("/api/game/meta/cosmetic", { slot: btn.dataset.slot, cosmetic_id: btn.dataset.cid });
      if (!res.ok) return alert(res.error || "Не хватает Тугриков");
      META.profile = res.profile;
      sfx("cardSelect");
      renderProfileScreen();
      renderMenuProfile();
    };
  });
}
