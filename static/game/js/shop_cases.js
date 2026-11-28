// Module: shop_cases.js — Clash Royale Daily Showcase, Genshin Impact Pity Cases, Hero Unlocks & Achievements

let shopTab = "daily";
let achFilter = "all";

function renderShopScreen() {
  const pill = $("shop-tugriki-pill");
  if (!META || !META.profile) {
    const body = $("shop-tab-body");
    if (body) body.innerHTML = `<div class="muted">Авторизуйся через Telegram, чтобы открывать кейсы и покупать карты.</div>`;
    return;
  }
  if (pill) pill.textContent = `${META.profile.tugriki} Тугр.`;
  document.querySelectorAll("#shop-tabs .db-filter-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.stab === shopTab);
    b.onclick = () => {
      sfx("click");
      shopTab = b.dataset.stab || "daily";
      renderShopScreen();
    };
  });

  const body = $("shop-tab-body");
  if (!body) return;
  const mc = (CONFIG && CONFIG.meta_config) || {};
  if (shopTab === "daily") renderDailyShowcase(body);
  else if (shopTab === "cases") renderCasesTab(body, mc);
  else if (shopTab === "heroes") renderHeroesShopTab(body, mc);
}

function renderDailyShowcase(body) {
  const shop = META.daily_shop || { slots: [], reroll_cost: 50 };
  const owned = META.cards || {};
  let html = `
    <div class="shop-top-row">
      <div class="muted">Ежедневная витрина · Обновляется в 00:00 МСК</div>
      <button id="btn-daily-reroll" class="btn-small">ОБНОВИТЬ (${shop.reroll_cost} Тугр.)</button>
    </div>
    <div class="daily-grid">
  `;
  (shop.slots || []).forEach((sl) => {
    const card = (CONFIG && CONFIG.cards && CONFIG.cards[sl.card_id]) || { name: sl.card_id, art: "" };
    const curLv = owned[sl.card_id] || 0;
    html += `<div class="daily-slot-card rarity-${sl.rarity} ${sl.bought ? "is-bought" : ""}">
      ${sl.discount_pct ? `<span class="discount-badge">-${sl.discount_pct}%</span>` : ""}
      <img src="${escHtml(card.art || "/game/assets/card_back.jpg")}" alt="" />
      <strong class="daily-card-name">${escHtml(card.name)}</strong>
      <div class="muted">${sl.rarity.toUpperCase()} · ${curLv > 0 ? `Ур. ${curLv} → ${Math.min(10, curLv + 1)}` : "НОВАЯ (Ур. 1)"}</div>
      <button class="btn-play btn-daily-buy" data-slot="${sl.slot}" ${sl.bought ? "disabled" : ""}>
        ${sl.bought ? "КУПЛЕНО" : `${sl.price} ТУГР.`}
      </button>
    </div>`;
  });
  html += `</div>`;
  body.innerHTML = html;

  const rerollBtn = $("btn-daily-reroll");
  if (rerollBtn) {
    rerollBtn.onclick = async () => {
      const res = await metaApiPost("/api/game/shop/daily/reroll");
      if (!res.ok) return alert(res.error || "Ошибка");
      META.daily_shop = res.shop;
      META.profile.tugriki = res.tugriki;
      sfx("deal");
      renderShopScreen();
      renderMenuProfile();
    };
  }
  body.querySelectorAll(".btn-daily-buy").forEach((btn) => {
    btn.onclick = async () => {
      const res = await metaApiPost("/api/game/shop/daily/buy", { slot: Number(btn.dataset.slot) });
      if (!res.ok) return alert(res.error || "Ошибка покупки");
      META.daily_shop = res.shop;
      META.cards = res.cards;
      META.profile.tugriki = res.tugriki;
      sfx("heal");
      renderShopScreen();
      renderMenuProfile();
    };
  });
}

function renderCasesTab(body, mc) {
  const banners = Object.values(mc.case_banners || {});
  const pity = META.pity || {};
  const freeStd = (META.profile.stats && META.profile.stats.free_standard_cases) || 0;
  let html = `<div class="cases-list">`;
  banners.forEach((b) => {
    const p = pity[b.id] || { pulls_since_leg: 0, leg_hard_pity: b.leg_hard_pity };
    const pct = Math.min(100, Math.round((p.pulls_since_leg / p.leg_hard_pity) * 100));
    const useFree = b.id === "standard" && freeStd > 0;
    html += `<div class="case-banner-card" style="border-color:${b.accent}">
      <div class="case-head">
        <div>
          <strong>${escHtml(b.name)}</strong>
          <div class="muted">${escHtml(b.subtitle)}</div>
        </div>
        <button class="btn-primary btn-open-case" data-bid="${b.id}">
          ${useFree ? `БЕСПЛАТНО (${freeStd})` : `ОТКРЫТЬ · ${b.price} ТУГР.`}
        </button>
      </div>
      <p class="muted">${escHtml(b.desc)}</p>
      <div class="pity-bar-wrap">
        <div class="pity-bar-fill" style="width:${pct}%;background:${b.accent}"></div>
        <span>Гарант Леги: ${p.pulls_since_leg} / ${p.leg_hard_pity}</span>
      </div>
    </div>`;
  });
  html += `</div>`;
  body.innerHTML = html;

  body.querySelectorAll(".btn-open-case").forEach((btn) => {
    btn.onclick = async () => {
      btn.disabled = true;
      const res = await metaApiPost("/api/game/shop/case/open", { banner_id: btn.dataset.bid });
      btn.disabled = false;
      if (!res.ok) return alert(res.error || "Не хватает Тугриков");
      META.pity = res.pity;
      META.cards = res.cards;
      META.profile.tugriki = res.tugriki;
      if (META.profile.stats) META.profile.stats.free_standard_cases = res.free_standard_cases;
      renderShopScreen();
      renderMenuProfile();
      playGenshinCaseAnimation(res);
    };
  });
}

function playGenshinCaseAnimation(res) {
  const modal = $("case-open-modal");
  const cometStage = $("case-comet-stage");
  const cardsStage = $("case-cards-stage");
  const beam = $("case-comet-beam");
  const star = $("case-comet-star");
  const revAllBtn = $("btn-case-reveal-all");
  const closeBtn = $("btn-case-close");
  if (!modal) return;

  const high = res.highest_rarity || "common";
  modal.className = `modal rarity-glow-${high}`;
  cometStage.classList.remove("hidden");
  cometStage.classList.toggle("case-legendary", high === "legendary");
  cometStage.classList.toggle("case-epic", high === "epic");
  cardsStage.classList.add("hidden");
  cardsStage.innerHTML = "";
  revAllBtn.classList.add("hidden");
  closeBtn.classList.add("hidden");
  beam.className = `case-comet-beam beam-${high}`;
  star.className = `case-comet-star star-${high}`;
  sfx(high === "legendary" ? "ult" : high === "epic" ? "allyUlt" : "deal");
  if (high === "legendary") {
    shakeApp();
    haptic("heavy");
    spawnParticles(cometStage, 12, "px-spark", { color: "#ffd24d", spread: true, dist: 70, dur: 900 });
  } else if (high === "epic") {
    haptic("light");
  }

  setTimeout(() => {
    cometStage.classList.add("hidden");
    cardsStage.classList.remove("hidden");
    revAllBtn.classList.remove("hidden");

    (res.rewards || []).forEach((rw, idx) => {
      const card = (CONFIG && CONFIG.cards && CONFIG.cards[rw.card_id]) || {};
      const slot = document.createElement("div");
      slot.className = `case-flip-card rarity-${rw.rarity}`;
      slot.style.animationDelay = `${idx * 60}ms`;
      const stampTxt = rw.status === "new" ? "НОВАЯ!" : rw.status === "upgrade" ? `+1 УР. (Ур.${rw.level})` : `MAX +${rw.tugriki} Т.`;
      slot.innerHTML = `
        <div class="case-flip-back"><span>?</span><small>${rw.rarity.toUpperCase()}</small></div>
        <div class="case-flip-front hidden">
          <img src="${escHtml(card.art || "/game/assets/card_back.jpg")}" alt="" />
          <strong>${escHtml(rw.name)}</strong>
          <span class="case-stamp stamp-${rw.status}">${stampTxt}</span>
        </div>
      `;
      const revealOne = () => {
        if (slot.classList.contains("is-revealed")) return;
        slot.classList.add("is-revealed");
        slot.querySelector(".case-flip-back").classList.add("hidden");
        slot.querySelector(".case-flip-front").classList.remove("hidden");
        triggerAnim(slot, "case-reveal-pop");
        if (rw.rarity === "legendary") {
          sfx("win");
          haptic("success");
          shakeApp();
          spawnParticles(cardsStage, 10, "px-spark", { color: "#ffd24d", spread: true, dist: 54, dur: 700 });
        } else {
          sfx("cardSelect");
        }
        if (cardsStage.querySelectorAll(".is-revealed").length === (res.rewards || []).length) {
          revAllBtn.classList.add("hidden");
          closeBtn.classList.remove("hidden");
        }
      };
      slot.onclick = revealOne;
      cardsStage.appendChild(slot);
    });

    revAllBtn.onclick = () => {
      sfx("revealAll");
      cardsStage.querySelectorAll(".case-flip-card").forEach((c) => c.click());
    };
  }, 900);

  closeBtn.onclick = () => {
    modal.classList.add("hidden");
    sfx("click");
  };
}

function renderHeroesShopTab(body, mc) {
  const roster = mc.hero_roster || [];
  const unlocked = new Set(META.profile.unlocked_heroes || ["tanya"]);
  let html = `<div class="heroes-shop-grid">`;
  roster.forEach((h) => {
    const isUnl = unlocked.has(h.id);
    html += `<div class="hero-shop-card ${isUnl ? "is-unlocked" : ""}">
      <img src="${escHtml(h.avatar)}" alt="" />
      <div>
        <strong>${escHtml(h.name)}</strong>
        <div class="muted">${escHtml(h.role)}</div>
      </div>
      ${isUnl ? `<span class="meta-chip meta-chip-lv">ОТКРЫТ</span>`
        : `<button class="btn-play btn-buy-hero" data-hid="${h.id}">ОТКРЫТЬ · ${h.price} ТУГР.</button>`}
    </div>`;
  });
  html += `</div>`;
  body.innerHTML = html;
  body.querySelectorAll(".btn-buy-hero").forEach((btn) => {
    btn.onclick = async () => {
      const res = await metaApiPost("/api/game/meta/hero/unlock", { hero_id: btn.dataset.hid });
      if (!res.ok) return alert(res.error || "Не хватает Тугриков");
      META.profile = res.profile;
      sfx("win");
      renderShopScreen();
      renderMenuProfile();
    };
  });
}

function renderAchievementsScreen() {
  const list = $("ach-list");
  if (!list) return;
  if (!META || !META.achievements) {
    list.innerHTML = `<div class="muted">Авторизуйся через Telegram, чтобы отслеживать достижения.</div>`;
    return;
  }
  document.querySelectorAll("#ach-tabs .db-filter-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.atab === achFilter);
    b.onclick = () => {
      sfx("click");
      achFilter = b.dataset.atab || "all";
      renderAchievementsScreen();
    };
  });
  const items = META.achievements.filter((a) => achFilter === "all" || a.cat === achFilter);
  list.innerHTML = items.map((a) => {
    const pct = Math.min(100, Math.round((a.progress / a.target) * 100));
    const rew = [`+${a.reward_tugriki} Тугр.`];
    if (a.reward_cases) rew.push(`+${a.reward_cases} Кейс`);
    if (a.reward_cosmetic) rew.push(`Косметика`);
    return `<div class="ach-card ${a.claimed ? "is-claimed" : a.ready ? "is-ready" : ""}">
      <div class="ach-head">
        <strong><img class="px-ico ach-icon" src="${escHtml(a.icon || "/game/assets/icons/icon_trophy.png")}" alt="" /> ${escHtml(a.name)}</strong>
        <span class="muted">${rew.join(" · ")}</span>
      </div>
      <div class="muted">${escHtml(a.desc)}</div>
      <div class="ach-foot">
        <div class="pity-bar-wrap"><div class="pity-bar-fill" style="width:${pct}%"></div><span>${a.progress} / ${a.target}</span></div>
        ${a.claimed ? `<span class="meta-chip">ПОЛУЧЕНО</span>`
          : a.ready ? `<button class="btn-play btn-claim-ach" data-aid="${a.id}">ЗАБРАТЬ</button>`
          : `<span class="muted">В процессе</span>`}
      </div>
    </div>`;
  }).join("");

  list.querySelectorAll(".btn-claim-ach").forEach((btn) => {
    btn.onclick = async () => {
      const res = await metaApiPost("/api/game/meta/achievements/claim", { achievement_id: btn.dataset.aid });
      if (!res.ok) return alert(res.error || "Ошибка");
      const claimed = (META.achievements || []).find((x) => x.id === btn.dataset.aid);
      META.profile = res.profile;
      META.achievements = res.achievements;
      sfx("achvFanfare");
      showToast(claimed ? `${claimed.name} — ЗАБРАНО!` : "ДОСТИЖЕНИЕ ПОЛУЧЕНО!", "stamp");
      renderAchievementsScreen();
      renderMenuProfile();
    };
  });
}
