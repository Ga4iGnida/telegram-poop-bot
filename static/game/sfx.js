// 90s VHS Dendy WebAudio: фоновый чиптюн-секвенсер + разнообразные многослойные SFX
window.GameSFX = (() => {
  const AUDIO_STORAGE_KEY = "tanya_audio_prefs_v1";

  let ctx = null;
  let masterEnabled = true;
  let sfxVolume = 0.75;
  let musicVolume = 0.45;
  let musicMood = "menu"; // "menu" | "battle" | "boss" | "victory"

  let sfxGainNode = null;
  let musicGainNode = null;
  let musicFilterNode = null;
  let noiseBuffer = null;

  let schedulerId = null;
  let nextStepTime = 0;
  let stepIndex = 0;
  let hitCombo = 0;
  let unlocked = false;
  let mutedByVideo = false;

  function loadAudioPrefs() {
    try {
      const raw = window.localStorage && window.localStorage.getItem(AUDIO_STORAGE_KEY);
      if (!raw) return;
      const p = JSON.parse(raw);
      if (typeof p.enabled === "boolean") masterEnabled = p.enabled;
      if (typeof p.sfxVolume === "number") sfxVolume = Math.max(0, Math.min(1, p.sfxVolume));
      if (typeof p.musicVolume === "number") musicVolume = Math.max(0, Math.min(1, p.musicVolume));
    } catch (_) {}
  }

  function saveAudioPrefs() {
    try {
      if (window.localStorage) {
        window.localStorage.setItem(
          AUDIO_STORAGE_KEY,
          JSON.stringify({ enabled: masterEnabled, sfxVolume, musicVolume })
        );
      }
    } catch (_) {}
  }

  loadAudioPrefs();

  function buildNoiseBuffer(ac) {
    if (noiseBuffer) return noiseBuffer;
    const len = Math.floor(ac.sampleRate * 0.4);
    const buf = ac.createBuffer(1, len, ac.sampleRate);
    const data = buf.getChannelData(0);
    for (let i = 0; i < len; i++) {
      data[i] = Math.random() * 2 - 1;
    }
    noiseBuffer = buf;
    return buf;
  }

  function syncBusGains() {
    if (!ctx) return;
    const now = ctx.currentTime;
    const active = masterEnabled && !document.hidden && !mutedByVideo;
    if (sfxGainNode) {
      sfxGainNode.gain.setTargetAtTime(active ? sfxVolume : 0, now, 0.015);
    }
    if (musicGainNode) {
      musicGainNode.gain.setTargetAtTime(active ? musicVolume * 0.24 : 0, now, 0.04);
    }
    if (musicFilterNode) {
      const cutoff = musicMood === "boss" ? 3100 : musicMood === "battle" ? 2600 : 1950;
      musicFilterNode.frequency.setTargetAtTime(cutoff, now, 0.08);
    }
  }

  function ensureCtx() {
    if (!ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      ctx = new AC();
      sfxGainNode = ctx.createGain();
      musicGainNode = ctx.createGain();
      musicFilterNode = ctx.createBiquadFilter();
      musicFilterNode.type = "lowpass";
      musicFilterNode.frequency.value = 2200;
      musicFilterNode.Q.value = 0.7;

      sfxGainNode.connect(ctx.destination);
      musicGainNode.connect(musicFilterNode);
      musicFilterNode.connect(ctx.destination);
      syncBusGains();
    }
    if (ctx.state === "suspended") {
      ctx.resume().catch(() => {});
    }
    return ctx;
  }

  function toneAt(ac, dest, when, freq, dur, type = "square", peak = 0.08, slideTo = null) {
    if (!ac || !dest || freq <= 0) return;
    try {
      const osc = ac.createOscillator();
      const gain = ac.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, when);
      if (slideTo && slideTo > 0) {
        osc.frequency.exponentialRampToValueAtTime(slideTo, when + dur);
      }
      gain.gain.setValueAtTime(0.0001, when);
      gain.gain.linearRampToValueAtTime(Math.max(0.0005, peak), when + Math.min(0.012, dur * 0.2));
      gain.gain.exponentialRampToValueAtTime(0.0005, when + dur);
      osc.connect(gain);
      gain.connect(dest);
      osc.onended = () => {
        try { osc.disconnect(); gain.disconnect(); } catch (_) {}
      };
      osc.start(when);
      osc.stop(when + dur + 0.02);
    } catch (_) {}
  }

  function noiseAt(ac, dest, when, dur, peak = 0.06, filterFreq = 1800, filterType = "bandpass") {
    if (!ac || !dest) return;
    try {
      const src = ac.createBufferSource();
      src.buffer = buildNoiseBuffer(ac);
      const flt = ac.createBiquadFilter();
      flt.type = filterType;
      flt.frequency.setValueAtTime(filterFreq, when);
      const gain = ac.createGain();
      gain.gain.setValueAtTime(Math.max(0.0005, peak), when);
      gain.gain.exponentialRampToValueAtTime(0.0005, when + dur);
      src.connect(flt);
      flt.connect(gain);
      gain.connect(dest);
      src.start(when);
      src.stop(when + dur + 0.02);
    } catch (_) {}
  }

  function sfxTone(delaySec, freq, dur, type = "square", peak = 0.08, slideTo = null) {
    if (!masterEnabled || sfxVolume <= 0) return;
    const ac = ensureCtx();
    if (!ac || !sfxGainNode) return;
    toneAt(ac, sfxGainNode, ac.currentTime + delaySec, freq, dur, type, peak, slideTo);
  }

  function sfxNoise(delaySec, dur, peak = 0.07, filterFreq = 1600, filterType = "bandpass") {
    if (!masterEnabled || sfxVolume <= 0) return;
    const ac = ensureCtx();
    if (!ac || !sfxGainNode) return;
    noiseAt(ac, sfxGainNode, ac.currentTime + delaySec, dur, peak, filterFreq, filterType);
  }

  function jitter(base, pct = 0.06) {
    return base * (1 + (Math.random() * 2 - 1) * pct);
  }

  // --- 8-bit 90s Chiptune Music Sequencer (Am - F - C - G / Dm - Am - E7 - Am) ---
  // MIDI -> Hz
  function midiHz(m) {
    return 440 * Math.pow(2, (m - 69) / 12);
  }

  // 8 тактов x 8 восьмых шагов = 64 шага
  const CHORD_BARS = [
    // Bar 0-3 (Am, F, C, G)
    { bass: [45, 45, 52, 45, 45, 57, 52, 45], arp: [57, 60, 64, 69, 64, 60, 64, 69] },
    { bass: [41, 41, 48, 41, 41, 53, 48, 41], arp: [53, 57, 60, 65, 60, 57, 60, 65] },
    { bass: [48, 48, 55, 48, 48, 60, 55, 48], arp: [60, 64, 67, 72, 67, 64, 67, 72] },
    { bass: [43, 43, 50, 43, 43, 55, 50, 43], arp: [55, 59, 62, 67, 62, 59, 62, 67] },
    // Bar 4-7 (Dm, Am, E7, Am)
    { bass: [50, 50, 57, 50, 50, 62, 57, 50], arp: [62, 65, 69, 74, 69, 65, 69, 74] },
    { bass: [45, 45, 52, 45, 45, 57, 52, 45], arp: [57, 60, 64, 69, 64, 60, 64, 69] },
    { bass: [40, 40, 47, 40, 40, 52, 47, 44], arp: [52, 56, 59, 62, 59, 56, 59, 64] },
    { bass: [45, 45, 52, 45, 45, 52, 48, 43], arp: [57, 60, 64, 69, 64, 60, 64, 67] },
  ];

  // Nostalgic 90s Soviet Dendy / Post-punk lead melody (0 = rest)
  const LEAD_A = [
    69, 0, 72, 71, 69, 0, 64, 0,
    65, 0, 69, 67, 65, 0, 64, 0,
    64, 0, 67, 65, 64, 0, 60, 0,
    62, 64, 67, 0, 64, 62, 59, 0,
    74, 0, 72, 74, 76, 0, 69, 0,
    72, 0, 71, 69, 67, 0, 64, 0,
    68, 0, 64, 68, 71, 0, 69, 68,
    69, 0, 64, 0, 57, 0, 0, 0,
  ];

  const LEAD_BOSS = [
    69, 69, 72, 69, 76, 0, 74, 72,
    69, 69, 72, 69, 77, 0, 76, 74,
    72, 72, 76, 72, 79, 0, 76, 74,
    71, 74, 71, 67, 64, 67, 71, 0,
    74, 74, 77, 74, 81, 0, 79, 77,
    76, 72, 69, 72, 76, 0, 74, 72,
    71, 68, 64, 68, 71, 74, 76, 74,
    72, 71, 69, 64, 69, 0, 0, 0,
  ];

  function stepDurationSec() {
    const bpm = musicMood === "boss" ? 124 : musicMood === "battle" ? 114 : 98;
    return 60 / bpm / 2; // восьмая нота
  }

  function scheduleMusicStep(ac, s, when, stepDur) {
    if (!masterEnabled || musicVolume <= 0 || document.hidden || !musicGainNode) return;
    const barIdx = Math.floor(s / 8) % CHORD_BARS.length;
    const sub = s % 8;
    const bar = CHORD_BARS[barIdx];

    // 1. Бас (Triangle)
    const bassNote = bar.bass[sub];
    if (bassNote) {
      toneAt(ac, musicGainNode, when, midiHz(bassNote), stepDur * 0.85, "triangle", 0.34);
    }

    // 2. Арпеджио (Soft square)
    const arpNote = bar.arp[sub];
    if (arpNote && (musicMood !== "menu" || sub % 2 === 0)) {
      toneAt(ac, musicGainNode, when, midiHz(arpNote), stepDur * 0.55, "square", musicMood === "menu" ? 0.08 : 0.11);
    }

    // 3. Ведущая мелодия
    const leadTable = musicMood === "boss" ? LEAD_BOSS : LEAD_A;
    const leadMidi = leadTable[s % leadTable.length];
    if (leadMidi > 0) {
      const wave = musicMood === "boss" ? "sawtooth" : "square";
      const dur = musicMood === "menu" ? stepDur * 1.4 : stepDur * 1.15;
      const peak = musicMood === "menu" ? 0.11 : 0.15;
      toneAt(ac, musicGainNode, when, midiHz(leadMidi), dur, wave, peak);
    }

    // 4. Барабаны (в бою полная ритм-секция, в меню лёгкий хэт/пульс)
    if (musicMood === "battle" || musicMood === "boss") {
      if (sub === 0 || sub === 4 || (musicMood === "boss" && sub === 6)) {
        toneAt(ac, musicGainNode, when, 132, 0.08, "sine", 0.36, 40);
      }
      if (sub === 2 || sub === 6) {
        noiseAt(ac, musicGainNode, when, 0.075, 0.16, 1600, "highpass");
      } else if (sub % 2 === 1) {
        noiseAt(ac, musicGainNode, when, 0.025, 0.07, 5200, "highpass");
      }
    } else if (sub % 4 === 0) {
      noiseAt(ac, musicGainNode, when, 0.02, 0.035, 4800, "highpass");
    }
  }

  function startMusicLoop() {
    if (schedulerId || !masterEnabled || musicVolume <= 0) return;
    const ac = ensureCtx();
    if (!ac) return;
    nextStepTime = Math.max(ac.currentTime + 0.05, nextStepTime || 0);
    schedulerId = window.setInterval(() => {
      if (!ctx || ctx.state !== "running" || !masterEnabled || musicVolume <= 0 || document.hidden) {
        return;
      }
      const lookahead = ctx.currentTime + 0.18;
      while (nextStepTime < lookahead) {
        const dur = stepDurationSec();
        scheduleMusicStep(ctx, stepIndex, nextStepTime, dur);
        nextStepTime += dur;
        stepIndex = (stepIndex + 1) % 64;
      }
    }, 55);
  }

  function unlockAudio() {
    if (!unlocked) unlocked = true;
    const ac = ensureCtx();
    if (ac && masterEnabled && musicVolume > 0) {
      startMusicLoop();
    }
  }

  if (typeof window !== "undefined" && typeof document !== "undefined") {
    const onFirstGesture = () => {
      unlockAudio();
    };
    window.addEventListener("pointerdown", onFirstGesture, { passive: true });
    window.addEventListener("keydown", onFirstGesture, { passive: true });
    document.addEventListener("visibilitychange", () => syncBusGains());
  }

  return {
    unlockAudio,
    toggle() {
      masterEnabled = !masterEnabled;
      saveAudioPrefs();
      syncBusGains();
      if (masterEnabled && unlocked && musicVolume > 0) startMusicLoop();
      return masterEnabled;
    },
    isEnabled() {
      return masterEnabled;
    },
    setSfxVolume(vol) {
      sfxVolume = Math.max(0, Math.min(1, Number(vol) || 0));
      saveAudioPrefs();
      syncBusGains();
      return sfxVolume;
    },
    getSfxVolume() {
      return sfxVolume;
    },
    setMusicVolume(vol) {
      musicVolume = Math.max(0, Math.min(1, Number(vol) || 0));
      saveAudioPrefs();
      syncBusGains();
      if (musicVolume > 0 && masterEnabled && unlocked) startMusicLoop();
      return musicVolume;
    },
    getMusicVolume() {
      return musicVolume;
    },
    setMusicMood(mood) {
      if (mood === musicMood) return;
      musicMood = mood || "menu";
      syncBusGains();
    },
    setMutedByVideo(flag) {
      mutedByVideo = !!flag;
      syncBusGains();
    },

    // --- Разнообразные SFX для каждого действия ---
    click() {
      const f = jitter(420, 0.08);
      sfxTone(0, f, 0.04, "triangle", 0.055, f * 0.65);
    },
    cardSelect() {
      const f = jitter(520, 0.06);
      sfxNoise(0, 0.035, 0.03, 2400, "bandpass");
      sfxTone(0.005, f, 0.055, "triangle", 0.05, f * 1.28);
    },
    cardCancel() {
      sfxTone(0, 320, 0.055, "triangle", 0.045, 200);
    },
    deal() {
      [0, 0.05, 0.1, 0.15].forEach((d, idx) => {
        sfxNoise(d, 0.035, 0.028, 2000 + idx * 350, "bandpass");
        sfxTone(d, 380 + idx * 65, 0.035, "sine", 0.025);
      });
    },
    hit() {
      hitCombo = (hitCombo + 1) % 3;
      const base = [195, 225, 175][hitCombo];
      sfxNoise(0, 0.07, 0.075, 1200, "lowpass");
      sfxTone(0, jitter(base, 0.07), 0.13, "sawtooth", 0.085, 58);
      sfxTone(0.02, jitter(base * 1.6, 0.06), 0.07, "square", 0.04, 95);
    },
    heavyHit() {
      sfxNoise(0, 0.14, 0.11, 950, "lowpass");
      sfxTone(0, jitter(140, 0.05), 0.24, "sawtooth", 0.11, 38);
      sfxTone(0.015, jitter(280, 0.06), 0.14, "square", 0.06, 72);
    },
    shield() {
      const f = jitter(340, 0.05);
      sfxTone(0, f, 0.09, "triangle", 0.065, f * 1.35);
      sfxTone(0.04, f * 1.5, 0.12, "sine", 0.055, f * 1.85);
    },
    heal() {
      const root = jitter(440, 0.04);
      [1, 1.25, 1.5, 2].forEach((m, i) => {
        sfxTone(i * 0.065, root * m, 0.13, "sine", 0.055);
      });
    },
    poison() {
      [0, 0.06, 0.13].forEach((d, i) => {
        const f = jitter(260 + i * 70, 0.1);
        sfxNoise(d, 0.055, 0.035, 2800, "highpass");
        sfxTone(d, f, 0.09, "sine", 0.045, f * 1.45);
      });
    },
    debuff() {
      sfxTone(0, 410, 0.09, "square", 0.05, 260);
      sfxTone(0.07, 300, 0.12, "sawtooth", 0.05, 165);
    },
    energy() {
      sfxTone(0, 520, 0.06, "square", 0.05, 880);
      sfxTone(0.05, 760, 0.11, "triangle", 0.06, 1180);
    },
    stun() {
      [660, 520, 700, 540].forEach((f, i) => {
        sfxTone(i * 0.055, f, 0.07, "triangle", 0.055);
      });
    },
    ally(who = "liza") {
      const notes = who === "rita" ? [392, 494, 587, 784] : [523, 622, 784];
      notes.forEach((f, i) => {
        sfxTone(i * 0.07, f, 0.11, "square", 0.055);
      });
    },
    allyUlt() {
      [330, 440, 554, 659, 880].forEach((f, i) => {
        sfxTone(i * 0.055, f, 0.18, "sawtooth", 0.06);
      });
      sfxNoise(0.12, 0.18, 0.08, 1800, "bandpass");
    },
    ult() {
      sfxTone(0, 180, 0.16, "sawtooth", 0.07, 680);
      sfxNoise(0.14, 0.28, 0.13, 1400, "lowpass");
      sfxTone(0.14, 115, 0.34, "sawtooth", 0.13, 36);
      [220, 330, 440, 660].forEach((f, i) => {
        sfxTone(0.16 + i * 0.05, f, 0.24, "square", 0.065);
      });
    },
    bossHit() {
      sfxNoise(0, 0.09, 0.09, 800, "lowpass");
      sfxTone(0, jitter(112, 0.06), 0.19, "square", 0.08, 46);
    },
    bossBuff() {
      sfxTone(0, 190, 0.12, "sawtooth", 0.055, 340);
      sfxTone(0.08, 285, 0.14, "square", 0.045, 420);
    },
    endTurn() {
      sfxNoise(0, 0.04, 0.035, 1400, "bandpass");
      sfxTone(0, 290, 0.06, "triangle", 0.045, 190);
      sfxTone(0.06, 360, 0.08, "triangle", 0.045, 440);
    },
    storyNext() {
      const f = jitter(600, 0.05);
      sfxTone(0, f, 0.035, "square", 0.03, f * 1.15);
    },
    win() {
      [330, 440, 554, 659, 880].forEach((f, i) => {
        sfxTone(i * 0.09, f, 0.18, "triangle", 0.07);
        sfxTone(i * 0.09, f * 0.5, 0.18, "sine", 0.05);
      });
    },
    lose() {
      [262, 233, 196, 147, 110].forEach((f, i) => {
        sfxTone(i * 0.13, f, 0.24, "sawtooth", 0.065);
      });
    },
  };
})();
