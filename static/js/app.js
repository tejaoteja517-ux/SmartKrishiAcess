/* General UI helpers & toast notifications for Smart Krishi Access */
function showToast(message, type = "info") {
  let box = document.getElementById("ska-toast");
  if (!box) {
    box = document.createElement("div");
    box.id = "ska-toast";
    box.style.cssText =
      "position:fixed;bottom:20px;right:20px;z-index:9999;max-width:360px;padding:12px 16px;border-radius:12px;font-weight:700;box-shadow:0 10px 25px rgba(0,0,0,0.18);display:none;";
    document.body.appendChild(box);
  }
  const palette = {
    info: ["#1b4332", "#ffffff"],
    success: ["#14532d", "#ecfdf5"],
    error: ["#991b1b", "#fee2e2"],
    warning: ["#78350f", "#fef3c7"],
  };
  const [fg, bg] = palette[type] || palette.info;
  box.style.color = fg;
  box.style.background = bg;
  box.style.border = `2px solid ${fg}`;
  box.textContent = message;
  box.style.display = "block";
  clearTimeout(window.__skaToastTimer);
  window.__skaToastTimer = setTimeout(() => {
    box.style.display = "none";
  }, 3800);
}

function confirmDelete(form, label) {
  return window.confirm(`Are you sure you want to delete: ${label}? This action will be recorded in audit history.`);
}

document.addEventListener("DOMContentLoaded", () => {
  const moreButton = document.querySelector(".mobile-more-button");
  const morePanel = document.getElementById("mobile-more-panel");
  if (!moreButton || !morePanel) return;

  const closeMore = () => {
    morePanel.classList.remove("open");
    morePanel.setAttribute("aria-hidden", "true");
    moreButton.setAttribute("aria-expanded", "false");
  };

  moreButton.addEventListener("click", (event) => {
    event.stopPropagation();
    const isOpen = morePanel.classList.toggle("open");
    morePanel.setAttribute("aria-hidden", String(!isOpen));
    moreButton.setAttribute("aria-expanded", String(isOpen));
  });

  document.addEventListener("click", (event) => {
    if (!morePanel.contains(event.target) && event.target !== moreButton) closeMore();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeMore();
  });
});

/* Site-wide Text-to-Speech (TTS) engine for every page, section, step, and result */
(function () {
  let activeBtn = null;
  let activeAudio = null;
  let stopped = false;

  function clearActiveState() {
    if (activeBtn) {
      activeBtn.classList.remove("speaking");
      activeBtn.setAttribute("aria-pressed", "false");
      activeBtn = null;
    }
  }

  function stopAllSpeech() {
    stopped = true;
    if (activeAudio) {
      activeAudio.pause();
      activeAudio.currentTime = 0;
      activeAudio = null;
    }
    clearActiveState();
  }

  function extractReadableText(container) {
    if (!container) return "";
    const clone = container.cloneNode(true);
    clone.querySelectorAll(".tts-btn, script, style, select, input, textarea, .waveform, .msg-meta, form button").forEach((el) => el.remove());
    return (clone.innerText || clone.textContent || "").replace(/\s+/g, " ").trim();
  }

  async function speakText(text, btn = null) {
    const clean = (text || "").trim();
    if (!clean) {
      showToast("No readable text in this section.", "warning");
      return;
    }
    if (btn && activeBtn === btn) {
      stopAllSpeech();
      return;
    }

    stopAllSpeech();
    stopped = false;
    if (btn) {
      activeBtn = btn;
      btn.classList.add("speaking");
      btn.setAttribute("aria-pressed", "true");
    }

    try {
      const resp = await fetch("/api/voice/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: clean }),
      });
      const data = await resp.json();
      if (stopped) return;
      if (resp.ok && data.success && data.audio_url) {
        activeAudio = new Audio(data.audio_url);
        activeAudio.onended = () => clearActiveState();
        activeAudio.onerror = () => {
          showToast(data.error_kn || "Unable to play TTS audio.", "error");
          clearActiveState();
        };
        await activeAudio.play();
        return;
      }
      showToast(data.error_kn || "Unable to generate TTS audio.", "error");
    } catch (_) {
      showToast("Unable to reach the TTS service.", "error");
    }
    clearActiveState();
  }

  function createSpeakerButton(textGetter, autoPositioned = false) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = autoPositioned ? "tts-btn tts-auto" : "tts-btn";
    btn.title = "Listen (TTS) / ಧ್ವನಿ ಕೇಳಿ";
    btn.setAttribute("aria-label", "Listen to this section");
    btn.setAttribute("aria-pressed", "false");
    btn.textContent = "🔊";
    btn.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const txt = typeof textGetter === "function" ? textGetter() : textGetter;
      speakText(txt, btn);
    });
    return btn;
  }

  function attachSiteWideTTSButtons() {
    // Wire any explicit .tts-btn elements
    document.querySelectorAll(".tts-btn:not([data-tts-wired])").forEach((btn) => {
      btn.setAttribute("data-tts-wired", "1");
      btn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        const explicitText = btn.getAttribute("data-tts-text");
        const targetId = btn.getAttribute("data-tts-target");
        const container = targetId
          ? document.getElementById(targetId)
          : btn.closest("[data-tts-section], .card, article, .alert, .hero, .msg, tr, section, div");
        const txt = explicitText || extractReadableText(container);
        speakText(txt, btn);
      });
    });

    // Automatically add speaker buttons to every major section, card, hero, alert, step, article, and message
    const selectors = ".hero, .card, article, .alert, [data-tts-section], .msg";
    document.querySelectorAll(selectors).forEach((el) => {
      if (el.querySelector(":scope > .tts-btn, :scope > .tts-auto")) return;
      if (el.id === "transcript-preview-box") return;
      el.classList.add("tts-host");
      const btn = createSpeakerButton(() => extractReadableText(el), true);
      btn.setAttribute("data-tts-wired", "1");
      el.appendChild(btn);
    });

    // Add speaker buttons to list steps (ol li) on landing/instructions
    document.querySelectorAll("ol li, [data-tts-step]").forEach((li) => {
      if (li.querySelector(".tts-btn")) return;
      const btn = createSpeakerButton(() => extractReadableText(li), false);
      btn.setAttribute("data-tts-wired", "1");
      btn.style.marginLeft = "0.45rem";
      btn.style.width = "26px";
      btn.style.height = "26px";
      btn.style.fontSize = "0.8rem";
      li.appendChild(btn);
    });

    // Add speaker buttons to table rows so individual price/history/alert/admin results can be spoken
    document.querySelectorAll("table tbody tr").forEach((tr) => {
      if (tr.querySelector(".tts-btn")) return;
      const firstCell = tr.querySelector("td");
      if (!firstCell) return;
      const btn = createSpeakerButton(() => extractReadableText(tr), false);
      btn.setAttribute("data-tts-wired", "1");
      btn.style.marginRight = "0.45rem";
      btn.style.width = "26px";
      btn.style.height = "26px";
      btn.style.fontSize = "0.8rem";
      firstCell.insertBefore(btn, firstCell.firstChild);
    });
  }

  window.SmartKrishiTTS = {
    speakText,
    stopAllSpeech,
    createSpeakerButton,
    attachSiteWideTTSButtons,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", attachSiteWideTTSButtons);
  } else {
    attachSiteWideTTSButtons();
  }
})();
