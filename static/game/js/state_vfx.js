// Module: state_vfx.js
const params = new URLSearchParams(window.location.search);
let TOKEN = params.get("token") || "";
let GUEST_MODE = false;

let CONFIG = null;
let META = null;
let PLAYER = { user_id: 0, username: "", display_name: "Гость", authorized: false, stats: null };
let LEADERBOARD = [];
let ENDLESS_LEADERBOARD = [];
let TOTAL_PLAYERS = 0;
let PLAYER_RANK = null;

let state = null;
let selectedHandIdx = null;
let previewingUlt = false;
let dealAnimationNeeded = false;
let storyQueue = null;
let tutActive = false;
let tutStepIdx = 0;
let currentSpotEl = null;

const $ = (id) => document.getElementById(id);

function sfx(name, ...args) {
  if (window.GameSFX && typeof window.GameSFX[name] === "function") {
    return window.GameSFX[name](...args);
  }
  return undefined;
}

const UI_PREFS_KEY = "tanya_ui_prefs_v1";
let uiPrefs = { fontMode: "pixel", fontScalePct: 100, introEnabled: true, handSort: "none" };

function loadUiPrefs() {
  try {
    const raw = window.localStorage && window.localStorage.getItem(UI_PREFS_KEY);
    if (!raw) return;
    const p = JSON.parse(raw);
    if (p.fontMode === "pixel" || p.fontMode === "normal") uiPrefs.fontMode = p.fontMode;
    if (typeof p.fontScalePct === "number") {
      uiPrefs.fontScalePct = Math.max(80, Math.min(135, Math.round(p.fontScalePct)));
    }
    if (typeof p.introEnabled === "boolean") uiPrefs.introEnabled = p.introEnabled;
    if (p.handSort === "none" || p.handSort === "cost_desc" || p.handSort === "cost_asc" || p.handSort === "type") uiPrefs.handSort = p.handSort;
  } catch (_) {}
}

function saveUiPrefs() {
  try {
    if (window.localStorage) window.localStorage.setItem(UI_PREFS_KEY, JSON.stringify(uiPrefs));
  } catch (_) {}
}

function applyUiSettings() {
  const body = document.body;
  const root = document.documentElement;
  if (body && body.classList) {
    body.classList.toggle("font-normal", uiPrefs.fontMode === "normal");
  }
  if (root && root.style && typeof root.style.setProperty === "function") {
    root.style.setProperty("--ui-font-scale", String((uiPrefs.fontScalePct / 100).toFixed(2)));
  }
  syncSettingsUI();
}

function syncSoundButtonIcon() {
  const on = window.GameSFX && typeof window.GameSFX.isEnabled === "function" ? window.GameSFX.isEnabled() : true;
  const btn = $("btn-sound");
  if (btn) btn.innerHTML = ico(on ? "sound" : "sound_off", "px-ico-md", "Звук");
}

function syncSettingsUI() {
  const sfxPct = Math.round((sfx("getSfxVolume") ?? 0.75) * 100);
  const musPct = Math.round((sfx("getMusicVolume") ?? 0.45) * 100);
  if ($("val-sfx-vol")) $("val-sfx-vol").textContent = `${sfxPct}%`;
  if ($("set-sfx-vol")) $("set-sfx-vol").value = String(sfxPct);
  if ($("val-music-vol")) $("val-music-vol").textContent = `${musPct}%`;
  if ($("set-music-vol")) $("set-music-vol").value = String(musPct);

  if ($("val-font-mode")) $("val-font-mode").textContent = uiPrefs.fontMode === "normal" ? "Обычный" : "Пиксельный";
  if ($("btn-font-pixel")) $("btn-font-pixel").classList.toggle("active", uiPrefs.fontMode === "pixel");
  if ($("btn-font-normal")) $("btn-font-normal").classList.toggle("active", uiPrefs.fontMode === "normal");

  if ($("val-intro-mode")) $("val-intro-mode").textContent = uiPrefs.introEnabled ? "Включено" : "Отключено";
  if ($("btn-intro-on")) $("btn-intro-on").classList.toggle("active", !!uiPrefs.introEnabled);
  if ($("btn-intro-off")) $("btn-intro-off").classList.toggle("active", !uiPrefs.introEnabled);

  if ($("val-font-scale")) $("val-font-scale").textContent = `${uiPrefs.fontScalePct}%`;
  if ($("set-font-scale")) $("set-font-scale").value = String(uiPrefs.fontScalePct);

  const presets = $("font-presets");
  if (presets && presets.children) {
    Array.from(presets.children).forEach((el) => {
      if (el.dataset && el.dataset.scale && el.classList) {
        el.classList.toggle("active", Number(el.dataset.scale) === uiPrefs.fontScalePct);
      }
    });
  }
}

function syncScreenInfo() {
  const info = $("settings-screen-info");
  if (!info) return;
  const w = (window && window.innerWidth) || 420;
  const h = (window && window.innerHeight) || 740;
  info.textContent = `Экран ${w}x${h}`;
}

function openSettingsModal() {
  sfx("unlockAudio");
  sfx("click");
  syncSettingsUI();
  syncScreenInfo();
  if ($("modal-settings")) $("modal-settings").classList.remove("hidden");
}
function closeSettingsModal() {
  sfx("click");
  if ($("modal-settings")) $("modal-settings").classList.add("hidden");
  if (tutActive) positionTutorialUI();
}

function setFontMode(mode) {
  uiPrefs.fontMode = mode === "normal" ? "normal" : "pixel";
  saveUiPrefs();
  applyUiSettings();
  sfx("click");
}

function setFontScalePct(pct) {
  uiPrefs.fontScalePct = Math.max(80, Math.min(135, Math.round(Number(pct) || 100)));
  saveUiPrefs();
  applyUiSettings();
  if (tutActive) positionTutorialUI();
}

function setIntroEnabled(enabled) {
  uiPrefs.introEnabled = !!enabled;
  saveUiPrefs();
  syncSettingsUI();
  sfx("click");
}

loadUiPrefs();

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

const INTRO_SUBS = [
  { start: 0.35, end: 4.75, speaker: "", text: "Немировича 147. Старое дерьмо должно было остаться в прошлом…" },
  { start: 5.15, end: 9.70, speaker: "", text: "Но годы контроля, вечных ссор и чипсов в запеканке вернулись." },
  { start: 10.10, end: 14.65, speaker: "", text: "Слежки в телефоне, слухи за спиной, измены и угрозы." },
  { start: 15.05, end: 19.65, speaker: "", danger: "Никита 10/10", text: "Все 8 бывших у подъезда. А за ними — Никита 10/10." },
  { start: 20.05, end: 24.60, speaker: "Лиза:", text: "Ц. Я сверила табличку — плюсов ноль." },
  { start: 25.00, end: 29.55, speaker: "Рита:", text: "Карбонара на плите. Бабушкина бита при мне." },
  { start: 29.95, end: 34.55, speaker: "Таня:", text: "Пора закрыть эту шкалу. Иди в пень. Факт." }
];

function syncIntroVolume() {
  const vid = $("intro-video");
  const muteBtn = $("btn-intro-mute");
  if (!vid) return;
  const enabled = !(window.GameSFX && typeof window.GameSFX.isEnabled === "function") || window.GameSFX.isEnabled();
  const musVol = (window.GameSFX && typeof window.GameSFX.getMusicVolume === "function") ? window.GameSFX.getMusicVolume() : 0.45;
  const targetVol = enabled ? Math.max(0.25, Math.min(1, musVol * 1.45)) : 0;
  try {
    vid.muted = !enabled || targetVol <= 0;
    vid.volume = targetVol;
  } catch (_) {}
  if (muteBtn) {
    muteBtn.textContent = vid.muted ? "ЗВУК: ВЫКЛ" : "ЗВУК: ВКЛ";
  }
}

function updateIntroSubtitles(t) {
  const subBox = $("intro-sub-box");
  const spkEl = $("intro-sub-speaker");
  const txtEl = $("intro-sub-text");
  const titleEl = $("intro-title-card");
  if (!subBox || !txtEl) return;

  if (titleEl) {
    titleEl.classList.toggle("hidden", !(t >= 34.72));
  }

  const active = INTRO_SUBS.find((s) => t >= s.start && t <= s.end);
  if (!active) {
    subBox.classList.add("hidden");
    return;
  }
  if (spkEl) {
    spkEl.textContent = active.speaker || "";
    spkEl.classList.toggle("hidden", !active.speaker);
    spkEl.classList.remove("is-danger");
  }
  if (active.danger && active.text.includes(active.danger)) {
    const parts = active.text.split(active.danger);
    txtEl.innerHTML = `${escHtml(parts[0])}<span class="intro-sub-speaker is-danger">${escHtml(active.danger)}</span>${escHtml(parts[1] || "")}`;
  } else {
    txtEl.textContent = active.text;
  }
  subBox.classList.remove("hidden");
}

function closeIntroVideo() {
  const overlay = $("intro-overlay");
  const vid = $("intro-video");
  const tapGate = $("intro-tap-gate");
  if (vid && typeof vid.pause === "function") {
    try { vid.pause(); } catch (_) {}
  }
  if (tapGate) tapGate.classList.add("hidden");
  if (overlay) overlay.classList.add("hidden");
  sfx("setMutedByVideo", false);
  syncMusicMood("menu");
}

function openIntroVideo() {
  const overlay = $("intro-overlay");
  const vid = $("intro-video");
  const tapGate = $("intro-tap-gate");
  if (!overlay || !vid || typeof vid.play !== "function") {
    return;
  }

  sfx("setMutedByVideo", true);
  overlay.classList.remove("hidden");
  if (tapGate) tapGate.classList.add("hidden");
  if ($("intro-title-card")) $("intro-title-card").classList.add("hidden");
  if ($("intro-sub-box")) $("intro-sub-box").classList.add("hidden");

  try { vid.currentTime = 0; } catch (_) {}
  syncIntroVolume();
  updateIntroSubtitles(0);

  vid.ontimeupdate = () => updateIntroSubtitles(vid.currentTime || 0);
  vid.onended = () => closeIntroVideo();
  vid.onerror = () => closeIntroVideo();

  try {
    const res = vid.play();
    if (res && typeof res.catch === "function") {
      res.catch(() => {
        if (tapGate) tapGate.classList.remove("hidden");
      });
    }
  } catch (_) {
    if (tapGate) tapGate.classList.remove("hidden");
  }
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
  deckbuilder: $("screen-deckbuilder"),
  dossier: $("screen-dossier"),
  leaderboard: $("screen-leaderboard"),
  battle: $("screen-battle"),
  reward: $("screen-reward"),
  end: $("screen-end"),
  profile: $("screen-profile"),
  shop: $("screen-shop"),
  achievements: $("screen-achievements"),
  events: $("screen-events"),
  tutorial: $("screen-tutorial-hub")
};

function syncMusicMood(screenName = null) {
  if (screenName === "battle") {
    if (state && state.mode === "raid") {
      sfx("setMusicMood", state.raid && state.raid.isSolo ? "archive" : "raid");
    } else if (state && state.mode === "endless") {
      sfx("setMusicMood", "endless");
    } else if (state && state.boss && !state.boss.isCreep && state.boss.rating >= 8) {
      sfx("setMusicMood", "boss");
    } else {
      sfx("setMusicMood", "story");
    }
  } else if (screenName === "end") {
    sfx("setMusicMood", state && state.runWon ? "victory" : "defeat");
  } else if (screenName === "story") {
    sfx("setMusicMood", "story");
  } else {
    sfx("setMusicMood", "menu");
  }
}

function showScreen(name) {
  sfx("screenTransition");
  closeTutorial(false);
  closeStoryModal(false);
  if (name !== "battle" && $("modal-fork")) $("modal-fork").classList.add("hidden");
  if (name !== "battle" && name !== "reward") {
    if ($("modal-raid-bonuses")) $("modal-raid-bonuses").classList.add("hidden");
    if (typeof stopRaidFeedPolling === "function") stopRaidFeedPolling();
  }
  if ($("modal-enemy")) $("modal-enemy").classList.add("hidden");
  Object.values(screens).forEach((el) => el.classList.remove("active"));
  if (screens[name]) screens[name].classList.add("active");
  triggerAnim($("app"), "screen-swap");
  syncMusicMood(name);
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

function setCssVar(el, name, val) {
  if (el && el.style && typeof el.style.setProperty === "function") {
    el.style.setProperty(name, val);
  }
}

function flashScreenOverlay(id, ms = 360) {
  const el = $(id);
  if (!el) return;
  el.classList.remove("hidden");
  triggerAnim(el, id);
  clearTimeout(el._hideTimer);
  el._hideTimer = setTimeout(() => el.classList.add("hidden"), ms);
}

function spawnParticles(layer, count, clsName, opts = {}) {
  if (!layer) return;
  for (let i = 0; i < count; i++) {
    const node = document.createElement("span");
    node.className = clsName;
    if (opts.color) setCssVar(node, "--fx-col", opts.color);
    if (opts.spread) {
      const ang = (Math.PI * 2 * i) / count + (Math.random() * 0.45 - 0.22);
      const dist = (opts.dist || 36) + Math.round(Math.random() * 18);
      setCssVar(node, "--dx", `${Math.round(Math.cos(ang) * dist)}px`);
      setCssVar(node, "--dy", `${Math.round(Math.sin(ang) * dist)}px`);
    } else if (opts.rise) {
      node.style.left = `${14 + Math.round(Math.random() * 68)}%`;
      node.style.top = `${35 + Math.round(Math.random() * 45)}%`;
      setCssVar(node, "--dx", `${Math.round(Math.random() * 18 - 9)}px`);
    }
    layer.appendChild(node);
    setTimeout(() => node.remove(), opts.dur || 420);
  }
}

function spawnSlash(layer, angleDeg, isEnemy = false) {
  if (!layer) return;
  const slash = document.createElement("span");
  slash.className = isEnemy ? "px-slash is-enemy" : "px-slash";
  setCssVar(slash, "--ang", `${angleDeg}deg`);
  layer.appendChild(slash);
  setTimeout(() => slash.remove(), 290);
}

function spawnShockwave(layer, color = "#ffd24d") {
  if (!layer) return;
  const wave = document.createElement("span");
  wave.className = "px-shockwave";
  setCssVar(wave, "--fx-col", color);
  layer.appendChild(wave);
  setTimeout(() => wave.remove(), 360);
}

function spawnCallout(layer, label, color = "#ffd24d") {
  if (!layer || !label) return;
  const tag = document.createElement("span");
  tag.className = "px-callout";
  tag.textContent = label;
  setCssVar(tag, "--fx-col", color);
  layer.appendChild(tag);
  setTimeout(() => tag.remove(), 580);
}

function playAnimeFX(kind, layerId = "boss-float-layer", opts = {}) {
  const layer = $(layerId);
  if (opts.label) spawnCallout(layer, opts.label, opts.color || "#ffd24d");

  switch (kind) {
    case "slash":
      spawnSlash(layer, Math.random() < 0.5 ? -28 : 26, false);
      spawnParticles(layer, 6, "px-spark", { color: "#ffd24d", spread: true, dist: 34, dur: 380 });
      break;
    case "heavy":
      spawnSlash(layer, -32, false);
      setTimeout(() => spawnSlash(layer, 28, false), 55);
      spawnShockwave(layer, opts.color || "#ffd24d");
      spawnParticles(layer, 10, "px-spark", { color: opts.color || "#ffcf5c", spread: true, dist: 46, dur: 420 });
      flashScreenOverlay("anime-speedlines", 360);
      flashScreenOverlay("anime-impact-flash", 150);
      triggerAnim($("app"), "heavy-shake");
      break;
    case "crit": {
      const selVfx = (META && META.profile && META.profile.selected_cosmetics && META.profile.selected_cosmetics.vfx) || "vfx_default";
      const colorMap = {
        vfx_toxic: "#4fe378",
        vfx_vhs: "#ff3df5",
        vfx_fine: "#ff6b4a",
        vfx_top_prism: "#00f5d4",
      };
      const critColor = colorMap[selVfx] || "#ffd24d";
      if (selVfx === "vfx_fine") {
        spawnCallout(layer, "ЧЕК: ШТРАФ!", "#ff6b4a");
        spawnParticles(layer, 12, "px-spark", { color: "#fff3d6", spread: true, dist: 56, dur: 480 });
      } else if (selVfx === "vfx_toxic") {
        spawnCallout(layer, "КИСЛОТНЫЙ КРИТ!", "#4fe378");
        spawnParticles(layer, 14, "px-poison", { color: "#4fe378", spread: true, dist: 58, dur: 520 });
      } else if (selVfx === "vfx_vhs") {
        spawnCallout(layer, "VHS СБОЙ!", "#ff3df5");
        triggerAnim($("app"), "anime-vhs-glitch");
        flashScreenOverlay("anime-speedlines", 300);
      } else if (selVfx === "vfx_top_prism") {
        spawnCallout(layer, "ПРИЗМА ТОП-1!", "#00f5d4");
        spawnSlash(layer, 0, false);
        spawnParticles(layer, 14, "px-spark", { color: "#ff3df5", spread: true, dist: 62, dur: 540 });
        triggerAnim($("app"), "anime-vhs-glitch");
      }
      spawnSlash(layer, -34, false);
      setTimeout(() => spawnSlash(layer, 32, false), 45);
      spawnShockwave(layer, critColor);
      spawnParticles(layer, 10, "px-spark", { color: critColor, spread: true, dist: 46, dur: 420 });
      flashScreenOverlay("anime-impact-flash", 140);
      if (!prefersReducedMotion()) {
        if (document.body && typeof document.body.appendChild === "function") {
          const frame = document.createElement("div");
          frame.className = `crit-frame crit-${selVfx}`;
          frame.style.borderColor = critColor;
          document.body.appendChild(frame);
          setTimeout(() => frame.remove(), 260);
        }
        triggerAnim($("app"), "crit-shake");
      }
      break;
    }
    case "enemy_slash":
      spawnSlash(layer, Math.random() < 0.5 ? 32 : -30, true);
      spawnParticles(layer, 6, "px-spark", { color: "#ff4733", spread: true, dist: 32, dur: 380 });
      if (opts.heavy) {
        spawnShockwave(layer, "#ff4733");
        flashScreenOverlay("anime-speedlines", 320);
        triggerAnim($("app"), "heavy-shake");
      }
      break;
    case "parry":
      if (layer) {
        const br = document.createElement("span");
        br.className = "px-barrier";
        layer.appendChild(br);
        setTimeout(() => br.remove(), 440);
      }
      spawnShockwave(layer, "#7cc9ff");
      spawnParticles(layer, 6, "px-spark", { color: "#7cc9ff", spread: true, dist: 32, dur: 380 });
      break;
    case "barrier":
      if (layer) {
        const br = document.createElement("span");
        br.className = "px-barrier";
        layer.appendChild(br);
        setTimeout(() => br.remove(), 440);
      }
      spawnParticles(layer, 5, "px-spark", { color: "#7cc9ff", rise: true, dur: 460 });
      break;
    case "heal":
      triggerAnim($("hero-stats-box"), "anime-heal-aura");
      spawnParticles(layer, 6, "px-plus", { rise: true, dur: 580 });
      break;
    case "poison":
      triggerAnim($("boss-portrait-box"), "anime-poison-hit");
      spawnParticles(layer, 7, "px-bubble", { rise: true, dur: 600 });
      break;
    case "debuff":
      triggerAnim($("boss-portrait-box"), "anime-vhs-glitch");
      spawnShockwave(layer, "#ff2a6d");
      spawnParticles(layer, 6, "px-spark", { color: "#c96eff", spread: true, dist: 32, dur: 380 });
      break;
    case "stun":
      triggerAnim($("boss-portrait-box"), "anime-stun-wobble");
      spawnParticles(layer, 3, "px-star", { rise: true, dur: 640 });
      break;
    case "energy":
      triggerAnim($("energy-badge"), "anime-energy-surge");
      spawnShockwave(layer, "#ffd24d");
      spawnParticles(layer, 6, "px-spark", { color: "#ffd24d", spread: true, dist: 30, dur: 380 });
      break;
    case "boss_charge":
      triggerAnim($("boss-portrait-box"), "anime-boss-charge");
      spawnShockwave(layer, "#ff4733");
      break;
    case "ko":
      flashScreenOverlay("anime-impact-flash", 160);
      flashScreenOverlay("anime-speedlines", 420);
      spawnShockwave(layer, "#ffd24d");
      spawnParticles(layer, 12, "px-spark", { color: "#ffd24d", spread: true, dist: 50, dur: 440 });
      triggerAnim($("app"), "heavy-shake");
      break;
  }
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

// Тактильный отклик Telegram WebApp. Вне Telegram/при отключённом API тихо ничего не делает.
function haptic(style = "light") {
  try {
    const tg = window.Telegram && window.Telegram.WebApp;
    if (!tg || !tg.HapticFeedback) return false;
    if (style === "success" && typeof tg.HapticFeedback.notificationOccurred === "function") {
      tg.HapticFeedback.notificationOccurred("success");
      return true;
    }
    if (typeof tg.HapticFeedback.impactOccurred === "function") {
      tg.HapticFeedback.impactOccurred(style === "success" ? "medium" : style);
      return true;
    }
  } catch (_) {}
  return false;
}

function prefersReducedMotion() {
  try {
    return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  } catch (_) {
    return false;
  }
}

// Пиксельная мем-плашка на поле боя (ПОХУЙ!/ШТРАФ!/КРИТ! и т.п.). Живёт 900 мс, не блокирует ход.
function spawnSticker(layerId, text, variant = "default") {
  const layer = $(layerId);
  if (!layer || prefersReducedMotion()) return;
  const el = document.createElement("span");
  el.className = `meme-sticker meme-${variant}`;
  el.textContent = text;
  el.style.left = `${28 + Math.round(Math.random() * 34)}%`;
  el.style.top = `${18 + Math.round(Math.random() * 26)}%`;
  setCssVar(el, "--meme-tilt", `${Math.round(Math.random() * 8 - 4)}deg`);
  layer.appendChild(el);
  setTimeout(() => el.remove(), 900);
}

// «Покадровый» влёт стула: 4 удара по 150 мс, только визуал — урон уже посчитан.
function playChairFlurry(hits = 4) {
  if (prefersReducedMotion()) return;
  const fxIcons = ["sword", "poison", "hp", "shield"];
  const layer = $("boss-float-layer");
  if (!layer) return;
  const n = Math.max(1, Math.min(6, hits));
  for (let i = 0; i < n; i++) {
    setTimeout(() => {
      const el = document.createElement("span");
      el.className = "chair-flurry";
      el.innerHTML = `<img src="/game/assets/cards/card_chair.jpg" alt="" />${ico(fxIcons[(i + Math.floor(Math.random() * fxIcons.length)) % fxIcons.length], "px-ico-sm")}`;
      el.style.left = `${18 + Math.round(Math.random() * 60)}%`;
      el.style.top = `${22 + Math.round(Math.random() * 44)}%`;
      layer.appendChild(el);
      setTimeout(() => el.remove(), 420);
    }, i * 150);
  }
}

// Hand discard on End Turn: fixed-position clones fall away; original DOM is re-rendered untouched.
function playHandDiscard() {
  if (prefersReducedMotion()) return;
  const hand = $("hand-cards");
  if (!hand || !hand.children) return;
  if (!document.body || typeof document.body.appendChild !== "function") return;
  Array.from(hand.children).slice(0, 4).forEach((card, i) => {
    if (typeof card.cloneNode !== "function" || typeof card.getBoundingClientRect !== "function") return;
    const r = card.getBoundingClientRect();
    if (!r.width || !r.height) return;
    const ghost = card.cloneNode(true);
    ghost.classList.add("card-discard-ghost");
    ghost.style.left = `${r.left}px`;
    ghost.style.top = `${r.top}px`;
    ghost.style.width = `${r.width}px`;
    ghost.style.height = `${r.height}px`;
    ghost.style.animationDelay = `${i * 30}ms`;
    document.body.appendChild(ghost);
    setTimeout(() => ghost.remove(), 420);
  });
}

// Top-center pixel plate: achievements, notices. Auto-dismiss <=900 ms, non-blocking.
function showToast(text, variant = "") {
  if (!text) return;
  const layer = $("toast-layer");
  if (!layer || typeof layer.appendChild !== "function") return;
  const plate = document.createElement("div");
  plate.className = variant === "stamp" ? "toast-plate is-stamp" : "toast-plate";
  plate.textContent = text;
  layer.appendChild(plate);
  sfx("toast");
  setTimeout(() => plate.remove(), 900);
}

// Win/lose styling for the end screen (stamp slam vs desaturated fade).
function markEndResult(won) {
  const scr = $("screen-end");
  if (!scr) return;
  scr.classList.toggle("end-win", !!won);
  scr.classList.toggle("end-lose", !won);
}

// Один отличительный штрих на ульту каждого ГГ (≤1 с, не блокирует ход).
function playUltStyle(hid) {
  const layer = "boss-float-layer";
  const ov = $("ult-overlay");
  if (ov) {
    ov.classList.remove("ult-hero-tanya", "ult-hero-rita", "ult-hero-liza", "ult-hero-artem", "ult-hero-jenya", "ult-hero-ruslan");
    ov.classList.add(`ult-hero-${hid || "tanya"}`);
  }
  if (hid === "rita") {
    spawnSticker(layer, "СТРАПОНЕССА!", "rita");
    spawnShockwave($(layer), "#ff77c8");
    spawnParticles($("app"), 12, "px-spark", { color: "#ff3d7f", spread: true, dist: 80, dur: 650 });
  } else if (hid === "liza") {
    spawnParticles($(layer), 14, "px-poison", { color: "#4fe378", spread: true, dist: 72, dur: 750 });
    spawnParticles($("app"), 16, "px-poison", { color: "#72ff47", spread: true, dist: 120, dur: 850 });
    spawnShockwave($(layer), "#4fe378");
    spawnSticker(layer, "ЯДОВИТЫЙ ВЗРЫВ!", "toxic");
  } else if (hid === "artem") {
    playAnimeFX("barrier", "hero-float-layer");
    spawnShockwave($("hero-float-layer"), "#7cc9ff");
    spawnParticles($("hero-float-layer"), 10, "px-bubble", { rise: true, dur: 700 });
    spawnSticker("hero-float-layer", "ПОХУЙ!", "pohui");
  } else if (hid === "jenya") {
    shakeBoss();
    flashScreenOverlay("anime-speedlines", 360);
    spawnParticles($(layer), 14, "px-spark", { color: "#ffd24d", spread: true, dist: 84, dur: 620 });
    spawnSticker(layer, "ПОБЕДА!", "crit");
  } else if (hid === "ruslan") {
    spawnParticles($(layer), 12, "px-spark", { color: "#ff6b4a", spread: true, dist: 76, dur: 650 });
    spawnShockwave($(layer), "#ff6b4a");
    spawnSticker(layer, "РЕВИЗИЯ И ШТРАФ!", "fine");
  } else {
    spawnParticles($(layer), 10, "px-spark", { color: "#ff4733", spread: true, dist: 70, dur: 600 });
  }
}


function logMsg(txt) {
  $("battle-log").textContent = txt;
}

function setLoadingProgress(pct, text) {
  const fill = $("loading-bar-fill");
  const status = $("loading-status");
  const pctEl = $("loading-pct");
  const clamped = Math.max(0, Math.min(100, Math.round(pct)));
  if (fill && fill.style) fill.style.width = `${clamped}%`;
  if (status && text) status.textContent = text;
  if (pctEl) pctEl.textContent = `${clamped}%`;
}

function collectPreloadUrls() {
  const urls = new Set([
    "/game/assets/bg_panelka.jpg",
    "/game/assets/card_back.jpg",
    "/game/assets/raid_bonuses_banner.jpg",
    "/game/assets/chars/tanya.jpg",
    "/game/assets/chars/liza.jpg",
    "/game/assets/chars/rita.jpg"
  ]);
  const icons = [
    "bonuses", "crown", "energy", "home", "hp", "lock", "music", "next", "poison",
    "poop", "rage", "settings", "shield", "sound", "sound_off", "sword", "trophy"
  ];
  icons.forEach((ic) => urls.add(`/game/assets/icons/icon_${ic}.png`));
  const raidEvs = (CONFIG && Array.isArray(CONFIG.raid_events)) ? CONFIG.raid_events : (CONFIG && CONFIG.raid_event ? [CONFIG.raid_event] : []);
  raidEvs.forEach((rev) => {
    if (!rev) return;
    if (rev.boss && rev.boss.art) urls.add(rev.boss.art);
    (rev.boss && rev.boss.phases ? rev.boss.phases : []).forEach((p) => { if (p && p.art) urls.add(p.art); });
    if (rev.secret_ult && rev.secret_ult.art) urls.add(rev.secret_ult.art);
    (rev.kents || []).forEach((k) => { if (k && k.art) urls.add(k.art); });
  });
  if (CONFIG && CONFIG.cards) {
    Object.values(CONFIG.cards).forEach((c) => { if (c && c.art) urls.add(c.art); });
  }
  if (CONFIG && CONFIG.bosses) {
    CONFIG.bosses.forEach((b) => {
      if (b && b.art) urls.add(b.art);
      if (b && b.phase2 && b.phase2.art) urls.add(b.phase2.art);
      (b && b.creeps ? b.creeps : []).forEach((cr) => { if (cr && cr.art) urls.add(cr.art); });
    });
  }
  return Array.from(urls);
}

function preloadAllAssets() {
  if (typeof Image === "undefined") return Promise.resolve();
  const urls = collectPreloadUrls();
  if (!urls.length) return Promise.resolve();
  let done = 0;
  const total = urls.length;
  return new Promise((resolve) => {
    let finished = false;
    const finish = () => {
      if (finished) return;
      finished = true;
      resolve();
    };
    const safety = setTimeout(finish, 6500);
    urls.forEach((url) => {
      const img = new Image();
      const step = () => {
        done += 1;
        const pct = 35 + (done / total) * 55;
        setLoadingProgress(pct, `Загрузка артов (${done}/${total})...`);
        if (done >= total) {
          clearTimeout(safety);
          finish();
        }
      };
      img.onload = step;
      img.onerror = step;
      img.src = url;
    });
  });
}

function waitFontsAndVideo() {
  const tasks = [];
  if (typeof document !== "undefined" && document.fonts && document.fonts.ready) {
    tasks.push(Promise.race([
      document.fonts.ready.catch(() => {}),
      new Promise((r) => setTimeout(r, 2500))
    ]));
  }
  if (uiPrefs.introEnabled) {
    const vid = $("intro-video");
    if (vid && typeof vid.addEventListener === "function" && vid.readyState < 2) {
      tasks.push(new Promise((r) => {
        const t = setTimeout(r, 2500);
        const done = () => { clearTimeout(t); r(); };
        vid.addEventListener("canplay", done, { once: true });
        vid.addEventListener("error", done, { once: true });
      }));
    }
  }
  return Promise.all(tasks);
}

async function fetchWithTimeout(url, options = {}, timeoutMs = 8000) {
  if (typeof AbortController === "undefined") {
    return fetch(url, options);
  }
  const ctrl = new AbortController();
  const tid = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    return await fetch(url, { ...options, signal: ctrl.signal });
  } finally {
    clearTimeout(tid);
  }
}

async function init() {
  applyUiSettings();
  syncSoundButtonIcon();
  setLoadingProgress(10, "Подключение к серверу...");
  if (window.Telegram && window.Telegram.WebApp) {
    try {
      window.Telegram.WebApp.ready();
      window.Telegram.WebApp.expand();
      if (window.Telegram.WebApp.BackButton && typeof window.Telegram.WebApp.BackButton.hide === "function") {
        window.Telegram.WebApp.BackButton.hide();
      }
      if (!TOKEN && window.Telegram.WebApp.initData) {
        const authResp = await fetchWithTimeout("/api/game/auth/telegram", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ initData: window.Telegram.WebApp.initData }),
        }, 6000);
        const authData = await authResp.json();
        if (authData && authData.ok && authData.token) {
          TOKEN = authData.token;
        }
      }
    } catch (_) {}
  }

  try {
    const resp = await fetchWithTimeout(`/api/game/config?token=${encodeURIComponent(TOKEN)}`, {}, 8000);
    const data = await resp.json();
    if (data.ok) {
      CONFIG = data.game;
      META = data.meta || null;
      PLAYER = data.player;
      SERVER_SAVED_RUN = data.saved_run || null;
      if (data.custom_deck) {
        try {
          localStorage.setItem(getDeckSaveKey(), JSON.stringify(data.custom_deck));
        } catch (_) {}
      }
      LEADERBOARD = data.leaderboard || [];
      ENDLESS_LEADERBOARD = data.endless_leaderboard || [];
      TOTAL_PLAYERS = data.total_players || 0;
      PLAYER_RANK = data.player_rank || null;
      if (data.raid) RAID_STATE = data.raid;
      RAID_PARTICIPANT = data.raid_participant || null;
      RAID_LEADERBOARD = data.raid_leaderboard || [];
    }
  } catch (e) {
    console.error("Config load error:", e);
  }

  setLoadingProgress(30, "Загрузка шрифтов и звука...");
  await waitFontsAndVideo();
  await preloadAllAssets();
  setLoadingProgress(98, "Подготовка колоды...");

  renderMenuProfile();
  renderRaidMenuBanner();
  renderStoryChronicle();
  renderDossier();
  renderLeaderboard();
  updateContinueButton();
  updateDeckButtonLabel();
  showScreen("menu");
  setLoadingProgress(100, "Готово!");

  const loader = $("loading-screen");
  if (loader) loader.classList.add("hidden");

  if (!TOKEN || !(PLAYER && PLAYER.authorized)) {
    const isGuestSaved = (() => { try { return window.sessionStorage && window.sessionStorage.getItem("tanya_guest_mode") === "1"; } catch (_) { return false; } })();
    if (isGuestSaved) {
      GUEST_MODE = true;
    } else {
      const authModal = $("modal-auth-guest");
      const tgLink = $("btn-auth-tg-link");
      const guestBtn = $("btn-auth-guest-play");
      if (tgLink && PLAYER && PLAYER.bot_username) {
        tgLink.href = `https://t.me/${PLAYER.bot_username}?start=game`;
      }
      if (authModal && guestBtn) {
        if (tgLink) {
          // В вебвью Telegram t.me-ссылки открываются только через openTelegramLink —
          // голый <a target="_blank"> закрывает игру и ничего не открывает.
          tgLink.onclick = (e) => {
            e.preventDefault();
            sfx("click");
            const url = tgLink.href;
            const tgApi = window.Telegram && window.Telegram.WebApp;
            if (tgApi && typeof tgApi.openTelegramLink === "function") tgApi.openTelegramLink(url);
            else if (typeof window.open === "function") window.open(url, "_blank");
            else location.href = url;
          };
        }
        authModal.classList.remove("hidden");
        guestBtn.onclick = () => {
          sfx("click");
          GUEST_MODE = true;
          try { if (window.sessionStorage) window.sessionStorage.setItem("tanya_guest_mode", "1"); } catch (_) {}
          authModal.classList.add("hidden");
          if (uiPrefs.introEnabled) openIntroVideo(false);
        };
        return;
      }
    }
  }

  openPatchNotesIfNew();

  if (uiPrefs.introEnabled) {
    openIntroVideo(false);
  }
}

let knownReadyAchs = null;

function showAchievementToast(ach) {
  if (!ach) return;
  const layer = $("toast-layer");
  if (!layer || typeof layer.appendChild !== "function") return;
  const card = document.createElement("div");
  card.className = "steam-ach-toast";
  card.innerHTML = `
    <img class="px-ico-lg steam-ach-ico" src="${escHtml(ach.icon || "/game/assets/icons/icon_trophy.png")}" alt="" />
    <div class="steam-ach-body">
      <div class="steam-ach-kicker">ДОСТИЖЕНИЕ ОТКРЫТО!</div>
      <strong>${escHtml(ach.name || "")}</strong>
    </div>
  `;
  layer.appendChild(card);
  sfx("achvFanfare");
  setTimeout(() => card.remove(), 2600);
}

function checkAchievementToasts(achs) {
  if (!Array.isArray(achs)) return;
  const curReady = new Set(achs.filter((a) => a.ready || a.claimed).map((a) => a.id));
  if (knownReadyAchs === null) {
    knownReadyAchs = curReady;
    return;
  }
  achs.forEach((a) => {
    if ((a.ready || a.claimed) && !knownReadyAchs.has(a.id)) {
      knownReadyAchs.add(a.id);
      showAchievementToast(a);
    }
  });
}

function renderMenuProfile() {
  const nameTxt = PLAYER.username ? `${PLAYER.display_name} (@${PLAYER.username})` : PLAYER.display_name;
  $("player-name-label").textContent = nameTxt;
  const best = PLAYER.stats ? PLAYER.stats.best_score : 0;
  const wins = PLAYER.stats ? PLAYER.stats.wins_count : 0;
  $("player-best-label").textContent = `Рекорд: ${best} · Побед: ${wins}`;

  const mbar = $("menu-meta-bar");
  if (mbar && META && META.profile) {
    checkAchievementToasts(META.achievements);
    const p = META.profile;
    const t = META.talents || {};
    mbar.classList.remove("hidden");
    const lvEl = $("menu-lv-badge");
    const xpFill = $("menu-xp-fill");
    const xpTxt = $("menu-xp-txt");
    const tugEl = $("menu-tugriki-badge");
    const spEl = $("menu-sp-badge");
    if (lvEl) lvEl.textContent = `Ур. ${p.level}`;
    const pct = p.xp_next > 0 ? Math.min(100, Math.round((p.xp / p.xp_next) * 100)) : 100;
    if (xpFill) xpFill.style.width = `${pct}%`;
    if (xpTxt) xpTxt.textContent = p.xp_next > 0 ? `${p.xp}/${p.xp_next} XP` : "MAX LV";
    if (tugEl) tugEl.textContent = `${p.tugriki} Тугр.`;
    if (spEl) spEl.textContent = `${t.skill_points_avail || 0} SP`;
    const readyAchs = (META.achievements || []).filter((a) => a.ready).length;
    const achLbl = $("btn-ach-label");
    if (achLbl) achLbl.textContent = readyAchs > 0 ? `ДОСТИЖЕНИЯ (${readyAchs}!)` : "ДОСТИЖЕНИЯ";
  }

  const banner = $("admin-event-banner");
  const st = (CONFIG && CONFIG.admin_settings) || {};
  const mult = (CONFIG && CONFIG.multipliers) || {};
  const hasMaintBypass = !!(PLAYER.is_admin || PLAYER.is_tester);
  const maint = !!st.maintenance && !hasMaintBypass;
  const notes = [];
  if (st.maintenance) {
    notes.push(hasMaintBypass ? (PLAYER.is_admin ? "РЕЖИМ ТЕХРАБОТ (тест для админа)" : "РЕЖИМ ТЕХРАБОТ (тест-доступ)") : (st.maintenance_msg || "Техработы — скоро вернёмся!"));
  }
  if (st.freeze_leaderboard) notes.push("Рейтинг заморожен (очки временно не пишутся)");
  if (mult.score && mult.score !== 1) notes.push(`Очки x${mult.score}`);
  if (st.announcement) notes.push(st.announcement);

  if (banner) {
    if (notes.length) {
      banner.className = maint ? "event-banner is-maint" : "event-banner";
      banner.innerHTML = `${ico(maint ? "lock" : "trophy", "px-ico-sm")}<span>${escHtml(notes.join(" · "))}</span>`;
    } else {
      banner.className = "event-banner hidden";
      banner.innerHTML = "";
    }
  }
  const startBtn = $("btn-start-run");
  const tutBtn = $("btn-tutorial");
  if (startBtn) startBtn.disabled = maint;
  if (tutBtn) tutBtn.disabled = maint;
}

function getPatchSeenKey() {
  const uid = (PLAYER && PLAYER.user_id) ? PLAYER.user_id : "guest";
  return `tanya_patch_seen_${uid}`;
}

function openPatchNotesIfNew() {
  const st = (CONFIG && CONFIG.admin_settings) || {};
  const pid = String(st.patch_note_id || "").trim();
  const ptxt = String(st.patch_note_text || "").trim();
  if (!pid || !ptxt) return;
  try {
    if (localStorage.getItem(getPatchSeenKey()) === pid) return;
  } catch (_) {}
  const modal = $("modal-patch-notes");
  const body = $("patch-notes-body");
  const dmBtn = $("btn-patch-enable-dm");
  if (!modal || !body) return;
  body.textContent = ptxt;
  if (dmBtn) {
    if (PLAYER && PLAYER.dm_blocked && PLAYER.bot_username) {
      dmBtn.classList.remove("hidden");
      dmBtn.onclick = () => {
        sfx("click");
        const url = `https://t.me/${PLAYER.bot_username}?start=news`;
        if (window.Telegram && window.Telegram.WebApp && typeof window.Telegram.WebApp.openTelegramLink === "function") {
          window.Telegram.WebApp.openTelegramLink(url);
        } else if (typeof window.open === "function") {
          window.open(url, "_blank");
        }
      };
    } else {
      dmBtn.classList.add("hidden");
    }
  }
  const closeFn = () => {
    sfx("click");
    try { localStorage.setItem(getPatchSeenKey(), pid); } catch (_) {}
    modal.classList.add("hidden");
  };
  if ($("btn-patch-close")) $("btn-patch-close").onclick = closeFn;
  modal.classList.remove("hidden");
}

