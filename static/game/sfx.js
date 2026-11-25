// Лоу-фай 90s WebAudio синтезатор без внешних звуковых файлов
window.GameSFX = (() => {
  let ctx = null;
  let enabled = true;

  function ensureCtx() {
    if (!enabled) return null;
    if (!ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (AC) ctx = new AC();
    }
    if (ctx && ctx.state === "suspended") {
      ctx.resume().catch(() => {});
    }
    return ctx;
  }

  function beep(freq, dur, type = "square", gainVal = 0.06, slideTo = null) {
    const ac = ensureCtx();
    if (!ac) return;
    try {
      const osc = ac.createOscillator();
      const gain = ac.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, ac.currentTime);
      if (slideTo) {
        osc.frequency.exponentialRampToValueAtTime(slideTo, ac.currentTime + dur);
      }
      gain.gain.setValueAtTime(gainVal, ac.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ac.currentTime + dur);
      osc.connect(gain);
      gain.connect(ac.destination);
      osc.start();
      osc.stop(ac.currentTime + dur);
    } catch (_) {}
  }

  return {
    toggle() {
      enabled = !enabled;
      return enabled;
    },
    isEnabled() {
      return enabled;
    },
    click() {
      beep(380, 0.05, "triangle", 0.04, 240);
    },
    hit() {
      beep(190, 0.14, "sawtooth", 0.08, 65);
    },
    heavyHit() {
      beep(130, 0.24, "sawtooth", 0.10, 42);
    },
    shield() {
      beep(310, 0.12, "triangle", 0.06, 460);
    },
    heal() {
      beep(420, 0.12, "sine", 0.06, 620);
      setTimeout(() => beep(560, 0.14, "sine", 0.05, 760), 90);
    },
    bossHit() {
      beep(110, 0.18, "square", 0.07, 50);
    },
    win() {
      [330, 440, 554, 659].forEach((f, i) => {
        setTimeout(() => beep(f, 0.16, "triangle", 0.06), i * 100);
      });
    },
    lose() {
      [260, 210, 165, 115].forEach((f, i) => {
        setTimeout(() => beep(f, 0.22, "sawtooth", 0.06), i * 140);
      });
    }
  };
})();
