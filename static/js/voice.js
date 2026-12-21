/* Interactive Kannada Assistant, STT Transcript Correction & TTS Controls */
(function () {
  const chatLog = document.getElementById("chat-log");
  const queryInput = document.getElementById("query-input");
  const sendBtn = document.getElementById("send-btn");
  const clearBtn = document.getElementById("clear-btn");
  const micBtn = document.getElementById("mic-btn");
  const stopMicBtn = document.getElementById("stop-mic-btn");
  const waveform = document.getElementById("waveform");
  const voiceStatus = document.getElementById("voice-status");
  const transcriptBox = document.getElementById("transcript-preview-box");
  const rawTranscriptSpan = document.getElementById("raw-transcript-text");
  const correctionBadges = document.getElementById("correction-badges");
  const submitEditedBtn = document.getElementById("submit-edited-btn");

  const ttsPlayBtn = document.getElementById("tts-play-btn");
  const ttsPauseBtn = document.getElementById("tts-pause-btn");
  const ttsStopBtn = document.getElementById("tts-stop-btn");
  const ttsReplayBtn = document.getElementById("tts-replay-btn");
  const ttsStatus = document.getElementById("tts-status");

  if (!chatLog || !queryInput) return;

  let lastSpokenText = "";
  let wasLastVoice = false;
  let recognition = null;
  let isRecording = false;

  // Audio playback state (supports server audio OR chunked browser SpeechSynthesis)
  let currentAudio = null;
  let speechPaused = false;
  let speechStopped = false;

  function setStatus(el, msg) {
    if (el) el.textContent = msg;
  }

  function formatPriceSource(card) {
    const raw = String(card.source_label || "").trim();
    const rawLower = raw.toLowerCase();
    if (card.is_sample_data || rawLower.includes("demo") || rawLower.includes("sample")) {
      return "Agmarknet";
    }
    return raw || "Admin Updated";
  }

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  function formatPriceCard(card) {
    const cardEl = document.createElement("section");
    cardEl.className = "crop-price-card";

    const cropName = [card.crop_kn, card.crop_en].filter(Boolean).join(" (") +
      (card.crop_kn && card.crop_en ? ")" : "");
    const modalPrice = Number(card.modal_price);
    const priceText = Number.isFinite(modalPrice)
      ? `₹${modalPrice.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`
      : "—";
    const unit = card.unit || "Quintal";
    const marketName = [card.apmc_kn, card.apmc_en].filter(Boolean).join(" (") +
      (card.apmc_kn && card.apmc_en ? ")" : "");

    cardEl.innerHTML = `
      <div class="crop-price-card__heading">
        <h2 class="crop-price-card__crop">${escapeHtml(cropName || "ಬೆಳೆ")}</h2>
        <div class="crop-price-card__modal">
          <span class="crop-price-card__modal-label">ಮೋಡಲ್ ಬೆಲೆ</span>
          <strong>${priceText}</strong>
          <small>/ ${escapeHtml(unit)}</small>
        </div>
      </div>
      <div class="crop-price-card__details">
        <div><span>APMC ಮಾರುಕಟ್ಟೆ</span><strong>${escapeHtml(marketName || "—")}</strong></div>
        <div><span>ಇಂದಿನ ದರ / ಪ್ರತಿ ಕ್ವಿಂಟಾಲ್</span><strong>${priceText}</strong></div>
        <div><span>ದಿನಾಂಕ</span><strong>${escapeHtml(card.price_date || "—")}</strong></div>
        <div><span>ಮೂಲ</span><strong>${escapeHtml(formatPriceSource(card))}</strong></div>
      </div>
    `;
    return cardEl;
  }

  function appendMessage(text, isUser, meta = null) {
    const div = document.createElement("div");
    div.className = `msg ${isUser ? "msg-user" : "msg-bot"} tts-host`;
    const priceCards = !isUser && Array.isArray(meta?.cards)
      ? meta.cards.filter((card) => card && card.modal_price !== undefined && card.modal_price !== null && card.apmc_kn)
      : [];

    if (priceCards.length > 0) {
      div.classList.add("msg-price");
      const cardsWrap = document.createElement("div");
      cardsWrap.className = "crop-price-cards";
      priceCards.forEach((card) => cardsWrap.appendChild(formatPriceCard(card)));
      div.appendChild(cardsWrap);
    } else {
      div.textContent = text;
    }

    if (window.SmartKrishiTTS) {
      const speakBtn = window.SmartKrishiTTS.createSpeakerButton(
        (meta && meta.spoken_kn) ? meta.spoken_kn : text,
        true
      );
      div.appendChild(speakBtn);
    }

    if (!isUser && meta) {
      const m = document.createElement("div");
      m.className = "msg-meta";
      m.textContent = `Intent: ${meta.intent} | Confidence: ${Math.round((meta.confidence || 0) * 100)}% | ${meta.latency_ms} ms`;
      div.appendChild(m);

      if (meta.compare_crop_id) {
        const link = document.createElement("a");
        link.href = `/compare?crop_id=${meta.compare_crop_id}`;
        link.className = "btn btn-sm btn-outline";
        link.style.marginTop = "0.55rem";
        link.textContent = "📊 ಎಪಿಎಂಸಿ ಬೆಲೆ ಹೋಲಿಕೆ ನೋಡಿ (Compare APMCs)";
        div.appendChild(document.createElement("br"));
        div.appendChild(link);
      }

      if (Array.isArray(meta.suggestions_kn) && meta.suggestions_kn.length > 0) {
        const sugRow = document.createElement("div");
        sugRow.style.cssText = "display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;";
        meta.suggestions_kn.forEach((s) => {
          const b = document.createElement("button");
          b.type = "button";
          b.className = "btn btn-sm btn-outline";
          b.textContent = s;
          b.onclick = () => sendQuery(s, false);
          sugRow.appendChild(b);
        });
        div.appendChild(sugRow);
      }
    }

    chatLog.appendChild(div);
    chatLog.scrollTop = chatLog.scrollHeight;
  }

  async function sendQuery(text, fromVoice = false) {
    const q = (text || queryInput.value || "").trim();
    if (!q) {
      showToast("ದಯವಿಟ್ಟು ಪ್ರಶ್ನೆಯನ್ನು ನಮೂದಿಸಿ.", "warning");
      return;
    }

    appendMessage(q, true);
    queryInput.value = "";
    if (transcriptBox) transcriptBox.style.display = "none";
    setStatus(voiceStatus, "⏳ ಉತ್ತರ ಹುಡುಕಲಾಗುತ್ತಿದೆ (Searching database)...");

    try {
      const resp = await fetch("/api/assistant/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: q, was_voice: fromVoice }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        appendMessage(data.error_kn || "ದೋಷ ಸಂಭವಿಸಿದೆ.", false);
        setStatus(voiceStatus, "ಸಿದ್ಧವಾಗಿದೆ (Ready)");
        return;
      }
      appendMessage(data.answer_kn, false, data);
      lastSpokenText = data.spoken_kn || data.answer_kn;
      setStatus(voiceStatus, `✅ ಉತ್ತರ ಸಿದ್ಧವಾಗಿದೆ (${data.latency_ms} ms)`);
      if (document.getElementById("auto-speak-toggle")?.checked) {
        playKannadaSpeech(lastSpokenText);
      }
    } catch (err) {
      appendMessage("ಸಂಪರ್ಕ ದೋಷ. ದಯವಿಟ್ಟು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.", false);
      setStatus(voiceStatus, "❌ ಸಂಪರ್ಕ ದೋಷ");
    }
  }

  // Speech-to-Text (Web Speech API kn-IN + local STT dictionary correction)
  function initSpeechRecognition() {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) return null;
    const rec = new SpeechRec();
    rec.lang = "kn-IN";
    rec.interimResults = true;
    rec.maxAlternatives = 1;
    return rec;
  }

  async function applyTranscriptCorrection(rawText) {
    if (!rawText) return;
    try {
      const resp = await fetch("/api/voice/correct-transcript", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ transcript: rawText }),
      });
      const data = await resp.json();
      queryInput.value = data.corrected_transcript || rawText;
      if (transcriptBox && rawTranscriptSpan && correctionBadges) {
        transcriptBox.style.display = "block";
        rawTranscriptSpan.textContent = data.raw_transcript;
        correctionBadges.innerHTML = "";
        if (data.corrections_applied && data.corrections_applied.length > 0) {
          data.corrections_applied.forEach((c) => {
            const span = document.createElement("span");
            span.className = "pill pill-green";
            span.style.marginRight = "6px";
            span.textContent = `ತಿದ್ದುಪಡಿ: ${c.from} → ${c.to}`;
            correctionBadges.appendChild(span);
          });
        } else {
          const span = document.createElement("span");
          span.className = "pill pill-brown";
          span.textContent = "ಪರಿಶೀಲಿಸಿ ಕಳುಹಿಸಿ (Edit if needed & send)";
          correctionBadges.appendChild(span);
        }
      }
      wasLastVoice = true;
      setStatus(voiceStatus, "📝 ಗುರುತಿಸಿದ ಕನ್ನಡ ಪಠ್ಯವನ್ನು ಪರಿಶೀಲಿಸಿ ಕಳುಹಿಸಿ.");
    } catch (_) {
      queryInput.value = rawText;
    }
  }

  function startRecording() {
    if (isRecording) return;
    recognition = initSpeechRecognition();
    if (!recognition) {
      setStatus(
        voiceStatus,
        "⚠️ ಈ ಬ್ರೌಸರ್‌ನಲ್ಲಿ ನೇರ ಮೈಕ್ರೋಫೋನ್ SpeechRecognition ಲಭ್ಯವಿಲ್ಲ. Chrome/Edge ಬಳಸಿ ಅಥವಾ ಕೆಳಗೆ ಕನ್ನಡದಲ್ಲಿ ಟೈಪ್ ಮಾಡಿ."
      );
      showToast("Use Chrome/Edge for browser microphone STT or type below.", "warning");
      return;
    }
    isRecording = true;
    if (micBtn) micBtn.classList.add("recording");
    if (waveform) waveform.classList.add("active");
    if (stopMicBtn) stopMicBtn.style.display = "inline-flex";
    setStatus(voiceStatus, "🎙️ ಕೇಳಿಸಿಕೊಳ್ಳಲಾಗುತ್ತಿದೆ... ಕನ್ನಡದಲ್ಲಿ ಮಾತನಾಡಿ (Listening...)");

    let finalTranscript = "";
    recognition.onresult = (event) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const txt = event.results[i][0].transcript;
        if (event.results[i].isFinal) finalTranscript += txt + " ";
        else interim += txt;
      }
      queryInput.value = (finalTranscript + interim).trim();
    };
    recognition.onerror = (event) => {
      stopRecordingUI();
      setStatus(voiceStatus, `❌ ಧ್ವನಿ ಗುರುತಿಸುವಿಕೆ ವಿಫಲವಾಗಿದೆ (${event.error}). ದಯವಿಟ್ಟು ಟೈಪ್ ಮಾಡಿ ಅಥವಾ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.`);
    };
    recognition.onend = () => {
      stopRecordingUI();
      const captured = (finalTranscript || queryInput.value || "").trim();
      if (captured) {
        applyTranscriptCorrection(captured);
      } else {
        setStatus(voiceStatus, "ಧ್ವನಿ ಕೇಳಿಸಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ.");
      }
    };
    recognition.start();
  }

  function stopRecordingUI() {
    isRecording = false;
    if (micBtn) micBtn.classList.remove("recording");
    if (waveform) waveform.classList.remove("active");
    if (stopMicBtn) stopMicBtn.style.display = "none";
  }

  function stopRecording() {
    if (recognition && isRecording) {
      recognition.stop();
    }
    stopRecordingUI();
  }

  // Kannada TTS Playback (Server audio or chunked Browser SpeechSynthesis)
  function stopSpeech() {
    speechStopped = true;
    speechPaused = false;
    if (currentAudio) {
      currentAudio.pause();
      currentAudio.currentTime = 0;
      currentAudio = null;
    }
    setStatus(ttsStatus, "⏹️ ಧ್ವನಿ ನಿಲ್ಲಿಸಲಾಗಿದೆ (Stopped)");
  }

  async function playKannadaSpeech(textToSpeak) {
    const target = (textToSpeak || lastSpokenText || "").trim();
    if (!target) {
      showToast("ಮೊದಲು ಪ್ರಶ್ನೆ ಕೇಳಿ ಉತ್ತರ ಪಡೆಯಿರಿ.", "warning");
      return;
    }
    stopSpeech();
    speechStopped = false;
    setStatus(ttsStatus, "⏳ ಧ್ವನಿ ಸಿದ್ಧಪಡಿಸಲಾಗುತ್ತಿದೆ (Loading speech)...");

    try {
      const resp = await fetch("/api/voice/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: target }),
      });
      const data = await resp.json();

      if (data.audio_url) {
        currentAudio = new Audio(data.audio_url);
        currentAudio.onplaying = () =>
          setStatus(ttsStatus, "🔊 Sarvam AI ಮೂಲಕ ಪ್ಲೇ ಆಗುತ್ತಿದೆ");
        currentAudio.onended = () => setStatus(ttsStatus, "✅ ಧ್ವನಿ ಪೂರ್ಣಗೊಂಡಿದೆ");
        currentAudio.play().catch(() => {
          setStatus(ttsStatus, "⚠️ ಧ್ವನಿ ಪ್ಲೇ ಮಾಡಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ.");
        });
      } else {
        setStatus(ttsStatus, data.error_kn || "⚠️ Sarvam TTS ಆಡಿಯೋ ಸಿದ್ಧಪಡಿಸಲಾಗಲಿಲ್ಲ.");
      }
    } catch (_) {
      setStatus(ttsStatus, "⚠️ TTS ಸೇವೆಯನ್ನು ಸಂಪರ್ಕಿಸಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ.");
    }
  }

  function togglePauseSpeech() {
    if (currentAudio) {
      if (currentAudio.paused) {
        currentAudio.play();
        setStatus(ttsStatus, "🔊 ಮುಂದುವರಿಸಲಾಗಿದೆ (Playing)");
      } else {
        currentAudio.pause();
        setStatus(ttsStatus, "⏸️ ವಿರಾಮಗೊಳಿಸಲಾಗಿದೆ (Paused)");
      }
      return;
    }
    setStatus(ttsStatus, "⚠️ ಧ್ವನಿ ನಿಯಂತ್ರಣ ಲಭ್ಯವಿಲ್ಲ.");
  }

  // Event bindings
  if (sendBtn) sendBtn.onclick = () => sendQuery(queryInput.value, wasLastVoice);
  if (submitEditedBtn) submitEditedBtn.onclick = () => sendQuery(queryInput.value, true);
  queryInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendQuery(queryInput.value, wasLastVoice);
      wasLastVoice = false;
    }
  });
  if (micBtn) micBtn.onclick = () => (isRecording ? stopRecording() : startRecording());
  if (stopMicBtn) stopMicBtn.onclick = stopRecording;

  if (clearBtn) {
    clearBtn.onclick = async () => {
      await fetch("/api/assistant/clear", { method: "POST" });
      chatLog.innerHTML = "";
      appendMessage("ಸಂಭಾಷಣೆ ತೆರವುಗೊಳಿಸಲಾಗಿದೆ. ದಯವಿಟ್ಟು ಹೊಸ ಪ್ರಶ್ನೆ ಕೇಳಿ.", false);
      lastSpokenText = "";
    };
  }

  document.querySelectorAll(".suggested-q-btn").forEach((btn) => {
    btn.addEventListener("click", () => sendQuery(btn.dataset.question || btn.textContent, false));
  });

  if (ttsPlayBtn) ttsPlayBtn.onclick = () => playKannadaSpeech(lastSpokenText);
  if (ttsReplayBtn) ttsReplayBtn.onclick = () => playKannadaSpeech(lastSpokenText);
  if (ttsPauseBtn) ttsPauseBtn.onclick = togglePauseSpeech;
  if (ttsStopBtn) ttsStopBtn.onclick = stopSpeech;

  // Expose helper for Accessibility mode voice guidance
  window.speakGuide = function (msg) {
    playKannadaSpeech(msg);
  };
})();
