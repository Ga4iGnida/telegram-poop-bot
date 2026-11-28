// Module: tutorial_hub.js
// Единый обучающий хаб: все системы игры в одном экране.

// shortcut: progress is device-wide, not per Telegram account; scope by PLAYER.user_id if needed.
const TUT_HUB_KEY = "tanya_tut_hub_v1";

const TUT_HUB_MODULES = [
  {
    id: "basics",
    cat: "basics",
    icon: "home",
    tag: "СТАРТ",
    title: "Первые шаги",
    desc: "Как устроен забег: энергия, карты, ярость и награды.",
    featured: true,
    intro: "Один забег — это путь от первого этапа до босса. Ты выбираешь карты, копишь ярость и решаешь, когда жать ульту.",
    sections: [
      { title: "Цель", text: "Дойди до конца сюжета или продержись как можно дольше в бесконечности. Смерть отправляет в меню, но прогресс профиля и награды остаются." },
      { title: "Ресурсы", bullets: [
        "Энергия: 3 очка каждый ход. Карты стоят энергию.",
        "Карты: 4 карты в руке. Разыгрывай атаки, защиту и тактики.",
        "Ярость: копится от действий. На 100% открывается ульта.",
        "HP: если упадёт до 0 — забег окончен."
      ] },
      { title: "Награды", text: "За этапы дают Тугрики, XP и карты. Первое прохождение этапа 8 приносит +600 Тугриков. Акт II даёт +2 AP." }
    ],
    tip: "Не трать всю энергию на атаку: блок и контроль часто важнее.",
    actions: [{ label: "В ТРЕНИРОВОЧНЫЙ БОЙ", action: "training" }]
  },
  {
    id: "battle",
    cat: "battle",
    icon: "sword",
    tag: "ПРАКТИКА",
    title: "Тренировочный бой",
    desc: "3 энергии, 4 карты, интент босса и ульта на 100% ярости.",
    featured: true,
    intro: "Бой пошаговый. Сначала ты, потом враг. Смотри на интент босса — он показывает, что будет дальше.",
    sections: [
      { title: "Ход", bullets: [
        "3 энергии на ход, 4 карты в руке.",
        "Атаки бьют, защита даёт блок, тактики меняют правила.",
        "Блок сгорает в начале твоего следующего хода.",
        "Интент босса виден заранее: атака, защита или дебафф."
      ] },
      { title: "Ярость и ульта", text: "Ярость растёт от сыгранных карт. На 100% жми ульту — это бесплатный мощный ход." },
      { title: "Союзники", text: "Лиза и Рита действуют бесплатно, но у них есть КД. Каждое использование приближает ульту; ульта открывается на 5 уровне." }
    ],
    tip: "Если союзник на КД и ульта ещё не открыта, кнопка будет серой. Это нормально.",
    actions: [{ label: "НАЧАТЬ ТРЕНИРОВКУ", action: "training" }]
  },
  {
    id: "synergies",
    cat: "battle",
    icon: "bonuses",
    tag: "20 ПАР",
    title: "Синергии карт",
    desc: "20 пар карт, которые срабатывают при игре подряд.",
    featured: true,
    intro: "Синергия срабатывает, когда ты играешь карты пары друг за другом. Бонус пассивный или усиливает следующие действия.",
    sections: [
      { title: "Как это работает", bullets: [
        "Обе карты должны быть в колоде.",
        "Сыграй одну, затем сразу вторую — пара активируется.",
        "Бонус зависит от пары: урон, яд, блок, энергия или лечение."
      ] }
    ],
    tip: "Собирай колоду вокруг двух-трёх пар, а не пытайся впихнуть все 20.",
    custom: "synergies",
    actions: [{ label: "ОТКРЫТЬ КОЛОДУ", action: "deck" }]
  },
  {
    id: "deck",
    cat: "battle",
    icon: "shield",
    tag: "10 + 1",
    title: "Колода",
    desc: "10 обычных карт + 1 легендарная. 60 карт и 5 пресетов.",
    intro: "Колода собирается из 10 обычных карт и 1 легендарной. Всего 60 карт, 5 пресетов.",
    sections: [
      { title: "Правила", bullets: [
        "10 обычных карт и 1 легендарная.",
        "Итого 60 карт в колоде.",
        "Уровни карт 1–10: чем выше уровень, тем сильнее эффект.",
        "5 пресетов для быстрых сборок."
      ] },
      { title: "Как собрать", text: "Открой колоду из меню, выбери карты и сохрани пресет. Легендарная карта одна — выбирай под свой план." }
    ],
    tip: "Синергии работают, когда карты пары сыграны подряд. Собирай колоду под свой план.",
    actions: [{ label: "ОТКРЫТЬ КОЛОДУ", action: "deck" }]
  },
  {
    id: "story",
    cat: "content",
    icon: "home",
    tag: "12 ЭТАПОВ",
    title: "Сюжет",
    desc: "12 этапов, развилки A/B/C и боссы. Акт I и Акт II.",
    intro: "12 этапов. На каждом — 2 крипа, развилка A/B/C и босс.",
    sections: [
      { title: "Структура", bullets: [
        "Акт I: этапы 1–8. Знакомство с механиками.",
        "Акт II: этапы 9–12. Сложнее, +2 AP.",
        "После крипов выбираешь развилку: A, B или C.",
        "Босс этапа ждёт в конце."
      ] },
      { title: "Награды", text: "За первое прохождение этапа 8 дают +600 Тугриков. За этапы — карты, XP и Тугрики." }
    ],
    tip: "Развилки меняют награды и врагов. Не бойся экспериментировать.",
    actions: [{ label: "ОТКРЫТЬ ХРОНИКУ", action: "story" }]
  },
  {
    id: "endless",
    cat: "content",
    icon: "rage",
    tag: "ВОЛНЫ",
    title: "Бесконечность",
    desc: "Цикл из 5 узлов, жетоны, ветки и сундук босса.",
    intro: "Бесконечный режим: цикл из 5 узлов, каждый забег уникален.",
    sections: [
      { title: "Узлы", bullets: [
        "Волна — обычный бой.",
        "Элита — сильный враг, больше награда.",
        "Торговец — покупка карт и предметов.",
        "Лагерь — лечение и улучшения.",
        "Событие — риск и награда."
      ] },
      { title: "Прогресс", text: "За волны дают жетоны. AP бесконечность не платит — AP даёт только сюжетка. На финале ждёт сундук босса." }
    ],
    tip: "Не гонись за каждой волной. Иногда лагерь важнее лишнего боя.",
    actions: [{ label: "В БЕСКОНЕЧНОСТЬ", action: "endless" }]
  },
  {
    id: "events",
    cat: "content",
    icon: "crown",
    tag: "РЕЙД",
    title: "События и рейды",
    desc: "Мировой рейд Сони и соло-архив Владососа. Награды и косметика.",
    intro: "Два больших события: мировой рейд Сони Сифилисной и соло-архив Владососа.",
    sections: [
      { title: "Рейд Сони", bullets: [
        "5 фаз, кенты, рулетка и предметы.",
        "Топ-1 получает косметику, топ-3 — тоже.",
        "Урон учитывается с дневным капом (UTC+7)."
      ] },
      { title: "Архив Владососа", bullets: [
        "Соло-испытание: 1800 HP, 5 кентов, чекпоинты.",
        "За полное прохождение — 700 Тугриков."
      ] },
      { title: "Как попасть", text: "Открой «События» в меню. Рейд доступен, когда активен ивент." }
    ],
    tip: "В рейде важен не только урон, но и вклад: предметы и поддержка тоже считаются.",
    actions: [{ label: "ОТКРЫТЬ СОБЫТИЯ", action: "events" }]
  },
  {
    id: "ascension",
    cat: "progress",
    icon: "trophy",
    tag: "AP 0–12",
    title: "Восхождение",
    desc: "AP за сложность сюжетки, потолок 12 и прогресс ступеней.",
    intro: "AP (очки Восхождения) — валюта узлов Восхождения в профиле. Зарабатываются только сюжеткой.",
    sections: [
      { title: "Как дают AP", bullets: [
        "Полностью пройди сюжетку (все 12 этапов) — +2 AP за ступень.",
        "Ступень должна быть выше твоей лучшей: сначала Обычный, потом +1, +2 и так далее.",
        "Перепроход нижних ступеней AP не даёт.",
        "Платят ступени Обычный…+5. Ступени +6…+10 дают только прогресс и славу."
      ] },
      { title: "Потолок", text: "Максимум 12 AP. Больше — только прямой админ-выдачей. Бесконечный режим AP больше не платит." },
      { title: "Ступени сложности", text: "Враги усиливаются линейно: +30 п. п. к статам за ступень (100% → 130% → … → 400% на +10). Модификаторы ступеней накапливаются: на +3 работают моды +1, +2 и +3." },
      { title: "Рейтинг", text: "Очки сюжетного рейтинга умножаются на (1 + 0,3 × ступень): на +10 это ×4. В таблице видно, на какой сложности сыгран забег." },
      { title: "ДоТы (Яд / Ожог / Мороз / Молния)", bullets: [
        "Яд: тикает сквозь щит и броню, стаки сгорают вдвое за тик.",
        "Ожог: не стакается — берётся большее значение, выжигает щит цели.",
        "Мороз: враг лечится на 50% меньше и бьёт на 25% слабее.",
        "Молния: мгновенно бьёт врага и его суммонов, пробивает щит, не снимая его."
      ] }
    ],
    tip: "Не гонись сразу на +10: каждая новая ступень — это +2 AP, а не рекорд.",
    custom: "ascension",
    actions: [{ label: "ОТКРЫТЬ ПРОФИЛЬ", action: "profile" }]
  },
  {
    id: "shop",
    cat: "content",
    icon: "crown",
    tag: "КЕЙСЫ",
    title: "Магазин и кейсы",
    desc: "3 кейса, pity, ежедневный магазин и разблокировка героев.",
    intro: "Кейсы, ежедневный магазин и разблокировка героев.",
    sections: [
      { title: "Кейсы", bullets: [
        "3 кейса: 120 / 240 / 360 Тугриков.",
        "Pity-система гарантирует награду за серию открытий.",
        "Внутри — карты, косметика и дубликаты."
      ] },
      { title: "Ежедневный магазин", text: "Обновляется каждый день. Можно докупать и роллить ассортимент." },
      { title: "Герои", text: "Разблокировка героя стоит 1200 Тугриков." }
    ],
    tip: "Сначала проверь ежедневный магазин — там может быть нужная карта дешевле.",
    actions: [{ label: "В МАГАЗИН", action: "shop" }]
  },
  {
    id: "profile",
    cat: "progress",
    icon: "energy",
    tag: "XP 1–60",
    title: "Профиль и древо",
    desc: "XP 1–60, скиллы, 16 узлов восхождения и SP/AP.",
    intro: "Профиль — это твой долгосрочный прогресс.",
    sections: [
      { title: "Уровень", text: "XP 1–60. Уровни открывают награды и возможности." },
      { title: "Древо навыков", text: "Трать SP на пассивные бонусы." },
      { title: "Восхождения", text: "16 узлов, меняют стиль героя. Стоят AP." },
      { title: "Сброс", text: "Сброс стоит 100 × 2^n Тугриков. Чем чаще сбрасываешь, тем дороже." }
    ],
    tip: "Не спеши сбрасывать древо: сначала попробуй текущий билд в бою.",
    actions: [{ label: "ОТКРЫТЬ ПРОФИЛЬ", action: "profile" }]
  },
  {
    id: "achievements",
    cat: "progress",
    icon: "trophy",
    tag: "ТОП",
    title: "Достижения и рейтинг",
    desc: "Награды за подвиги и таблицы лидеров.",
    intro: "Достижения дают награды за конкретные подвиги, а рейтинг показывает лучших.",
    sections: [
      { title: "Достижения", text: "Список задач с наградами. Прогресс сохраняется." },
      { title: "Рейтинг", text: "Таблицы лидеров по сюжету, бесконечности и рейду." }
    ],
    tip: "Заглядывай в достижения после каждого забега — там могут быть незабранные награды.",
    actions: [
      { label: "ДОСТИЖЕНИЯ", action: "achievements" },
      { label: "РЕЙТИНГ", action: "leaderboard" }
    ]
  },
  {
    id: "allies",
    cat: "progress",
    icon: "shield",
    tag: "6 ГЕРОЕВ",
    title: "Союзники",
    desc: "6 героев: уровни 1–10, скиллы на 2/3/4/5 и ульта на 5.",
    intro: "В бою тебе помогают союзники. Базовые — Лиза и Рита; всего в ростере 6 героев.",
    sections: [
      { title: "Уровни", text: "Уровни 1–10. Скиллы открываются на 2, 3, 4 и 5 уровнях. XP получают только 2 выбранных союзника." },
      { title: "Ульта", text: "Каждое использование союзника приближает ульту. На 5 уровне ульта открывается." },
      { title: "КД", text: "Пока союзник на кулдауне, кнопка серая. Если ульта ещё не открыта, кнопка тоже будет серой." }
    ],
    tip: "Прокачивай союзников: на 5 уровне они становятся заметно сильнее.",
    actions: [{ label: "В ТРЕНИРОВОЧНЫЙ БОЙ", action: "training" }]
  },
  {
    id: "cosmetics",
    cat: "progress",
    icon: "music",
    tag: "VHS",
    title: "Косметика",
    desc: "Скины, рамки и стикеры из кейсов и событий.",
    intro: "Косметика меняет внешний вид, но не влияет на баланс.",
    sections: [
      { title: "Откуда", bullets: [
        "Кейсы в магазине.",
        "Награды событий и рейдов.",
        "Достижения и сезонные акции."
      ] },
      { title: "Где надеть", text: "Профиль → Гардероб. Там же можно посмотреть коллекцию." }
    ],
    tip: "Косметика не даёт силы. Собирай то, что нравится.",
    actions: [{ label: "ПРОФИЛЬ → ГАРДЕРОБ", action: "wardrobe" }]
  }
];

const TUT_HUB_BONUS_LABELS = {
  dmg_mult: "урон",
  vuln: "уязвимость",
  pierce: "пробой",
  poison: "яд",
  detonate_dots: "взрыв DoT",
  energy: "энергия",
  ally_cd_reduce: "КД союзников",
  shield_steal: "кража щита",
  summon_attack: "атака призыва",
  summon_buff: "бафф призыва",
  stun: "стан",
  block: "блок",
  atk_strip: "снятие атаки",
  heal: "лечение",
  draw: "карты",
  tick_dots: "тик DoT",
  rage: "ярость",
  cd_reduce_all: "КД карт"
};

const TUT_HUB_ACTIONS = {
  training: () => {
    if (typeof applyHardmodeToConfig === "function") applyHardmodeToConfig(0);
    if (typeof startNewRun === "function") startNewRun(true);
  },
  deck: () => {
    const btn = $("btn-deckbuilder");
    if (btn) btn.click();
    else if (typeof renderDeckBuilder === "function") { renderDeckBuilder(); showScreen("deckbuilder"); }
  },
  story: () => {
    const btn = $("btn-start-run");
    if (btn) btn.click();
    else if (typeof renderStoryChronicle === "function") { renderStoryChronicle(); showScreen("story"); }
  },
  endless: () => {
    // Бесконечность не хардмод: сбрасываем ступень, чтобы не тащить баффы сюжета.
    if (typeof applyHardmodeToConfig === "function") applyHardmodeToConfig(0);
    const btn = $("btn-endless");
    if (btn) btn.click();
    else if (typeof startNewRun === "function") startNewRun(false, "endless");
  },
  events: () => { if (typeof showEventsHub === "function") showEventsHub(); },
  shop: () => {
    const btn = $("btn-shop");
    if (btn) btn.click();
    else if (typeof renderShopScreen === "function") { renderShopScreen(); showScreen("shop"); }
  },
  profile: () => {
    const btn = $("btn-profile");
    if (btn) btn.click();
    else if (typeof renderProfileScreen === "function") { renderProfileScreen(); showScreen("profile"); }
  },
  achievements: () => {
    const btn = $("btn-achievements");
    if (btn) btn.click();
    else if (typeof renderAchievementsScreen === "function") { renderAchievementsScreen(); showScreen("achievements"); }
  },
  leaderboard: () => {
    const btn = $("btn-leaderboard");
    if (btn) btn.click();
  },
  wardrobe: () => {
    const profileBtn = $("btn-profile");
    if (profileBtn) profileBtn.click();
    else if (typeof renderProfileScreen === "function") { renderProfileScreen(); showScreen("profile"); }
    const tab = document.querySelector('#profile-tabs [data-ptab="wardrobe"]');
    if (tab) tab.click();
  }
};

let tutHubFilter = "all";

function getTutHubSeen() {
  try {
    const raw = localStorage.getItem(TUT_HUB_KEY);
    const arr = raw ? JSON.parse(raw) : [];
    return Array.isArray(arr) ? arr.filter((id) => typeof id === "string") : [];
  } catch (_) {
    return [];
  }
}

function saveTutHubSeen(ids) {
  try {
    localStorage.setItem(TUT_HUB_KEY, JSON.stringify(ids));
  } catch (_) {}
}

function markTutHubSeen(id) {
  if (!id) return;
  const seen = getTutHubSeen();
  if (!seen.includes(id)) {
    seen.push(id);
    saveTutHubSeen(seen);
  }
}

function tutHubCardHtml(mod, seen) {
  const icon = ico(mod.icon, mod.featured ? "px-ico-lg" : "px-ico-md");
  return `<button class="tut-hub-card cat-${mod.cat}${mod.featured ? " is-featured" : ""}${seen ? " is-seen" : ""}" data-tut-module="${mod.id}" type="button">
    <span class="tut-hub-card-top">
      <span class="tut-hub-card-ico">${icon}</span>
      <span class="tut-hub-card-tag">${escHtml(mod.tag)}</span>
    </span>
    <span class="tut-hub-card-title">${escHtml(mod.title)}</span>
    <span class="tut-hub-card-desc">${escHtml(mod.desc)}</span>
    <span class="tut-hub-card-foot"><span>${seen ? "ИЗУЧЕНО" : "ПОДРОБНЕЕ"}</span><span class="tut-hub-card-arrow">→</span></span>
  </button>`;
}

function renderTutorialHub() {
  const grid = $("tut-hub-grid");
  if (!grid) return;
  const seen = getTutHubSeen();
  const seenSet = new Set(seen);
  const modules = tutHubFilter === "all"
    ? TUT_HUB_MODULES
    : TUT_HUB_MODULES.filter((m) => m.cat === tutHubFilter);
  grid.innerHTML = modules.map((m) => tutHubCardHtml(m, seenSet.has(m.id))).join("");

  document.querySelectorAll("#tut-hub-tabs .tut-hub-tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tutCat === tutHubFilter);
  });

  const total = TUT_HUB_MODULES.length;
  const done = TUT_HUB_MODULES.filter((m) => seenSet.has(m.id)).length;
  const pct = total ? Math.round((done / total) * 100) : 0;
  const fill = $("tut-hub-progress-fill");
  if (fill) fill.style.width = `${pct}%`;
  const label = $("tut-hub-progress-label");
  if (label) label.textContent = `${done} / ${total}`;
  const seenCount = $("tut-hub-seen-count");
  if (seenCount) seenCount.textContent = String(done);
  const totalLbl = $("tut-hub-total");
  if (totalLbl) totalLbl.textContent = String(total);
}

function tutHubBonusHtml(bonus) {
  if (!bonus || typeof bonus !== "object") return "";
  const bits = Object.keys(bonus).map((key) => {
    const label = TUT_HUB_BONUS_LABELS[key] || key;
    const value = bonus[key];
    if (typeof value === "number") {
      if (key === "dmg_mult") return `${label} ×${value}`;
      if (key === "stun") return `${label} ${Math.round(value * 100)}%`;
      if (key === "ally_cd_reduce" || key === "cd_reduce_all" || key === "atk_strip") return `${label} −${value}`;
      return `${label} +${value}`;
    }
    if (value === true) return label;
    if (value && typeof value === "object") {
      const atk = value.atk ?? "?";
      const hp = value.hp ?? "?";
      return `${label} +${atk}/${hp}`;
    }
    return label;
  });
  return bits.length ? `<div class="tut-hub-synergy-bonus">${escHtml(bits.join(" · "))}</div>` : "";
}

function renderTutHubSynergyList(query = "") {
  const list = $("tut-hub-synergy-list");
  if (!list) return;
  const pairs = (CONFIG && Array.isArray(CONFIG.synergies)) ? CONFIG.synergies : [];
  const cards = (CONFIG && CONFIG.cards) || {};
  if (!pairs.length) {
    list.innerHTML = `<div class="muted">Синергии не загрузились. Попробуй открыть хаб ещё раз.</div>`;
    return;
  }
  const q = String(query || "").trim().toLowerCase();
  const filtered = pairs.filter((pair) => {
    if (!q) return true;
    const a = cards[pair.a] || {};
    const b = cards[pair.b] || {};
    return [pair.name, pair.desc, a.name, b.name]
      .some((value) => String(value || "").toLowerCase().includes(q));
  });
  if (!filtered.length) {
    list.innerHTML = `<div class="muted">Ничего не найдено. Попробуй другое имя карты.</div>`;
    return;
  }
  list.innerHTML = filtered.map((pair) => {
    const a = cards[pair.a] || {};
    const b = cards[pair.b] || {};
    const aName = a.name || pair.a || "?";
    const bName = b.name || pair.b || "?";
    const aArt = a.art || "/game/assets/card_back.jpg";
    const bArt = b.art || "/game/assets/card_back.jpg";
    return `<div class="tut-hub-synergy">
      <div class="tut-hub-synergy-head">
        <div class="tut-hub-synergy-imgs">
          <img src="${aArt}" alt="${escHtml(aName)}" loading="lazy" />
          <img src="${bArt}" alt="${escHtml(bName)}" loading="lazy" />
        </div>
        <div class="tut-hub-synergy-info">
          <div class="tut-hub-synergy-name">${escHtml(pair.name || "Синергия")}</div>
          <div class="tut-hub-synergy-cards">${escHtml(aName)} + ${escHtml(bName)}</div>
        </div>
      </div>
      <div class="tut-hub-synergy-desc">${escHtml(pair.desc || "")}</div>
      ${tutHubBonusHtml(pair.bonus)}
    </div>`;
  }).join("");
}

function tutHubAscensionHtml() {
  const hm = (CONFIG && CONFIG.hardmode) || {};
  const st = (META && META.profile && META.profile.stats) || {};
  const best = Number.isFinite(Number(st.hardmode_best_tier)) ? Number(st.hardmode_best_tier) : -1;
  const ap = Math.max(0, Number(st.hardmode_ap || 0));
  const cap = (hm.ap && hm.ap.cap) || 12;
  const tiers = (hm.tiers || []).map((t) => {
    const done = t.tier <= best;
    const color = done ? "#7ce38b" : t.tier === best + 1 ? "#c49bff" : "#666";
    return `<span class="rating-chip" style="border-color:${color};color:${color};margin:2px;">${escHtml(t.label)}${done ? " OK" : ""}</span>`;
  }).join("");
  return `<div class="profile-summary-box"><strong>Твой прогресс: AP ${ap}/${cap} · лучшая ступень ${best < 0 ? "—" : escHtml(hardmodeTierLabel(best))}</strong><div style="display:flex;flex-wrap:wrap;margin-top:6px;">${tiers}</div></div>`;
}

function tutHubDetailHtml(mod) {
  const parts = [];
  if (mod.intro) parts.push(`<p class="tut-hub-detail-intro">${escHtml(mod.intro)}</p>`);
  (mod.sections || []).forEach((section) => {
    parts.push(`<div class="tut-hub-detail-section"><h4>${escHtml(section.title)}</h4>`);
    if (section.text) parts.push(`<p>${escHtml(section.text)}</p>`);
    if (section.bullets && section.bullets.length) {
      parts.push(`<ul>${section.bullets.map((item) => `<li>${escHtml(item)}</li>`).join("")}</ul>`);
    }
    parts.push("</div>");
  });
  if (mod.custom === "synergies") {
    parts.push(`<div class="tut-hub-synergy-tools"><input id="tut-hub-synergy-search" class="tut-hub-search" type="text" placeholder="Поиск по карте или синергии..." maxlength="40" /></div>`);
    parts.push(`<div id="tut-hub-synergy-list" class="tut-hub-synergy-list"></div>`);
  }
  if (mod.custom === "ascension") parts.push(tutHubAscensionHtml());
  if (mod.tip) {
    parts.push(`<div class="tut-hub-tip"><span class="tut-hub-tip-ico">${ico("bonuses", "px-ico-sm")}</span><span>${escHtml(mod.tip)}</span></div>`);
  }
  if (mod.actions && mod.actions.length) {
    parts.push(`<div class="tut-hub-actions">${mod.actions.map((action) => `<button class="btn-primary tut-hub-action" data-tut-action="${action.action}" type="button">${escHtml(action.label)}</button>`).join("")}</div>`);
  }
  return parts.join("");
}

function openTutHubModule(id) {
  const mod = TUT_HUB_MODULES.find((item) => item.id === id);
  if (!mod) return;
  window.GameSFX.click();
  markTutHubSeen(id);
  const title = $("tut-hub-modal-title");
  if (title) title.textContent = mod.title;
  const body = $("tut-hub-modal-body");
  if (body) body.innerHTML = tutHubDetailHtml(mod);
  const modal = $("modal-tut-hub");
  if (modal) modal.classList.remove("hidden");
  renderTutorialHub();
  if (mod.custom === "synergies") renderTutHubSynergyList("");
}

function closeTutorialHubDetail() {
  const modal = $("modal-tut-hub");
  if (modal) modal.classList.add("hidden");
}

function openTutorialHub() {
  window.GameSFX.click();
  tutHubFilter = "all";
  renderTutorialHub();
  showScreen("tutorial");
}

window.openTutorialHub = openTutorialHub;

document.querySelectorAll("#tut-hub-tabs .tut-hub-tab").forEach((btn) => {
  btn.onclick = () => {
    window.GameSFX.click();
    tutHubFilter = btn.dataset.tutCat || "all";
    renderTutorialHub();
  };
});

const tutHubGrid = $("tut-hub-grid");
if (tutHubGrid) {
  tutHubGrid.addEventListener("click", (event) => {
    const card = event.target.closest("[data-tut-module]");
    if (!card) return;
    openTutHubModule(card.dataset.tutModule);
  });
}

const tutHubModal = $("modal-tut-hub");
if (tutHubModal) {
  tutHubModal.addEventListener("click", (event) => {
    if (event.target === tutHubModal) closeTutorialHubDetail();
  });
}

if ($("btn-close-tut-hub")) {
  $("btn-close-tut-hub").onclick = () => {
    window.GameSFX.click();
    closeTutorialHubDetail();
  };
}

const tutHubModalBody = $("tut-hub-modal-body");
if (tutHubModalBody) {
  tutHubModalBody.addEventListener("click", (event) => {
    const actionBtn = event.target.closest("[data-tut-action]");
    if (!actionBtn) return;
    const action = actionBtn.dataset.tutAction;
    closeTutorialHubDetail();
    const fn = TUT_HUB_ACTIONS[action];
    if (fn) fn();
  });
  tutHubModalBody.addEventListener("input", (event) => {
    if (event.target && event.target.id === "tut-hub-synergy-search") {
      renderTutHubSynergyList(event.target.value);
    }
  });
}

if ($("btn-tut-hub-reset")) {
  $("btn-tut-hub-reset").onclick = () => {
    window.GameSFX.click();
    if (!window.confirm("Сбросить прогресс обучения?")) return;
    try {
      localStorage.removeItem(TUT_HUB_KEY);
    } catch (_) {}
    renderTutorialHub();
  };
}
