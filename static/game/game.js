(() => {
  const params = new URLSearchParams(window.location.search);
  const TOKEN = params.get("token") || "";

  let CONFIG = null;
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

  function getScreenScaleInfo() {
    const w = (window && window.innerWidth) || 420;
    const h = (window && window.innerHeight) || 740;
    let mult = 1;
    if (w <= 375) mult = 0.9;
    else if (h <= 660) mult = 0.91;
    else if (w >= 960 && h >= 820) mult = 1.12;
    else if (w >= 600 && h >= 760) mult = 1.07;
    return { w, h, mult };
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

    const scr = getScreenScaleInfo();
    if ($("settings-screen-info")) {
      $("settings-screen-info").textContent = `Экран ${scr.w}x${scr.h} -> авто-масштаб ${Math.round(scr.mult * 100)}% (итог ${Math.round(uiPrefs.fontScalePct * scr.mult)}%)`;
    }
  }

  function openSettingsModal() {
    sfx("unlockAudio");
    sfx("click");
    syncSettingsUI();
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
    end: $("screen-end")
  };

  function syncMusicMood(screenName = null) {
    if (screenName === "battle" && state && state.boss) {
      const isBoss = !state.boss.isCreep && state.boss.rating >= 8;
      sfx("setMusicMood", isBoss ? "boss" : "battle");
    } else if (screenName === "battle") {
      sfx("setMusicMood", "battle");
    } else {
      sfx("setMusicMood", "menu");
    }
  }

  function showScreen(name) {
    closeTutorial(false);
    closeStoryModal(false);
    if (name !== "battle" && name !== "reward") {
      if ($("modal-raid-bonuses")) $("modal-raid-bonuses").classList.add("hidden");
      if (typeof stopRaidFeedPolling === "function") stopRaidFeedPolling();
    }
    if ($("modal-enemy")) $("modal-enemy").classList.add("hidden");
    Object.values(screens).forEach((el) => el.classList.remove("active"));
    if (screens[name]) screens[name].classList.add("active");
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
    if (CONFIG && CONFIG.raid_event) {
      if (CONFIG.raid_event.boss && CONFIG.raid_event.boss.art) urls.add(CONFIG.raid_event.boss.art);
      if (CONFIG.raid_event.boss && CONFIG.raid_event.boss.phases) {
        CONFIG.raid_event.boss.phases.forEach((p) => { if (p && p.art) urls.add(p.art); });
      }
      if (CONFIG.raid_event.secret_ult && CONFIG.raid_event.secret_ult.art) urls.add(CONFIG.raid_event.secret_ult.art);
      (CONFIG.raid_event.kents || []).forEach((k) => { if (k && k.art) urls.add(k.art); });
    }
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
      } catch (_) {}
    }

    try {
      const resp = await fetchWithTimeout(`/api/game/config?token=${encodeURIComponent(TOKEN)}`, {}, 8000);
      const data = await resp.json();
      if (data.ok) {
        CONFIG = data.game;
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
    openPatchNotesIfNew();

    if (uiPrefs.introEnabled) {
      openIntroVideo(false);
    }
  }

  function renderMenuProfile() {
    const nameTxt = PLAYER.username ? `${PLAYER.display_name} (@${PLAYER.username})` : PLAYER.display_name;
    $("player-name-label").textContent = nameTxt;
    const best = PLAYER.stats ? PLAYER.stats.best_score : 0;
    const wins = PLAYER.stats ? PLAYER.stats.wins_count : 0;
    $("player-best-label").textContent = `Рекорд: ${best} · Побед: ${wins}`;

    const banner = $("admin-event-banner");
    const st = (CONFIG && CONFIG.admin_settings) || {};
    const mult = (CONFIG && CONFIG.multipliers) || {};
    const maint = !!st.maintenance && !PLAYER.is_admin;
    const notes = [];
    if (st.maintenance) {
      notes.push(PLAYER.is_admin ? "РЕЖИМ ТЕХРАБОТ (тест для админа)" : (st.maintenance_msg || "Техработы — скоро вернёмся!"));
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
            <div style="color:#d8b870;margin:2px 0;">${escHtml(boss.rating_label || "Бывший муж Риты")} · 5 фаз (500 000 HP)</div>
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
          max_hp: 500000,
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

  let RAID_STATE = { event_id: "vlad_husband", active: true, title: "Бывший Муж Риты", boss_name: "Владосос", max_hp: 500000, current_hp: 500000 };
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
    if ($("btn-raid-label")) {
      $("btn-raid-label").textContent = curHp <= 0 ? "ИВЕНТ ПРОЙДЕН · ТОП-3 И КОРОНЫ" : "ИВЕНТ: БЫВШИЙ МУЖ РИТЫ";
    }
    if ($("menu-raid-title")) {
      if (curHp <= 0) {
        $("menu-raid-title").textContent = "Владосос 20/10 ПОВЕРЖЕН!";
      } else {
        const myBest = RAID_PARTICIPANT ? RAID_PARTICIPANT.best_run_damage : 0;
        $("menu-raid-title").textContent = myBest > 0 ? `Владосос 20/10 · Твой рекорд: ${myBest.toLocaleString("ru-RU")}` : "Владосос 20/10";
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
        empty.innerHTML = `<div class="dossier-meta">Пока никто не бил Владососа. Будь первым!</div>`;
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

  function startNewRun(forceTut = false, mode = "story") {
    if (!CONFIG) return;
    if (CONFIG.admin_settings && CONFIG.admin_settings.maintenance && !PLAYER.is_admin) return;
    clearSavedRun();
    window.GameSFX.click();
    const starterDeck = getStartingDeckList(forceTut);
    const cardLevels = {};
    starterDeck.forEach((cid) => {
      cardLevels[cid] = 1;
    });

    state = {
      mode,
      endlessWave: 1,
      stageIndex: 0,
      waveIndex: 0,
      score: 0,
      totalTurns: 0,
      totalDamage: 0,
      forceTutorial: forceTut === true,
      deck: starterDeck,
      cardLevels,
      cardCooldowns: {},
      pendingReward: null,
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
        depressionTurns: 0,
        cardTax: 0,
        healCut: false,
        energyPenaltyNext: 0,
        handPenaltyNext: 0,
        combo: 0,
        critBuffTurns: 0,
        critNextBonus: 0,
        berserkReady: false,
        synergy: { toxic: 0, attack: 0, guard: 0 },
        passiveUsed: false
      },
      allies: {
        liza: { cd: CONFIG.allies.liza.initial_cd ?? 1, uses: 0, ultReady: false },
        rita: { cd: CONFIG.allies.rita.initial_cd ?? 1, uses: 0, ultReady: false }
      },
      boss: null,
      drawPile: [],
      hand: [],
      discardPile: [],
      lockedCardIdx: -1,
      battleTurn: 0,
      busy: false
    };

    startEncounter(0, 0);
  }

  function getRaidBracket(curHp, maxHp) {
    const m = Math.max(1, maxHp || 500000);
    const c = Math.max(0, Math.min(m, curHp ?? m));
    if (c <= 0) return 19;
    return Math.min(19, Math.floor((m - c) / Math.max(1, m * 0.05)));
  }

  function getPlayerKentOrder() {
    if (RAID_PARTICIPANT && Array.isArray(RAID_PARTICIPANT.kent_order) && RAID_PARTICIPANT.kent_order.length >= 19) {
      return RAID_PARTICIPANT.kent_order.slice();
    }
    const uid = (PLAYER && PLAYER.user_id) ? PLAYER.user_id : "guest";
    const key = `tanya_raid_kent_order_${uid}`;
    try {
      const raw = localStorage.getItem(key);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed) && parsed.length >= 19) return parsed;
      }
    } catch (_) {}
    const out = [];
    for (let i = 0; i < 4; i++) out.push(...shuffle([0, 1, 2, 3, 4]));
    try { localStorage.setItem(key, JSON.stringify(out)); } catch (_) {}
    return out;
  }

  function getRaidPhase(hp, maxHp) {
    const phases = (CONFIG && CONFIG.raid_event && CONFIG.raid_event.boss && CONFIG.raid_event.boss.phases) || [];
    const pct = (hp / Math.max(1, maxHp)) * 100;
    return phases.find((p) => pct > p.min_pct && pct <= p.max_pct) || phases[phases.length - 1] || phases[0];
  }

  async function refreshRaidStateFromServer() {
    if (typeof fetch !== "function") return;
    try {
      const url = TOKEN ? `/api/game/raid/state?token=${encodeURIComponent(TOKEN)}` : "/api/game/raid/state";
      const resp = await fetch(url);
      const d = await resp.json();
      if (d && d.ok) {
        if (d.raid) RAID_STATE = d.raid;
        if (d.participant) RAID_PARTICIPANT = d.participant;
        if (d.leaderboard) RAID_LEADERBOARD = d.leaderboard;
        renderRaidMenuBanner();
      }
    } catch (_) {}
  }

  let raidFeedTimer = null;
  let lastRaidFeedSeq = 0;

  function getBossMechVal(b, id) {
    if (!b) return null;
    if (b.mechanic && b.mechanic.id === id) return b.mechanic.val ?? true;
    if (Array.isArray(b.mechanics)) {
      const found = b.mechanics.find((m) => m.id === id);
      if (found) return found.val ?? true;
    }
    return null;
  }

  function tryStunBoss(b, label = "СТАН!") {
    if (!b || b.hp <= 0) return false;
    if (b.antistun && b.stunImmuneTurns > 0) {
      spawnFloat("boss-float-layer", "АНТИ-СТАН!", "shield");
      playAnimeFX("parry", "boss-float-layer", { label: "АНТИ-СТАН!", color: "#7cc9ff" });
      return false;
    }
    b.stunned = true;
    sfx("stun");
    playAnimeFX("stun", "boss-float-layer", { label });
    return true;
  }

  function getRaidDailyHintText() {
    const todayBest = (RAID_PARTICIPANT && RAID_PARTICIPANT.today_best_damage) || 0;
    const runDmg = (state && state.raid && state.raid.runDamage) || 0;
    if (todayBest <= 0) {
      return `В пул сегодня (UTC+7): +${runDmg.toLocaleString("ru-RU")}`;
    }
    if (runDmg <= todayBest) {
      const rem = (todayBest - runDmg) + 1;
      return `Рекорд дня: ${todayBest.toLocaleString("ru-RU")} (до зачёта +${rem.toLocaleString("ru-RU")})`;
    }
    return `В пул сегодня: +${(runDmg - todayBest).toLocaleString("ru-RU")} (рекорд дня побит!)`;
  }

  function countActiveRaidBonuses() {
    if (!state || !state.raid) return 0;
    const histLen = (state.raid.rouletteHistory || []).length;
    const extraLen = (state.raid.extraCards || []).length;
    const upgLen = Object.values(state.cardLevels || {}).filter((lv) => lv > 1).length;
    return histLen + extraLen + upgLen;
  }

  function openRaidBonusesModal() {
    const modal = $("modal-raid-bonuses");
    const box = $("raid-bonuses-content");
    if (!modal || !box || !state || state.mode !== "raid" || !state.raid) return;
    const r = state.raid;
    const rb = r.bonuses || {};
    if ($("raid-bonuses-cap-note")) {
      $("raid-bonuses-cap-note").textContent = `${getRaidDailyHintText()} · Кентов: ${r.kentsKilled || 0}/19 · Рулеток: ${(r.rouletteHistory || []).length}`;
    }

    const statItems = [
      ["Макс. HP", rb.max_hp > 0 ? `+${rb.max_hp}` : "0", rb.max_hp > 0],
      ["Урон карт", rb.dmg_pct > 0 ? `+${Math.round(rb.dmg_pct * 100)}%` : "0%", rb.dmg_pct > 0],
      ["Шанс крита", rb.crit > 0 ? `+${Math.round(rb.crit * 100)}%` : "0%", rb.crit > 0],
      ["Энергия/ход", rb.energy > 0 ? `+${rb.energy} ОД` : "0", rb.energy > 0],
      ["Щит в ход", rb.turn_block > 0 ? `+${rb.turn_block}` : "0", rb.turn_block > 0],
      ["Вампиризм", rb.lifesteal > 0 ? `+${rb.lifesteal} HP` : "0", rb.lifesteal > 0],
      ["Яд на атаке", rb.on_hit_poison > 0 ? `+${rb.on_hit_poison}` : "0", rb.on_hit_poison > 0],
      ["КД подруг", rb.ally_cd_reduce > 0 ? `-${rb.ally_cd_reduce} х.` : "0", rb.ally_cd_reduce > 0],
      ["Ярость", rb.rage_mult > 0 ? `+${Math.round(rb.rage_mult * 100)}%` : "0%", rb.rage_mult > 0],
      ["Мощь ульты", rb.ult_mult > 0 ? `+${Math.round(rb.ult_mult * 100)}%` : "0%", rb.ult_mult > 0],
      ["Без подруг", r.allyIdleDmgPct > 0 ? `+${r.allyIdleDmgPct}%` : "0%", r.allyIdleDmgPct > 0],
    ];

    const rouletteCfg = (CONFIG && CONFIG.raid_event && CONFIG.raid_event.roulette_bonuses) || [];
    const nameMap = {};
    rouletteCfg.forEach((b) => { nameMap[b.id] = b.name; });
    const spinCounts = {};
    (r.rouletteHistory || []).forEach((bid) => { spinCounts[bid] = (spinCounts[bid] || 0) + 1; });
    const spinChips = Object.entries(spinCounts).map(([bid, cnt]) => {
      const nm = escHtml(nameMap[bid] || bid);
      return `<span class="bonus-card-pill is-lvl">${nm}${cnt > 1 ? ` x${cnt}` : ""}</span>`;
    });

    const upgChips = Object.entries(state.cardLevels || {})
      .filter(([cid, lv]) => lv > 1 && CONFIG.cards && CONFIG.cards[cid])
      .map(([cid, lv]) => `<span class="bonus-card-pill is-lvl">${escHtml(CONFIG.cards[cid].name)} +${lv - 1}</span>`);

    const extraCounts = {};
    (r.extraCards || []).forEach((cid) => { extraCounts[cid] = (extraCounts[cid] || 0) + 1; });
    const extraChips = Object.entries(extraCounts)
      .filter(([cid]) => CONFIG.cards && CONFIG.cards[cid])
      .map(([cid, cnt]) => `<span class="bonus-card-pill">+${escHtml(CONFIG.cards[cid].name)}${cnt > 1 ? ` x${cnt}` : ""}</span>`);

    box.innerHTML = `
      <div>
        <div class="bonus-section-title">АКТИВНЫЕ СТАТЫ (СОХРАНЕНЫ В БД)</div>
        <div class="bonus-stat-grid">
          ${statItems.map(([k, v, on]) => `<div class="bonus-stat-pill ${on ? "is-active" : ""}"><span>${escHtml(k)}</span><strong>${escHtml(v)}</strong></div>`).join("")}
        </div>
      </div>
      <div>
        <div class="bonus-section-title">РУЛЕТКА (${(r.rouletteHistory || []).length}/${r.kentsKilled || 0})</div>
        <div class="bonus-chips-wrap">${spinChips.length ? spinChips.join("") : '<span class="muted">Пока нет баффов рулетки.</span>'}</div>
      </div>
      <div>
        <div class="bonus-section-title">ПРОКАЧКА КАРТ (${upgChips.length})</div>
        <div class="bonus-chips-wrap">${upgChips.length ? upgChips.join("") : '<span class="muted">Карты ещё не улучшались.</span>'}</div>
      </div>
      <div>
        <div class="bonus-section-title">ДОБАВЛЕННЫЕ В ИВЕНТЕ КАРТЫ (${(r.extraCards || []).length})</div>
        <div class="bonus-chips-wrap">${extraChips.length ? extraChips.join("") : '<span class="muted">Доп. карты ещё не выбраны.</span>'}</div>
      </div>
    `;
    modal.classList.remove("hidden");
  }

  function postRaidHitToFeed(dmg, { isCrit = false, isUlt = false, cardName = "" } = {}) {
    if (!TOKEN || !dmg || dmg <= 0 || typeof fetch !== "function") return;
    try {
      fetch("/api/game/raid/hit", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: TOKEN, dmg: Math.round(dmg), is_crit: !!isCrit, is_ult: !!isUlt, card_name: cardName || "" })
      }).catch(() => {});
    } catch (_) {}
  }

  function playLiveRaiderHitAnim(hit) {
    const layer = $("boss-live-hit-layer");
    if (!layer || !hit) return;
    const node = document.createElement("div");
    node.className = `live-raider-hit ${hit.is_crit || hit.is_ult ? "is-crit" : ""}`;
    const uid = Math.max(0, parseInt(hit.user_id, 10) || 0);
    const noAvaMap = (typeof window !== "undefined" && window.__raidNoAva) || null;
    const isKnownNoAva = !uid || !!(noAvaMap && noAvaMap[uid]);
    const fallbackLabel = `ID ${uid}`;
    const shownName = isKnownNoAva ? fallbackLabel : (hit.display_name || fallbackLabel);
    const imgSrc = isKnownNoAva
      ? "/game/assets/icons/icon_sword.png"
      : `/api/game/avatar/${uid}${TOKEN ? `?token=${encodeURIComponent(TOKEN)}` : ""}`;
    const imgCls = `live-raider-avatar${isKnownNoAva ? " is-fallback" : ""}`;
    node.innerHTML = `
      <img class="${imgCls}" src="${imgSrc}" alt="" onerror="this.onerror=null;window.__raidNoAva=window.__raidNoAva||{};window.__raidNoAva['${uid}']=1;this.src='/game/assets/icons/icon_sword.png';this.classList.add('is-fallback');const n=this.parentElement&&this.parentElement.querySelector('.live-raider-name');if(n)n.textContent='ID ${uid}';" />
      <div class="live-raider-slash"></div>
      <div class="live-raider-meta">
        <span class="live-raider-name">${escHtml(shownName)}</span>
        <strong>-${Number(hit.dmg || 0).toLocaleString("ru-RU")}${hit.is_crit ? " КРИТ!" : (hit.is_ult ? " УЛЬТА!" : "")}</strong>
      </div>
    `;
    layer.appendChild(node);
    shakeBoss();
    setTimeout(() => { if (typeof node.remove === "function") node.remove(); }, 1380);
  }

  async function pollRaidFeed() {
    if (!state || state.mode !== "raid" || typeof fetch !== "function") return;
    try {
      const q = `since=${encodeURIComponent(String(lastRaidFeedSeq || 0))}${TOKEN ? `&token=${encodeURIComponent(TOKEN)}` : ""}`;
      const resp = await fetch(`/api/game/raid/feed?${q}`);
      const d = await resp.json();
      if (!d || !d.ok) return;
      if (typeof d.latest_seq === "number" && d.latest_seq > lastRaidFeedSeq) {
        lastRaidFeedSeq = d.latest_seq;
      }
      if (d.raid) {
        RAID_STATE = d.raid;
        renderRaidMenuBanner();
        if (state && state.mode === "raid" && state.boss && !state.boss.isKent) {
          const srvHp = Math.max(0, d.raid.current_hp ?? state.boss.hp);
          const srvMax = Math.max(1, d.raid.max_hp || state.boss.max_hp || 500000);
          state.boss.hp = Math.min(state.boss.hp, srvHp);
          state.boss.max_hp = srvMax;
          state.boss.maxHp = srvMax;
          const bPct = Math.max(0, Math.min(100, (state.boss.hp / state.boss.max_hp) * 100));
          if ($("boss-hp-fill")) $("boss-hp-fill").style.width = `${bPct}%`;
          if ($("boss-hp-text")) $("boss-hp-text").textContent = `${state.boss.hp} / ${state.boss.max_hp}`;
        }
      }
      const hits = Array.isArray(d.hits) ? d.hits.slice(-4) : [];
      if (state && state.mode === "raid" && state.boss && !state.boss.isKent && hits.length) {
        hits.forEach((h, idx) => {
          setTimeout(() => playLiveRaiderHitAnim(h), idx * 360);
        });
      }
    } catch (_) {}
  }

  function startRaidFeedPolling() {
    stopRaidFeedPolling();
    if (typeof setInterval === "function") {
      raidFeedTimer = setInterval(pollRaidFeed, 2600);
    }
  }

  function stopRaidFeedPolling() {
    if (raidFeedTimer && typeof clearInterval === "function") {
      clearInterval(raidFeedTimer);
      raidFeedTimer = null;
    }
  }

  function syncBossRaidPhaseUI(b) {
    if (!b || b.isKent || !RAID_STATE) return;
    const maxHp = Math.max(1, RAID_STATE.max_hp || 500000);
    const curPh = getRaidPhase(RAID_STATE.current_hp, maxHp);
    if (curPh && curPh.phase !== b.phaseNum) {
      b.phaseNum = curPh.phase;
      b.stage = curPh.phase;
      if (curPh.art) {
        b.art = curPh.art;
        b.avatar = curPh.art;
      }
      b.subtitle = curPh.name;
      b.mechanic_desc = curPh.mech;
      b.mechanics = Array.isArray(curPh.mechanics) ? curPh.mechanics.slice() : [];
      b.barks = Array.isArray(curPh.barks) ? curPh.barks.slice() : [];
      b.moves = curPh.moves;
      b.moveIndex = 0;
      pickNextBossMove();
      logMsg(`Владосос перешёл в ${curPh.name}!`);
      enqueueRaidStoryUpTo(curPh.phase);
    }
  }

  function applyRaidBossDamage(actualDmg, hitOpts = {}) {
    if (!state || state.mode !== "raid" || !state.raid || !state.boss || state.boss.isKent || actualDmg <= 0) return;
    const prevRun = state.raid.runDamage || 0;
    const nextRun = prevRun + actualDmg;
    state.raid.runDamage = nextRun;
    const cap = (RAID_PARTICIPANT && RAID_PARTICIPANT.today_best_damage) || 0;
    const worldDmg = Math.max(0, nextRun - Math.max(prevRun, cap));
    if (worldDmg > 0) {
      state.boss.hp = Math.max(0, state.boss.hp - worldDmg);
      RAID_STATE.current_hp = Math.max(0, (RAID_STATE.current_hp ?? state.boss.maxHp) - worldDmg);
      syncBossRaidPhaseUI(state.boss);
    }
    postRaidHitToFeed(actualDmg, hitOpts);
  }

  function applyBossDamageAndSync(b, dmg, hitOpts = {}) {
    if (!b || dmg <= 0) return;
    state.totalDamage += dmg;
    if (state.mode === "raid" && state.raid && !b.isKent) {
      applyRaidBossDamage(dmg, hitOpts);
    } else {
      b.hp = Math.max(0, b.hp - dmg);
    }
  }

  let raidSyncInFlight = null;

  async function saveRaidRouletteSpinToServer(bonusId) {
    if (!TOKEN || !bonusId || typeof fetch !== "function") return;
    if (raidSyncInFlight) {
      try { await raidSyncInFlight; } catch (_) {}
    }
    try {
      const resp = await fetch("/api/game/raid/roulette", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          token: TOKEN,
          bonus_id: bonusId,
          card_levels: state ? state.cardLevels : {},
          extra_cards: (state && state.raid && state.raid.extraCards) || []
        })
      });
      const d = await resp.json();
      if (d && d.ok && d.participant) {
        RAID_PARTICIPANT = d.participant;
      }
    } catch (_) {}
  }

  function syncRaidToServer(runFinished = false) {
    const p = _doSyncRaidToServer(runFinished).finally(() => {
      if (raidSyncInFlight === p) raidSyncInFlight = null;
    });
    raidSyncInFlight = p;
    return p;
  }

  async function _doSyncRaidToServer(runFinished = false) {
    if (!state || state.mode !== "raid" || !state.raid || !TOKEN) return;
    try {
      const resp = await fetch("/api/game/raid/sync", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          token: TOKEN,
          run_damage: state.raid.runDamage || 0,
          kents_killed: state.raid.kentsKilled || 0,
          unlocked_pct: Math.max(0, 100 - (state.raid.kentsKilled || 0) * 5),
          run_finished: !!runFinished,
          card_levels: state.cardLevels || {},
          extra_cards: state.raid.extraCards || []
        })
      });
      const d = await resp.json();
      if (d && d.ok) {
        if (d.raid) RAID_STATE = d.raid;
        if (d.leaderboard) RAID_LEADERBOARD = d.leaderboard;
        if (d.participant) RAID_PARTICIPANT = d.participant;
        else if (typeof d.best_run_damage === "number") {
          RAID_PARTICIPANT = { ...(RAID_PARTICIPANT || {}), best_run_damage: d.best_run_damage };
        }
        renderRaidMenuBanner();
      }
    } catch (_) {}
  }

  async function startRaidRun() {
    if (!CONFIG || !CONFIG.raid_event) return;
    if (CONFIG.admin_settings && CONFIG.admin_settings.maintenance && !PLAYER.is_admin) return;
    await refreshRaidStateFromServer();
    if (RAID_STATE && RAID_STATE.active === false) {
      logMsg("Ивент сейчас отключён.");
      return;
    }
    if (RAID_STATE && (RAID_STATE.current_hp ?? 1) <= 0) {
      window.GameSFX.win();
      showRaidVictoryWithEpilogue();
      return;
    }
    clearSavedRun();
    window.GameSFX.click();
    const prog = (RAID_PARTICIPANT && RAID_PARTICIPANT.raid_progress) || {};
    const savedExtraCards = Array.isArray(prog.extra_cards) ? prog.extra_cards.filter((c) => CONFIG.cards && CONFIG.cards[c]) : [];
    const starterDeck = [...getStartingDeckList(false), ...savedExtraCards];
    const cardLevels = {};
    starterDeck.forEach((cid) => {
      const savedLv = prog.card_levels && prog.card_levels[cid];
      cardLevels[cid] = savedLv ? Math.max(1, Math.min(3, Number(savedLv))) : 1;
    });
    const baseBonuses = {
      max_hp: 0, dmg_pct: 0, crit: 0, energy: 0, turn_block: 0,
      lifesteal: 0, on_hit_poison: 0, ally_cd_reduce: 0, rage_mult: 0, ult_mult: 0,
      ...(prog.bonuses || {})
    };
    const rouletteHistory = Array.isArray(prog.roulette_history) ? prog.roulette_history.slice() : [];
    const heroMaxHp = CONFIG.hero.max_hp + (baseBonuses.max_hp || 0);
    const maxHp = Math.max(1, RAID_STATE.max_hp || 500000);
    const curHp = Math.max(0, RAID_STATE.current_hp ?? maxHp);
    const globalBracket = getRaidBracket(curHp, maxHp);
    const dbKents = (RAID_PARTICIPANT && RAID_PARTICIPANT.kents_killed) || 0;

    state = {
      mode: "raid",
      endlessWave: 1,
      stageIndex: 0,
      waveIndex: 0,
      score: 0,
      totalTurns: 0,
      totalDamage: 0,
      forceTutorial: false,
      deck: starterDeck,
      cardLevels,
      cardCooldowns: {},
      raid: {
        runDamage: 0,
        kentsKilled: dbKents,
        kentOrder: getPlayerKentOrder(),
        turnsOnVlad: 0,
        caughtUpMode: dbKents >= globalBracket,
        afterRewardTarget: "resume_vlad",
        _endAction: null,
        ritaUses: 0,
        allyIdleDmgPct: 0,
        lizaUsedThisTurn: false,
        ritaUsedThisTurn: false,
        rouletteHistory,
        extraCards: savedExtraCards.slice(),
        seenStory: Array.isArray(prog.seen_story) ? prog.seen_story.slice() : [],
        bonuses: baseBonuses
      },
      hero: {
        hp: heroMaxHp,
        maxHp: heroMaxHp,
        block: 0,
        energy: CONFIG.hero.energy_per_turn,
        maxEnergy: CONFIG.hero.energy_per_turn,
        rage: 0,
        reflectTurns: 0,
        poison: 0,
        burn: 0,
        vulnerableTurns: 0,
        depressionTurns: 0,
        cardTax: 0,
        healCut: false,
        energyPenaltyNext: 0,
        handPenaltyNext: 0,
        combo: 0,
        critBuffTurns: 0,
        critNextBonus: 0,
        berserkReady: false,
        synergy: { toxic: 0, attack: 0, guard: 0 },
        passiveUsed: false
      },
      allies: {
        liza: { cd: CONFIG.allies.liza.initial_cd ?? 1, uses: 0, ultReady: false },
        rita: { cd: CONFIG.allies.rita.initial_cd ?? 1, uses: 0, ultReady: false }
      },
      boss: null,
      drawPile: [],
      hand: [],
      discardPile: [],
      lockedCardIdx: -1,
      battleTurn: 0,
      busy: false
    };
    startRaidEncounter(dbKents < globalBracket);
    startRaidFeedPolling();
    if (RAID_PARTICIPANT && RAID_PARTICIPANT.trimmed_roulettes > 0) {
      logMsg(`Проверка рулетки: лишние баффы (${RAID_PARTICIPANT.trimmed_roulettes}) сняты до числа убитых кентов!`);
    }
    const targetStoryPhase = (dbKents < globalBracket) ? 0 : getRaidPhase(curHp, maxHp).phase;
    const missingSpins = Math.max(0, dbKents - rouletteHistory.length);
    if (missingSpins > 0) {
      state.busy = true;
      renderBattle();
      openRaidRoulette({
        catchupLeft: missingSpins,
        catchupTotal: missingSpins,
        onDone: () => {
          state.busy = false;
          state.hero.energy = state.hero.maxEnergy + (state.raid.bonuses.energy || 0);
          state.hero.block = state.raid.bonuses.turn_block || 0;
          renderBattle();
          enqueueRaidStoryUpTo(targetStoryPhase, () => openRaidTutorialIfFirst());
        }
      });
    } else {
      enqueueRaidStoryUpTo(targetStoryPhase, () => openRaidTutorialIfFirst());
    }
  }

  function getRaidTutKey() {
    const uid = (PLAYER && PLAYER.user_id) ? PLAYER.user_id : "guest";
    return `tanya_raid_tut_seen_${uid}`;
  }

  function getRaidStorySeenKey() {
    const uid = (PLAYER && PLAYER.user_id) ? PLAYER.user_id : "guest";
    return `tanya_raid_story_seen_${uid}`;
  }

  function getRaidStorySeenSet() {
    const out = new Set();
    try {
      const raw = localStorage.getItem(getRaidStorySeenKey());
      if (raw) {
        const arr = JSON.parse(raw);
        if (Array.isArray(arr)) arr.forEach((x) => { if (x) out.add(String(x)); });
      }
    } catch (_) {}
    const srv = RAID_PARTICIPANT && RAID_PARTICIPANT.raid_progress && RAID_PARTICIPANT.raid_progress.seen_story;
    if (Array.isArray(srv)) srv.forEach((x) => { if (x) out.add(String(x)); });
    if (state && state.raid && Array.isArray(state.raid.seenStory)) {
      state.raid.seenStory.forEach((x) => { if (x) out.add(String(x)); });
    }
    return out;
  }

  function markRaidStorySeen(key) {
    if (!key) return;
    const seen = getRaidStorySeenSet();
    seen.add(key);
    const list = Array.from(seen);
    if (state && state.raid) state.raid.seenStory = list;
    if (RAID_PARTICIPANT) {
      if (!RAID_PARTICIPANT.raid_progress) RAID_PARTICIPANT.raid_progress = {};
      RAID_PARTICIPANT.raid_progress.seen_story = list;
    }
    try {
      localStorage.setItem(getRaidStorySeenKey(), JSON.stringify(list));
    } catch (_) {}
    if (TOKEN && typeof fetch === "function") {
      fetch("/api/game/raid/roulette", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token: TOKEN, bonus_id: "", seen_story: list })
      }).catch(() => {});
    }
  }

  function enqueueRaidStoryUpTo(targetPhaseNum = 0, onDone = null) {
    const rev = CONFIG && CONFIG.raid_event;
    if (!rev || !rev.story) {
      if (onDone) onDone();
      return;
    }
    const order = Array.isArray(rev.story_order) && rev.story_order.length
      ? rev.story_order
      : ["intro", "phase_1", "phase_2", "phase_3", "phase_4", "phase_5"];
    const maxIdx = Math.min(order.length - 1, Math.max(0, Number(targetPhaseNum) || 0));
    const seen = getRaidStorySeenSet();
    const pending = [];
    for (let i = 0; i <= maxIdx; i++) {
      const k = order[i];
      if (k && rev.story[k] && !seen.has(k)) pending.push(k);
    }
    if (!pending.length) {
      if (onDone) onDone();
      return;
    }
    let pos = 0;
    const playNext = () => {
      if (pos >= pending.length) {
        if (onDone) onDone();
        return;
      }
      const key = pending[pos++];
      const isLast = pos >= pending.length;
      openStoryScene(rev.story[key], isLast ? "В БОЙ!" : "ДАЛЬШЕ →", () => {
        markRaidStorySeen(key);
        playNext();
      });
    };
    playNext();
  }

  function maybeSpawnEnemyBark(b, chance = 0.45) {
    if (!b || !Array.isArray(b.barks) || !b.barks.length) return;
    if (b._lastBarkTurn === state.battleTurn) return;
    if (Math.random() > chance) return;
    const layer = $("boss-float-layer");
    if (!layer) return;
    b._lastBarkTurn = state.battleTurn;
    const line = b.barks[Math.floor(Math.random() * b.barks.length)];
    const span = document.createElement("span");
    span.className = "float-num float-bark";
    span.textContent = `"${line}"`;
    span.style.left = "50%";
    span.style.transform = "translateX(-50%)";
    layer.appendChild(span);
    setTimeout(() => { if (typeof span.remove === "function") span.remove(); }, 4250);
  }

  function openRaidTutorialIfFirst() {
    try {
      if (localStorage.getItem(getRaidTutKey()) === "1") return;
    } catch (_) {}
    const modal = $("modal-raid-tut");
    if (modal) modal.classList.remove("hidden");
  }

  function closeRaidTutorial() {
    try {
      localStorage.setItem(getRaidTutKey(), "1");
    } catch (_) {}
    const modal = $("modal-raid-tut");
    if (modal) modal.classList.add("hidden");
  }

  function startRaidEncounter(summonKent = false) {
    const rev = CONFIG.raid_event;
    if (!summonKent && RAID_STATE && (RAID_STATE.current_hp ?? 1) <= 0) {
      finishRun(true);
      return;
    }
    const hadPrevKent = !!(state.boss && state.boss.isKent);
    if (summonKent) {
      const kents = rev.kents || [];
      const order = (state.raid.kentOrder && state.raid.kentOrder.length) ? state.raid.kentOrder : getPlayerKentOrder();
      const idx = order[(state.raid.kentsKilled || 0) % order.length] % kents.length;
      const k = kents[idx];
      state.boss = {
        id: k.id,
        name: k.name,
        rating: k.rating,
        rating_label: k.rating_label,
        stage: 1,
        waveIndex: 0,
        isCreep: true,
        isKent: true,
        isRaidBoss: false,
        art: k.art,
        avatar: k.art,
        subtitle: `${k.rating_label} · Кент Владососа`,
        mechanic_desc: k.mech,
        trait: k.desc,
        bio: k.desc,
        barks: Array.isArray(k.barks) ? k.barks.slice() : [],
        hp: k.max_hp,
        max_hp: k.max_hp,
        maxHp: k.max_hp,
        block: 0,
        poison: 0,
        burn: 0,
        weakTurns: 0,
        vulnTurns: 0,
        evadeTurns: 0,
        stunned: false,
        atkBonus: 0,
        moves: k.moves,
        moveIndex: 0,
        nextMove: null,
        score_reward: 120
      };
    } else {
      const b = rev.boss;
      const maxHp = Math.max(1, RAID_STATE.max_hp || 500000);
      const curHp = Math.max(0, RAID_STATE.current_hp ?? maxHp);
      const ph = getRaidPhase(curHp, maxHp);
      state.raid.turnsOnVlad = 0;
      state.raid.caughtUpMode = (state.raid.kentsKilled || 0) >= getRaidBracket(curHp, maxHp);
      state.boss = {
        id: b.id,
        name: b.name,
        rating: 20,
        rating_label: b.rating_label,
        stage: ph.phase,
        waveIndex: 0,
        isCreep: false,
        isKent: false,
        isRaidBoss: true,
        antistun: !!b.antistun,
        stunImmuneTurns: 0,
        phaseNum: ph.phase,
        art: ph.art || b.art,
        avatar: ph.art || b.art,
        subtitle: ph.name,
        mechanic_desc: ph.mech,
        mechanics: Array.isArray(ph.mechanics) ? ph.mechanics.slice() : [],
        trait: b.bio,
        bio: b.bio,
        barks: Array.isArray(ph.barks) ? ph.barks.slice() : [],
        hp: curHp,
        max_hp: maxHp,
        maxHp: maxHp,
        block: (ph.mechanics || []).some((m) => m.id === "p1_start_shield")
          ? ((ph.mechanics.find((m) => m.id === "p1_start_shield") || {}).val || 24)
          : 0,
        poison: 0,
        burn: 0,
        weakTurns: 0,
        vulnTurns: 0,
        evadeTurns: 0,
        stunned: false,
        atkBonus: 0,
        moves: ph.moves,
        moveIndex: 0,
        nextMove: null,
        score_reward: 500
      };
    }

    if (hadPrevKent && !summonKent && state.hero) {
      state.hero.poison = 0;
      state.hero.burn = 0;
      state.hero.vulnerableTurns = 0;
      state.hero.depressionTurns = 0;
      state.hero.cardTax = 0;
      state.hero.healCut = false;
      state.hero.energyPenaltyNext = 0;
      state.hero.handPenaltyNext = 0;
      state.hero.combo = 0;
      state.hero.critBuffTurns = 0;
      state.hero.critNextBonus = 0;
      state.hero.berserkReady = false;
      state.hero.reflectTurns = 0;
    }
    if (state.raid) {
      state.raid.lizaUsedThisTurn = false;
      state.raid.ritaUsedThisTurn = false;
      state.raid._endAction = null;
    }
    state.battleTurn = 1;
    state.totalTurns += 1;
    state.busy = false;
    selectedHandIdx = null;
    previewingUlt = false;
    state.lockedCardIdx = -1;
    state.hero.block = state.raid.bonuses.turn_block || 0;
    state.hero.energy = state.hero.maxEnergy + (state.raid.bonuses.energy || 0);
    state.drawPile = shuffle([...state.deck]);
    state.hand = [];
    state.discardPile = [];
    drawCards(4);
    pickNextBossMove();
    $("boss-poop-stamp").classList.add("hidden");
    showScreen("battle");
    renderBattle();
    if (summonKent) {
      logMsg(`Владосос призвал шестёрку: ${state.boss.name}! Победи его, чтобы крутить рулетку и выбрать карту!`);
    } else if (!state.raid.caughtUpMode) {
      const rem = Math.max(1, getRaidBracket(RAID_STATE.current_hp, RAID_STATE.max_hp) - (state.raid.kentsKilled || 0));
      logMsg(`РЕЙД: Владосос (${state.boss.subtitle})! Осталось непобитых кентов: ${rem} (5 ходов до следующего).`);
    } else {
      logMsg(`РЕЙД: Владосос (${state.boss.subtitle})!`);
    }
  }

  function openRaidRoulette({ catchupLeft = 0, catchupTotal = 0, onDone = null } = {}) {
    const bonuses = (CONFIG && CONFIG.raid_event && CONFIG.raid_event.roulette_bonuses) || [];
    const modal = $("roulette-modal");
    const track = $("roulette-track");
    const resBox = $("roulette-result");
    const defaultAfter = () => {
      if (RAID_STATE && (RAID_STATE.current_hp ?? 1) <= 0) {
        finishRun(true);
        return;
      }
      state.raid.afterRewardTarget = "vlad";
      openRewardScreen({ isCreep: true, name: "Кент повержен!", rating: 0 }, 0);
    };
    const finishCb = onDone || defaultAfter;
    if (!modal || !track || !bonuses.length) {
      finishCb();
      return;
    }
    if ($("roulette-tag")) {
      $("roulette-tag").textContent = catchupLeft > 0
        ? "ПРОВЕРКА РУЛЕТКИ · ДОКРУТКА ЗА КЕНТОВ"
        : "КЕНТ ПОВЕРЖЕН · РУЛЕТКА БОНУСОВ";
    }
    if ($("roulette-title")) {
      $("roulette-title").textContent = catchupLeft > 0
        ? `ДОКРУТКА РУЛЕТКИ (${catchupTotal - catchupLeft + 1}/${catchupTotal})`
        : "КРУТИМ БАРАБАН";
    }
    resBox.classList.add("hidden");
    track.innerHTML = "";
    track.style.transition = "none";
    track.style.transform = "translateX(0px)";

    const winIdx = 22;
    const winner = bonuses[Math.floor(Math.random() * bonuses.length)];
    for (let i = 0; i < 28; i++) {
      const b = (i === winIdx) ? winner : bonuses[Math.floor(Math.random() * bonuses.length)];
      const item = document.createElement("div");
      item.className = `roulette-item ${i === winIdx ? "is-win" : ""}`;
      item.innerHTML = `<strong>${escHtml(b.name)}</strong>`;
      track.appendChild(item);
    }

    modal.classList.remove("hidden");
    const itemW = 118;
    const targetX = -(winIdx * itemW - 110);
    setTimeout(() => {
      sfx("cardSelect");
      track.style.transition = "transform 2.4s cubic-bezier(0.12, 0.85, 0.18, 1)";
      track.style.transform = `translateX(${targetX}px)`;
    }, 40);

    setTimeout(() => {
      sfx("win");
      const rb = state.raid.bonuses;
      if (!Array.isArray(state.raid.rouletteHistory)) state.raid.rouletteHistory = [];
      state.raid.rouletteHistory.push(winner.id);
      if (winner.stat === "max_hp") {
        rb.max_hp = (rb.max_hp || 0) + winner.val;
        state.hero.maxHp += winner.val;
        state.hero.hp = Math.min(state.hero.maxHp, state.hero.hp + winner.val);
      } else {
        rb[winner.stat] = (rb[winner.stat] || 0) + winner.val;
      }
      saveRaidRouletteSpinToServer(winner.id);
      if ($("roulette-win-name")) $("roulette-win-name").textContent = winner.name;
      if ($("roulette-win-desc")) $("roulette-win-desc").textContent = winner.desc;
      resBox.classList.remove("hidden");
      $("btn-roulette-claim").onclick = () => {
        sfx("click");
        modal.classList.add("hidden");
        if (catchupLeft > 1) {
          openRaidRoulette({ catchupLeft: catchupLeft - 1, catchupTotal, onDone: finishCb });
        } else {
          finishCb();
        }
      };
    }, 2500);
  }

  function startEncounter(stageIdx, waveIndex = 0) {
    const isEndless = state.mode === "endless";
    let stageTpl = CONFIG.bosses[stageIdx];
    let isCreep = false;
    let tpl = stageTpl;

    if (isEndless) {
      const allWaves = [];
      CONFIG.bosses.forEach((b) => {
        (b.creeps || []).forEach((cr) => allWaves.push({ stageTpl: b, isCreep: true, tpl: cr }));
        allWaves.push({ stageTpl: b, isCreep: false, tpl: b });
      });
      const wave = state.endlessWave || 1;
      const pick = allWaves[(wave - 1) % allWaves.length];
      stageTpl = pick.stageTpl;
      isCreep = pick.isCreep;
      const hpScale = 1 + (wave - 1) * 0.14;
      const dmgScale = 1 + (wave - 1) * 0.08;
      const scoreScale = 1 + (wave - 1) * 0.15;
      tpl = {
        ...pick.tpl,
        max_hp: Math.max(10, Math.round(pick.tpl.max_hp * hpScale)),
        score_reward: Math.round((pick.tpl.score_reward || 60) * scoreScale),
        moves: (pick.tpl.moves || []).map((m) => ({
          ...m,
          dmg: m.dmg > 0 ? Math.max(1, Math.round(m.dmg * dmgScale)) : 0,
          block: m.block > 0 ? Math.round(m.block * dmgScale) : 0
        })),
        phase2: pick.tpl.phase2 ? {
          ...pick.tpl.phase2,
          shield: Math.round((pick.tpl.phase2.shield || 0) * dmgScale),
          extra_move: pick.tpl.phase2.extra_move ? {
            ...pick.tpl.phase2.extra_move,
            dmg: pick.tpl.phase2.extra_move.dmg > 0 ? Math.round(pick.tpl.phase2.extra_move.dmg * dmgScale) : 0,
            block: pick.tpl.phase2.extra_move.block > 0 ? Math.round(pick.tpl.phase2.extra_move.block * dmgScale) : 0
          } : null
        } : null
      };
    } else {
      const creeps = stageTpl.creeps || [];
      isCreep = waveIndex < creeps.length;
      tpl = isCreep ? creeps[waveIndex] : stageTpl;
    }

    state.stageIndex = stageIdx;
    state.waveIndex = waveIndex;
    state.pendingReward = null;
    if (!state.cardCooldowns) state.cardCooldowns = {};
    if (state.raid) {
      state.raid.lizaUsedThisTurn = false;
      state.raid.ritaUsedThisTurn = false;
    }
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
    state.hero.depressionTurns = 0;
    state.hero.cardTax = 0;
    state.hero.healCut = false;
    state.hero.energyPenaltyNext = 0;
    state.hero.handPenaltyNext = 0;
    state.hero.reflectTurns = 0;
    state.hero.combo = 0;
    state.hero.critBuffTurns = 0;
    state.hero.critNextBonus = 0;
    state.hero.berserkReady = false;
    state.hero.synergy = { toxic: 0, attack: 0, guard: 0 };
    state.hero.energy = state.hero.maxEnergy;
    if (waveIndex === 0) state.hero.passiveUsed = false;

    if (stageIdx > 0 && waveIndex === 0) {
      state.allies.liza.cd = Math.max(0, state.allies.liza.cd - 1);
      state.allies.rita.cd = Math.max(0, state.allies.rita.cd - 1);
    } else if (stageIdx === 0 && waveIndex === 0) {
      state.allies.liza.cd = CONFIG.allies.liza.initial_cd ?? 1;
      state.allies.rita.cd = CONFIG.allies.rita.initial_cd ?? 1;
    }

    const creepMech = tpl.mechanic || null;
    state.boss = {
      ...tpl,
      moves: (tpl.moves || []).map((m) => ({ ...m })),
      phase2Cfg: !isCreep && tpl.phase2 ? tpl.phase2 : null,
      mechanic: creepMech,
      isCreep,
      waveIndex,
      stage: stageTpl.stage,
      rating: stageTpl.rating,
      hp: tpl.max_hp,
      block: (creepMech && creepMech.id === "start_shield") ? (creepMech.val || 6) : 0,
      atkBonus: 0,
      tempAtkBonus: (creepMech && creepMech.id === "haste_turn1") ? (creepMech.val || 3) : 0,
      poison: 0,
      weakTurns: 0,
      vulnTurns: 0,
      evadeTurns: (creepMech && creepMech.id === "evade_start") ? (creepMech.val || 2) : 0,
      reflectTurns: 0,
      poisonOnHitUsed: false,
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

    const headerLabel = isCreep ? `${tpl.name} (${tpl.subtitle})` : `${tpl.name} (${tpl.rating}/10)`;
    logMsg(`${headerLabel}: ${tpl.intro}`);
    showScreen("battle");
    renderBattle();
    saveRunProgress();

    if (isEndless) return;

    // На кнопке "ОБУЧЕНИЕ" сразу стартует живой интерактивный разбор первого боя
    if (stageIdx === 0 && waveIndex === 0 && state.forceTutorial) {
      state.forceTutorial = false;
      openTutorial(0);
      return;
    }

    // В начале каждой волны: пролог/шестёрка -> вторая шестёрка -> выход босса этапа
    const story = CONFIG.story || {};
    let scene = null;
    if (stageIdx === 0 && waveIndex === 0) {
      const prol = story.prologue;
      const creep1 = story.creeps && story.creeps[tpl.id];
      const mergedLines = [
        ...((prol && prol.lines) || []),
        ...((creep1 && creep1.lines) || [])
      ];
      if (mergedLines.length) {
        scene = {
          tag: (prol && prol.tag) || "ПРОЛОГ · VHS·94",
          title: (prol && prol.title) || "Сходка у Немировича 147",
          lines: mergedLines
        };
      }
    } else if (isCreep) {
      scene = (story.creeps && story.creeps[tpl.id]) || null;
    } else {
      scene = (story.chapters && story.chapters[stageTpl.id]) || null;
    }

    if (scene && scene.lines && scene.lines.length) {
      openStoryScene(scene, "В БОЙ!", () => {
        if (stageIdx === 0 && waveIndex === 0 && !hasSeenTutorial()) {
          openTutorial(0);
        }
      });
    } else if (stageIdx === 0 && waveIndex === 0 && !hasSeenTutorial()) {
      openTutorial(0);
    }
  }

  function sortHandCards() {
    if (!state || !Array.isArray(state.hand) || uiPrefs.handSort === "none") return;
    const lockedId = (state.lockedCardIdx >= 0 && state.lockedCardIdx < state.hand.length)
      ? state.hand[state.lockedCardIdx]
      : null;
    const typeOrder = { attack: 0, debuff: 1, defense: 2, support: 3, heal: 4 };
    state.hand.sort((a, b) => {
      const ca = getCardView(a);
      const cb = getCardView(b);
      if (uiPrefs.handSort === "cost_desc") {
        const diff = getCardCost(cb) - getCardCost(ca);
        if (diff !== 0) return diff;
      } else if (uiPrefs.handSort === "cost_asc") {
        const diff = getCardCost(ca) - getCardCost(cb);
        if (diff !== 0) return diff;
      } else if (uiPrefs.handSort === "type") {
        const ta = typeOrder[ca.type] ?? 9;
        const tb = typeOrder[cb.type] ?? 9;
        if (ta !== tb) return ta - tb;
        const diff = getCardCost(cb) - getCardCost(ca);
        if (diff !== 0) return diff;
      }
      return String(a).localeCompare(String(b));
    });
    state.lockedCardIdx = lockedId ? state.hand.indexOf(lockedId) : -1;
  }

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
  updateContinueButton();
  window.addEventListener("beforeunload", saveRunProgress);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") saveRunProgress();
  });
  $("btn-tutorial").onclick = () => {
    window.GameSFX.click();
    startNewRun(true);
  };
  $("btn-story").onclick = () => {
    window.GameSFX.click();
    renderStoryChronicle();
    showScreen("story");
  };
  if ($("btn-watch-intro")) {
    $("btn-watch-intro").onclick = () => {
      sfx("click");
      openIntroVideo(true);
    };
  }
  if ($("btn-intro-play-tap")) {
    $("btn-intro-play-tap").onclick = () => {
      const vid = $("intro-video");
      const tapGate = $("intro-tap-gate");
      if (tapGate) tapGate.classList.add("hidden");
      syncIntroVolume();
      if (vid && typeof vid.play === "function") {
        try { vid.play().catch(() => closeIntroVideo()); } catch (_) { closeIntroVideo(); }
      }
    };
  }
  if ($("btn-intro-mute")) {
    $("btn-intro-mute").onclick = () => {
      const vid = $("intro-video");
      if (!vid) return;
      try {
        vid.muted = !vid.muted;
        if (!vid.muted && vid.volume <= 0) vid.volume = 0.65;
      } catch (_) {}
      $("btn-intro-mute").textContent = vid.muted ? "ЗВУК: ВЫКЛ" : "ЗВУК: ВКЛ";
    };
  }
  if ($("btn-intro-skip")) $("btn-intro-skip").onclick = () => { sfx("unlockAudio"); sfx("click"); closeIntroVideo(); };
  if ($("btn-intro-gate-skip")) $("btn-intro-gate-skip").onclick = () => { sfx("unlockAudio"); sfx("click"); closeIntroVideo(); };
  $("btn-dossier").onclick = () => { window.GameSFX.click(); showScreen("dossier"); };

  $("btn-story-next").onclick = () => {
    sfx("storyNext");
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
      const r = await fetchWithTimeout("/api/game/leaderboard", {}, 8000);
      const d = await r.json();
      if (d.ok) {
        LEADERBOARD = d.leaderboard;
        if (d.endless_leaderboard) ENDLESS_LEADERBOARD = d.endless_leaderboard;
        if (d.raid) RAID_STATE = d.raid;
        if (d.raid_leaderboard) RAID_LEADERBOARD = d.raid_leaderboard;
        if (d.total_players) TOTAL_PLAYERS = d.total_players;
        renderRaidMenuBanner();
      }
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
  document.querySelectorAll("#story-tabs .db-filter-btn").forEach((btn) => {
    btn.onclick = () => {
      window.GameSFX.click();
      storyTab = btn.dataset.storyTab || "main";
      renderStoryChronicle();
    };
  });
  document.querySelectorAll("#dossier-tabs .db-filter-btn").forEach((btn) => {
    btn.onclick = () => {
      window.GameSFX.click();
      dossierTab = btn.dataset.dossierTab || "main";
      renderDossier();
    };
  });

  $("btn-ally-liza").onclick = () => openAllyModal("liza");
  $("btn-ally-rita").onclick = () => openAllyModal("rita");
  if ($("btn-close-raid-tut")) $("btn-close-raid-tut").onclick = () => { sfx("click"); closeRaidTutorial(); };
  if ($("btn-raid-tut-go")) $("btn-raid-tut-go").onclick = () => { sfx("click"); closeRaidTutorial(); };
  if ($("btn-raid-bonuses")) $("btn-raid-bonuses").onclick = () => { sfx("click"); openRaidBonusesModal(); };
  if ($("btn-close-raid-bonuses")) $("btn-close-raid-bonuses").onclick = () => { sfx("click"); $("modal-raid-bonuses").classList.add("hidden"); };
  if ($("btn-close-raid-bonuses-ok")) $("btn-close-raid-bonuses-ok").onclick = () => { sfx("click"); $("modal-raid-bonuses").classList.add("hidden"); };
  if ($("btn-close-raid-victory")) {
    $("btn-close-raid-victory").onclick = () => {
      sfx("click");
      closeRaidVictoryModal();
      showScreen("menu");
    };
  }
  $("btn-close-ally").onclick = () => {
    $("modal-ally").classList.add("hidden");
    if (tutActive) positionTutorialUI();
  };
  $("boss-portrait-box").onclick = () => {
    if (!state || !state.boss) return;
    window.GameSFX.click();
    openEnemyModal(state.boss);
  };
  $("boss-name-row").onclick = () => {
    if (!state || !state.boss) return;
    window.GameSFX.click();
    openEnemyModal(state.boss);
  };
  $("btn-close-enemy").onclick = () => $("modal-enemy").classList.add("hidden");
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
    sfx("cardCancel");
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

  $("btn-play-again").onclick = () => {
    if (state && state.mode === "raid") startRaidRun();
    else if (state && state.mode === "endless") startEndlessRun();
    else startNewRun(false);
  };
  $("btn-end-to-top").onclick = () => {
    lbTab = (state && state.mode === "raid") ? "raid" : (state && state.mode === "endless") ? "endless" : "global";
    renderLeaderboard();
    showScreen("leaderboard");
  };
  $("btn-share-score").onclick = () => {
    const modeName = (state && state.mode === "raid")
      ? "Рейд: Владосос"
      : (state && state.mode === "endless")
        ? `Бесконечный режим (волна ${state.endlessWave || 1})`
        : "Сюжет";
    const valTxt = (state && state.mode === "raid" && state.raid)
      ? `${(state.raid.runDamage || 0).toLocaleString("ru-RU")} урона`
      : `${state ? state.score : 0} очков`;
    const shareText = `Таня vs Бывшие · ${modeName}: ${valTxt}! Попробуй побить мой рекорд:`;
    const shareUrl = `https://t.me/share/url?url=${encodeURIComponent("https://t.me/Ga4iGnida_bot")}&text=${encodeURIComponent(shareText)}`;
    if (window.Telegram && window.Telegram.WebApp && typeof window.Telegram.WebApp.openTelegramLink === "function") {
      window.Telegram.WebApp.openTelegramLink(shareUrl);
    } else if (window.TelegramGameProxy && typeof window.TelegramGameProxy.shareScore === "function") {
      window.TelegramGameProxy.shareScore();
    } else if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      navigator.clipboard.writeText(`${shareText} https://t.me/Ga4iGnida_bot`).catch(() => {});
      alert(`Результат скопирован: ${valTxt}`);
    } else {
      alert(`Твой результат (${modeName}): ${valTxt}`);
    }
  };

  window.addEventListener("resize", () => {
    syncSettingsUI();
    if (tutActive) positionTutorialUI();
  });
  window.addEventListener("DOMContentLoaded", init);
})();
