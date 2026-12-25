/**
 * NBA Morning Voice Agent — Broadcast & AI Engineering Studio Frontend
 * Pure vanilla ES module · Zero external dependencies · Strict XSS escaping
 */

// ============================================================================
// Constants & Prompt Presets
// ============================================================================

const QUICK_PROMPTS = {
  es: [
    "¿Qué pasó anoche?",
    "¿Cómo jugó Jokic y sus últimos 5?",
    "¿Por qué no jugó Embiid?",
    "¿Cómo remontaron los Celtics en el clutch?",
    "Compara a Tatum y Brunson",
  ],
  en: [
    "What happened last night?",
    "How did Jokic play and his last 5?",
    "Why didn't Embiid play?",
    "How did the Celtics come back in the clutch?",
    "Compare Tatum and Brunson",
  ],
};

// ============================================================================
// Application State
// ============================================================================

const state = {
  sessionId: generateSessionId(),
  language: "es",
  favoriteTeams: ["BOS", "LAL", "DEN"],
  latestDate: null,
  providers: { llm: "—", stt: "—", tts: "—" },
  withAudio: true,

  // WebSocket
  ws: null,
  wsConnected: false,
  wsReconnectAttempt: 0,
  wsReconnectTimer: null,

  // Briefing
  briefingData: null, // { briefing, audio_b64, audio_mime, cached, load_ms }
  briefingAudio: null,
  briefingAudioUrl: null,
  briefingPlaying: false,

  // Conversation & Streaming Turn
  messages: [],
  activeAssistantMsg: null, // currently streaming assistant message object
  activeUserVoiceMsg: null, // placeholder user bubble awaiting STT transcript
  isStreamingTurn: false,

  // Audio Queue (seamless sentence-by-sentence TTS playback)
  audioQueue: [],
  currentAudio: null,
  currentAudioUrl: null,
  isAudioPlaying: false,
  spokenSentencesCompleted: 0,
  speakingTurnMessageId: null,
  speakingSentenceIndex: null,

  // Mic / MediaRecorder
  mediaRecorder: null,
  mediaStream: null,
  audioChunks: [],
  isRecording: false,
  recordingStartedAt: 0,
  recordingTimerId: null,
  micPointerDownAt: 0,
  micHoldMode: false,

  // Telemetry & Evals
  inspectedTrace: null,
  recentTraces: [],
  tracesSummary: null,
  evalsData: null,
};

// ============================================================================
// DOM Element Cache
// ============================================================================

const el = {
  // Header
  wsStatusPill: document.getElementById("ws-status-pill"),
  wsStatusDot: document.getElementById("ws-status-dot"),
  wsStatusLabel: document.getElementById("ws-status-label"),
  providersPill: document.getElementById("providers-pill"),
  slateDatePill: document.getElementById("slate-date-pill"),
  langEsBtn: document.getElementById("lang-es-btn"),
  langEnBtn: document.getElementById("lang-en-btn"),
  favoritesForm: document.getElementById("favorites-form"),
  favoritesInput: document.getElementById("favorites-input"),
  saveFavoritesBtn: document.getElementById("save-favorites-btn"),
  syncEspnBtn: document.getElementById("sync-espn-btn"),
  syncSpinner: document.getElementById("sync-spinner"),
  syncIcon: document.getElementById("sync-icon"),
  syncBtnLabel: document.getElementById("sync-btn-label"),

  // Briefing
  briefingCacheBadge: document.getElementById("briefing-cache-badge"),
  briefingGroundingBadge: document.getElementById("briefing-grounding-badge"),
  playBriefingBtn: document.getElementById("play-briefing-btn"),
  playBriefingLabel: document.getElementById("play-briefing-label"),
  refreshBriefingBtn: document.getElementById("refresh-briefing-btn"),
  briefingWaveform: document.getElementById("briefing-waveform"),
  briefingAudioStatus: document.getElementById("briefing-audio-status"),
  briefingAudioTime: document.getElementById("briefing-audio-time"),
  briefingProgressTrack: document.getElementById("briefing-progress-track"),
  briefingProgressFill: document.getElementById("briefing-progress-fill"),
  briefingDateMeta: document.getElementById("briefing-date-meta"),
  storylinesList: document.getElementById("storylines-list"),
  briefingScriptMeta: document.getElementById("briefing-script-meta"),
  briefingScriptBody: document.getElementById("briefing-script-body"),

  // Console
  stageDot: document.getElementById("stage-dot"),
  stageLabel: document.getElementById("stage-label"),
  stageDetail: document.getElementById("stage-detail"),
  ttsToggle: document.getElementById("tts-toggle"),
  clearChatBtn: document.getElementById("clear-chat-btn"),
  chatTimeline: document.getElementById("chat-timeline"),
  welcomeBanner: document.getElementById("welcome-banner"),
  micNotice: document.getElementById("mic-notice"),
  promptChips: document.getElementById("prompt-chips"),
  micBtn: document.getElementById("mic-btn"),
  micBtnLabel: document.getElementById("mic-btn-label"),
  micTimer: document.getElementById("mic-timer"),
  bargeInBtn: document.getElementById("barge-in-btn"),
  speakingIndicator: document.getElementById("speaking-indicator"),
  speakingIndicatorText: document.getElementById("speaking-indicator-text"),
  chatForm: document.getElementById("chat-form"),
  chatInput: document.getElementById("chat-input"),
  sendBtn: document.getElementById("send-btn"),

  // Inspector Tabs
  tabButtons: Array.from(document.querySelectorAll(".tab-btn")),
  tabPanels: {
    waterfall: document.getElementById("panel-waterfall"),
    economics: document.getElementById("panel-economics"),
    evals: document.getElementById("panel-evals"),
  },

  // Tab 1: Waterfall & Grounding
  inspectedTurnId: document.getElementById("inspected-turn-id"),
  inspectedProviders: document.getElementById("inspected-providers"),
  wfTtfaVal: document.getElementById("wf-ttfa-val"),
  wfTotalVal: document.getElementById("wf-total-val"),
  wfTtftToolsVal: document.getElementById("wf-ttft-tools-val"),
  wfScaleLabel: document.getElementById("wf-scale-label"),
  waterfallStacked: document.getElementById("waterfall-stacked"),
  waterfallRows: document.getElementById("waterfall-rows"),
  entityCorefBadge: document.getElementById("entity-coref-badge"),
  entityInspector: document.getElementById("entity-inspector"),
  toolsCountBadge: document.getElementById("tools-count-badge"),
  toolsInspector: document.getElementById("tools-inspector"),
  groundingStatusPill: document.getElementById("grounding-status-pill"),
  groundingInspector: document.getElementById("grounding-inspector"),

  // Tab 2: Economics & Traces
  refreshTracesBtn: document.getElementById("refresh-traces-btn"),
  econActualCost: document.getElementById("econ-actual-cost"),
  econActualMeta: document.getElementById("econ-actual-meta"),
  econProjectedTotal: document.getElementById("econ-projected-total"),
  econProjectedBreakdown: document.getElementById("econ-projected-breakdown"),
  tracesCountLabel: document.getElementById("traces-count-label"),
  statP50Ttfa: document.getElementById("stat-p50-ttfa"),
  statP95Ttfa: document.getElementById("stat-p95-ttfa"),
  statGroundingRate: document.getElementById("stat-grounding-rate"),
  statTotalTurns: document.getElementById("stat-total-turns"),
  tracesTbody: document.getElementById("traces-tbody"),

  // Tab 3: Evals
  evalsGeneratedAt: document.getElementById("evals-generated-at"),
  refreshEvalsBtn: document.getElementById("refresh-evals-btn"),
  evalsContainer: document.getElementById("evals-container"),

  // Toasts
  toastContainer: document.getElementById("toast-container"),
};

// ============================================================================
// Pure Utility Helpers (XSS-safe)
// ============================================================================

function generateSessionId() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `studio-${crypto.randomUUID().slice(0, 8)}`;
  }
  return `studio-${Math.random().toString(36).slice(2, 10)}`;
}

function escapeHtml(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function fmtMs(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return "—";
  if (n >= 1000) return `${(n / 1000).toFixed(2)} s`;
  return `${n.toFixed(n < 10 ? 1 : 0)} ms`;
}

function fmtPct(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return "—";
  const pct = n <= 1.0001 ? n * 100 : n;
  return `${pct.toFixed(1)}%`;
}

function fmtUsd(value, decimals = 2) {
  const n = Number(value);
  if (!Number.isFinite(n)) return "$0.00";
  return `$${n.toFixed(decimals)}`;
}

function fmtTimeSec(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return "0:00";
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${mins}:${secs.toString().padStart(2, "0")}`;
}

function base64ToBlobUrl(b64, mime = "audio/mpeg") {
  const binary = atob(b64);
  const len = binary.length;
  const bytes = new Uint8Array(len);
  for (let i = 0; i < len; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  const blob = new Blob([bytes], { type: mime || "audio/mpeg" });
  return URL.createObjectURL(blob);
}

function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => {
      const result = String(reader.result || "");
      const idx = result.indexOf(",");
      resolve(idx >= 0 ? result.slice(idx + 1) : result);
    };
    reader.onerror = () => reject(new Error("Failed to encode audio blob"));
    reader.readAsDataURL(blob);
  });
}

function showToast(message, type = "info", durationMs = 3800) {
  const toast = document.createElement("div");
  toast.className = `toast toast-${type}`;
  toast.textContent = message;
  el.toastContainer.appendChild(toast);
  window.setTimeout(() => {
    toast.style.opacity = "0";
    toast.style.transform = "translateY(6px)";
    toast.style.transition = "all 0.18s ease";
    window.setTimeout(() => toast.remove(), 200);
  }, durationMs);
}

function showMicNotice(message) {
  if (!message) {
    el.micNotice.classList.add("hidden");
    el.micNotice.textContent = "";
    return;
  }
  el.micNotice.textContent = message;
  el.micNotice.classList.remove("hidden");
}

// ============================================================================
// Pipeline Status Indicator
// ============================================================================

function setPipelineStage(stage, detail = "") {
  const norm = (stage || "idle").toLowerCase();
  const validStages = ["idle", "stt", "thinking", "tools", "speaking"];
  const cls = validStages.includes(norm) ? norm : "idle";
  el.stageDot.className = `stage-dot stage-${cls}`;
  el.stageLabel.textContent = cls.toUpperCase();
  el.stageDetail.textContent = detail || "";
  el.stageDetail.title = detail || "";
  updateBargeInButtonState();
}

// ============================================================================
// Audio Playback Queue (Zero-Gap Sentence Streaming + Barge-In)
// ============================================================================

function updateBargeInButtonState() {
  const active =
    state.isAudioPlaying ||
    state.audioQueue.length > 0 ||
    state.briefingPlaying ||
    el.stageLabel.textContent === "SPEAKING";

  el.bargeInBtn.disabled = !active;
  el.bargeInBtn.classList.toggle("active-pulse", active);

  if (state.isAudioPlaying) {
    el.speakingIndicator.classList.remove("hidden");
    const idx = state.speakingSentenceIndex;
    el.speakingIndicatorText.textContent =
      idx !== null && idx !== undefined
        ? `Speaking #${idx + 1}…`
        : "Speaking…";
  } else {
    el.speakingIndicator.classList.add("hidden");
  }
}

function enqueueSentenceAudio({ index, text, audio_b64, audio_mime, messageId }) {
  if (!state.withAudio || !audio_b64) return;
  stopBriefingAudio();
  state.audioQueue.push({
    index: typeof index === "number" ? index : state.audioQueue.length,
    text: text || "",
    audio_b64,
    audio_mime: audio_mime || "audio/mpeg",
    messageId,
  });
  if (!state.isAudioPlaying) {
    playNextQueuedAudio();
  }
  updateBargeInButtonState();
}

function playNextQueuedAudio() {
  if (state.currentAudio) {
    state.currentAudio.pause();
    state.currentAudio = null;
  }
  if (state.currentAudioUrl) {
    URL.revokeObjectURL(state.currentAudioUrl);
    state.currentAudioUrl = null;
  }

  const next = state.audioQueue.shift();
  if (!next) {
    state.isAudioPlaying = false;
    state.speakingSentenceIndex = null;
    highlightSpeakingSentence(null, null);
    updateBargeInButtonState();
    if (!state.isStreamingTurn) {
      setPipelineStage("idle", "");
    }
    return;
  }

  state.isAudioPlaying = true;
  state.speakingTurnMessageId = next.messageId;
  state.speakingSentenceIndex = next.index;
  highlightSpeakingSentence(next.messageId, next.index);
  setPipelineStage("speaking", `Sentence #${next.index + 1}`);
  updateBargeInButtonState();

  try {
    const url = base64ToBlobUrl(next.audio_b64, next.audio_mime);
    const audio = new Audio(url);
    state.currentAudio = audio;
    state.currentAudioUrl = url;

    audio.onended = () => {
      if (state.currentAudio !== audio) return;
      state.spokenSentencesCompleted += 1;
      playNextQueuedAudio();
    };

    audio.onerror = () => {
      if (state.currentAudio !== audio) return;
      playNextQueuedAudio();
    };

    const playPromise = audio.play();
    if (playPromise && typeof playPromise.catch === "function") {
      playPromise.catch((err) => {
        if (err && err.name === "NotAllowedError") {
          showToast(
            "Browser blocked autoplay — click anywhere or replay audio to enable voice.",
            "info",
          );
        }
        state.isAudioPlaying = false;
        state.audioQueue = [];
        highlightSpeakingSentence(null, null);
        updateBargeInButtonState();
      });
    }
  } catch {
    playNextQueuedAudio();
  }
}

function stopQueuedAudioOnly() {
  if (state.currentAudio) {
    try {
      state.currentAudio.pause();
      state.currentAudio.currentTime = 0;
    } catch {
      // ignore
    }
    state.currentAudio = null;
  }
  if (state.currentAudioUrl) {
    URL.revokeObjectURL(state.currentAudioUrl);
    state.currentAudioUrl = null;
  }
  state.audioQueue = [];
  state.isAudioPlaying = false;
  state.speakingSentenceIndex = null;
  highlightSpeakingSentence(null, null);
  updateBargeInButtonState();
}

function triggerBargeIn(notifyServer = true) {
  const wasBriefing = state.briefingPlaying;
  const wasSpeaking =
    state.isAudioPlaying ||
    state.audioQueue.length > 0 ||
    state.isStreamingTurn;

  if (wasBriefing) {
    stopBriefingAudio();
  }

  const completedCount = state.spokenSentencesCompleted;
  stopQueuedAudioOnly();

  if (notifyServer && wasSpeaking) {
    if (state.ws && state.wsConnected) {
      wsSend({
        type: "barge_in",
        spoken_sentences_completed: completedCount,
      });
    }
    if (state.activeAssistantMsg) {
      state.activeAssistantMsg.interruptedAt = completedCount;
      state.activeAssistantMsg.streaming = false;
      renderChatTimeline();
    }
    state.isStreamingTurn = false;
    setPipelineStage("idle", `Interrupted at sentence #${completedCount}`);
    showToast(`Barge-in sent (kept ${completedCount} completed sentence${completedCount === 1 ? "" : "s"}).`, "info", 2600);
  }
  updateBargeInButtonState();
}

function highlightSpeakingSentence(messageId, sentenceIndex) {
  const nodes = el.chatTimeline.querySelectorAll(".msg-sentence.speaking-now");
  nodes.forEach((n) => n.classList.remove("speaking-now"));
  if (!messageId || sentenceIndex === null || sentenceIndex === undefined) return;
  const target = el.chatTimeline.querySelector(
    `.msg-sentence[data-msg-id="${CSS.escape(messageId)}"][data-sent-idx="${sentenceIndex}"]`,
  );
  if (target) {
    target.classList.add("speaking-now");
  }
}

// ============================================================================
// Morning Briefing Player & Rendering
// ============================================================================

function stopBriefingAudio() {
  if (state.briefingAudio) {
    try {
      state.briefingAudio.pause();
      state.briefingAudio.currentTime = 0;
    } catch {
      // ignore
    }
  }
  state.briefingPlaying = false;
  el.briefingWaveform.classList.remove("playing");
  el.playBriefingLabel.textContent = "Play Morning Briefing";
  el.briefingAudioStatus.textContent = state.briefingData?.audio_b64
    ? "Ready to broadcast"
    : "Text script ready (TTS disabled or mock)";
  el.briefingProgressFill.style.width = "0%";
  el.briefingProgressTrack.setAttribute("aria-valuenow", "0");
  updateBargeInButtonState();
}

function playBriefingAudio() {
  if (!state.briefingData || !state.briefingData.audio_b64) {
    showToast("No briefing audio available — regenerating with audio…", "info");
    loadBriefing({ refresh: false, autoPlay: true });
    return;
  }

  // Stop any conversational TTS queue first
  stopQueuedAudioOnly();

  if (state.briefingPlaying && state.briefingAudio) {
    stopBriefingAudio();
    return;
  }

  if (state.briefingAudioUrl) {
    URL.revokeObjectURL(state.briefingAudioUrl);
    state.briefingAudioUrl = null;
  }

  const url = base64ToBlobUrl(
    state.briefingData.audio_b64,
    state.briefingData.audio_mime || "audio/mpeg",
  );
  state.briefingAudioUrl = url;
  const audio = new Audio(url);
  state.briefingAudio = audio;

  audio.ontimeupdate = () => {
    const cur = audio.currentTime || 0;
    const dur = Number.isFinite(audio.duration) ? audio.duration : 0;
    const pct = dur > 0 ? Math.min(100, (cur / dur) * 100) : 0;
    el.briefingProgressFill.style.width = `${pct.toFixed(1)}%`;
    el.briefingProgressTrack.setAttribute("aria-valuenow", String(Math.round(pct)));
    el.briefingAudioTime.textContent = `${fmtTimeSec(cur)} / ${fmtTimeSec(dur)}`;
  };

  audio.onloadedmetadata = () => {
    el.briefingAudioTime.textContent = `0:00 / ${fmtTimeSec(audio.duration)}`;
  };

  audio.onended = () => {
    stopBriefingAudio();
    el.briefingAudioStatus.textContent = "Briefing complete";
  };

  audio.onerror = () => {
    stopBriefingAudio();
    showToast("Could not decode morning briefing audio.", "error");
  };

  state.briefingPlaying = true;
  el.briefingWaveform.classList.add("playing");
  el.playBriefingLabel.textContent = "Stop Briefing";
  el.briefingAudioStatus.textContent = "On Air · Playing 90s Morning Recap";
  updateBargeInButtonState();

  audio.play().catch((err) => {
    stopBriefingAudio();
    if (err && err.name === "NotAllowedError") {
      showToast("Click Play Morning Briefing again to start audio playback.", "info");
    }
  });
}

async function loadBriefing({ refresh = false, autoPlay = false } = {}) {
  el.briefingCacheBadge.textContent = refresh ? "Regenerating…" : "Loading…";
  el.briefingCacheBadge.className = "pill pill-mono pill-neutral";

  const params = new URLSearchParams({
    language: state.language,
    with_audio: String(state.withAudio || autoPlay),
    refresh: String(refresh),
  });

  try {
    const res = await fetch(`/api/briefing?${params.toString()}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    state.briefingData = data;
    renderBriefing(data);
    if (autoPlay && data.audio_b64) {
      playBriefingAudio();
    } else if (autoPlay && !data.audio_b64) {
      showToast("Briefing loaded, but active TTS provider returned no audio.", "info");
    }
  } catch (err) {
    el.briefingCacheBadge.textContent = "Unavailable";
    el.briefingCacheBadge.className = "pill pill-mono pill-rose";
    el.storylinesList.innerHTML = `<div class="empty-inline">Failed to load morning briefing (${escapeHtml(err.message)}).</div>`;
  }
}

function renderBriefing(payload) {
  const b = payload?.briefing;
  if (!b) return;

  // Cache + load_ms badge
  const cacheLabel = payload.cached ? "CACHED" : "FRESH";
  el.briefingCacheBadge.textContent = `${cacheLabel} · ${fmtMs(payload.load_ms)}`;
  el.briefingCacheBadge.className = `pill pill-mono ${payload.cached ? "pill-cyan" : "pill-orange"}`;

  // Grounding badge
  const gPassed = b.grounding ? b.grounding.passed !== false : true;
  el.briefingGroundingBadge.textContent = gPassed ? "✓ Grounding Verified" : "⚠ Grounding Warning";
  el.briefingGroundingBadge.className = `pill ${gPassed ? "pill-emerald" : "pill-amber"}`;
  if (b.grounding?.summary) {
    el.briefingGroundingBadge.title = b.grounding.summary;
  }

  // Date & Audio status
  el.briefingDateMeta.textContent = `${b.briefing_date || "—"} · ${(b.language || state.language).toUpperCase()}`;
  if (!state.briefingPlaying) {
    el.briefingAudioStatus.textContent = payload.audio_b64
      ? "Pre-baked broadcast audio ready"
      : "Broadcast script ready (no audio attached)";
  }

  // Script accordion
  const sentences = Array.isArray(b.sentences) ? b.sentences : [];
  el.briefingScriptMeta.textContent = `${sentences.length} sentence${sentences.length === 1 ? "" : "s"}`;
  el.briefingScriptBody.textContent = b.script || sentences.join(" ") || "No script available.";

  // Ranked Storylines
  const storylines = Array.isArray(b.storylines) ? b.storylines : [];
  if (!storylines.length) {
    el.storylinesList.innerHTML = `<div class="empty-inline">No storylines found for this slate.</div>`;
    return;
  }

  el.storylinesList.innerHTML = storylines
    .map((item) => {
      const tags = Array.isArray(item.tags) ? item.tags : [];
      const tagHtml = tags
        .map((tag) => {
          const upper = String(tag).toUpperCase();
          let extraCls = "";
          if (upper.includes("OT")) extraCls = "tag-ot";
          else if (upper.includes("UPSET")) extraCls = "tag-upset";
          else if (upper.includes("CLUTCH")) extraCls = "tag-clutch";
          return `<span class="tag-chip ${extraCls}">${escapeHtml(upper)}</span>`;
        })
        .join("");

      const favBadge = item.favorite_boost
        ? `<span class="tag-chip tag-fav" title="Boosted by favorite teams">★ FAV</span>`
        : "";

      const exc = Number.isFinite(Number(item.excitement_index))
        ? Number(item.excitement_index).toFixed(1)
        : "—";

      return `
        <div class="storyline-item ${item.favorite_boost ? "is-favorite" : ""}" data-matchup="${escapeHtml(item.matchup)}" title="Click to ask about ${escapeHtml(item.matchup)}">
          <div class="storyline-top">
            <div class="storyline-matchup-group">
              <span class="rank-badge">#${escapeHtml(item.rank)}</span>
              <span class="storyline-matchup">${escapeHtml(item.matchup)}</span>
              <span class="storyline-score">${escapeHtml(item.score_line)}</span>
            </div>
            <div class="storyline-metrics">
              ${favBadge}
              ${tagHtml}
              <span class="pill pill-mono pill-neutral" title="Excitement Index">EXC ${escapeHtml(exc)}</span>
            </div>
          </div>
          <div class="storyline-body">${escapeHtml(item.one_liner)}</div>
          ${item.top_performer ? `<div class="storyline-performer">Top: ${escapeHtml(item.top_performer)}</div>` : ""}
        </div>
      `;
    })
    .join("");
}

// ============================================================================
// WebSocket Real-Time Voice Client
// ============================================================================

function getWsUrl() {
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/ws/voice/${encodeURIComponent(state.sessionId)}`;
}

function setWsStatus(status) {
  if (status === "connected") {
    el.wsStatusDot.className = "status-dot connected";
    el.wsStatusLabel.textContent = "WS Connected";
    el.wsStatusPill.className = "pill pill-emerald";
  } else if (status === "reconnecting") {
    el.wsStatusDot.className = "status-dot reconnecting";
    el.wsStatusLabel.textContent = "WS Reconnecting…";
    el.wsStatusPill.className = "pill pill-amber";
  } else {
    el.wsStatusDot.className = "status-dot error";
    el.wsStatusLabel.textContent = "WS Offline (HTTP fallback)";
    el.wsStatusPill.className = "pill pill-rose";
  }
}

function connectWebSocket() {
  if (state.wsReconnectTimer) {
    clearTimeout(state.wsReconnectTimer);
    state.wsReconnectTimer = null;
  }
  if (state.ws) {
    try {
      state.ws.onclose = null;
      state.ws.close();
    } catch {
      // ignore
    }
    state.ws = null;
  }

  setWsStatus("reconnecting");

  try {
    const ws = new WebSocket(getWsUrl());
    state.ws = ws;

    ws.onopen = () => {
      if (state.ws !== ws) return;
      state.wsConnected = true;
      state.wsReconnectAttempt = 0;
      setWsStatus("connected");
    };

    ws.onmessage = (event) => {
      if (state.ws !== ws) return;
      let msg;
      try {
        msg = JSON.parse(event.data);
      } catch {
        return;
      }
      handleWsEvent(msg);
    };

    ws.onerror = () => {
      if (state.ws !== ws) return;
      state.wsConnected = false;
    };

    ws.onclose = () => {
      if (state.ws !== ws) return;
      state.wsConnected = false;
      setWsStatus("reconnecting");
      const delay = Math.min(10000, 1000 * Math.pow(1.8, state.wsReconnectAttempt));
      state.wsReconnectAttempt += 1;
      state.wsReconnectTimer = window.setTimeout(connectWebSocket, delay);
    };
  } catch {
    state.wsConnected = false;
    setWsStatus("offline");
  }
}

function wsSend(payload) {
  if (!state.ws || state.ws.readyState !== WebSocket.OPEN) return false;
  state.ws.send(JSON.stringify(payload));
  return true;
}

function ensureActiveAssistantMessage() {
  if (state.activeAssistantMsg) return state.activeAssistantMsg;
  const msg = {
    id: `asst-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
    role: "assistant",
    sentences: [],
    text: "",
    toolCalls: [],
    grounding: null,
    abstained: false,
    interruptedAt: null,
    ttfaMs: null,
    trace: null,
    streaming: true,
    receivedSentenceAudio: false,
  };
  state.messages.push(msg);
  state.activeAssistantMsg = msg;
  return msg;
}

function handleWsEvent(evt) {
  const type = evt?.type;

  if (type === "status") {
    setPipelineStage(evt.stage, evt.detail || "");
    return;
  }

  if (type === "transcript") {
    if (state.activeUserVoiceMsg) {
      state.activeUserVoiceMsg.text = evt.text || "(empty transcript)";
      state.activeUserVoiceMsg.sttMs = evt.stt_ms;
      state.activeUserVoiceMsg.rosterPromptUsed = evt.roster_prompt_used || "";
      state.activeUserVoiceMsg.transcribing = false;
      state.activeUserVoiceMsg = null;
    } else {
      state.messages.push({
        id: `user-${Date.now()}`,
        role: "user",
        text: evt.text || "",
        sttMs: evt.stt_ms,
        rosterPromptUsed: evt.roster_prompt_used || "",
      });
    }
    renderChatTimeline();
    return;
  }

  if (type === "tool_call") {
    const assistant = ensureActiveAssistantMessage();
    if (evt.record) {
      assistant.toolCalls.push(evt.record);
      renderChatTimeline();
    }
    return;
  }

  if (type === "sentence") {
    const assistant = ensureActiveAssistantMessage();
    const idx = typeof evt.index === "number" ? evt.index : assistant.sentences.length;
    assistant.sentences[idx] = evt.text || "";
    assistant.text = assistant.sentences.filter(Boolean).join(" ");
    if (evt.ttfa_ms !== undefined && evt.ttfa_ms !== null && assistant.ttfaMs === null) {
      assistant.ttfaMs = evt.ttfa_ms;
    }
    if (evt.audio_b64) {
      assistant.receivedSentenceAudio = true;
      enqueueSentenceAudio({
        index: idx,
        text: evt.text,
        audio_b64: evt.audio_b64,
        audio_mime: evt.audio_mime,
        messageId: assistant.id,
      });
    }
    renderChatTimeline();
    if (state.isAudioPlaying) {
      highlightSpeakingSentence(state.speakingTurnMessageId, state.speakingSentenceIndex);
    }
    return;
  }

  if (type === "turn_complete") {
    const resp = evt.response;
    finalizeAssistantTurn(resp);
    return;
  }

  if (type === "interrupted") {
    const kept = evt.kept_sentences ?? state.spokenSentencesCompleted;
    stopQueuedAudioOnly();
    if (state.activeAssistantMsg) {
      state.activeAssistantMsg.interruptedAt = kept;
      if (evt.truncated_text) {
        state.activeAssistantMsg.text = evt.truncated_text;
      }
      state.activeAssistantMsg.streaming = false;
      state.activeAssistantMsg = null;
    }
    state.isStreamingTurn = false;
    setPipelineStage("idle", `Interrupted at sentence #${kept}`);
    renderChatTimeline();
    loadTraces();
    return;
  }

  if (type === "error") {
    state.isStreamingTurn = false;
    if (state.activeAssistantMsg) {
      state.activeAssistantMsg.streaming = false;
      if (!state.activeAssistantMsg.text) {
        state.activeAssistantMsg.text = `Error: ${evt.message || "Unknown server error"}`;
      }
      state.activeAssistantMsg = null;
    }
    setPipelineStage("idle", "Error");
    showToast(evt.message || "Voice pipeline error", "error");
    renderChatTimeline();
  }
}

function finalizeAssistantTurn(resp) {
  const assistant = ensureActiveAssistantMessage();
  if (resp) {
    assistant.text = resp.answer || assistant.text;
    if (Array.isArray(resp.spoken_sentences) && resp.spoken_sentences.length) {
      assistant.sentences = resp.spoken_sentences;
    }
    assistant.abstained = Boolean(resp.abstained);
    assistant.trace = resp.trace || null;
    if (resp.trace) {
      assistant.grounding = resp.trace.grounding || null;
      if (Array.isArray(resp.trace.tool_calls) && resp.trace.tool_calls.length) {
        assistant.toolCalls = resp.trace.tool_calls;
      }
      if (resp.trace.interrupted_at_sentence !== null && resp.trace.interrupted_at_sentence !== undefined) {
        assistant.interruptedAt = resp.trace.interrupted_at_sentence;
      }
      if (resp.trace.latency?.ttfa_ms !== undefined) {
        assistant.ttfaMs = resp.trace.latency.ttfa_ms;
      }
      inspectTrace(resp.trace);
    }
    // If no streamed sentence chunks arrived (e.g., HTTP fallback), play full audio_b64
    if (!assistant.receivedSentenceAudio && resp.audio_b64 && state.withAudio) {
      enqueueSentenceAudio({
        index: 0,
        text: assistant.text,
        audio_b64: resp.audio_b64,
        audio_mime: resp.audio_mime || "audio/mpeg",
        messageId: assistant.id,
      });
    }
  }
  assistant.streaming = false;
  state.activeAssistantMsg = null;
  state.isStreamingTurn = false;
  if (!state.isAudioPlaying) {
    setPipelineStage("idle", "");
  }
  renderChatTimeline();
  loadTraces();
}

// ============================================================================
// Sending Text & Voice Turns (WS Primary + HTTP Fallback)
// ============================================================================

async function submitTextTurn(rawText) {
  const text = (rawText || "").trim();
  if (!text) return;

  // Auto barge-in if assistant is currently speaking
  if (state.isAudioPlaying || state.audioQueue.length > 0 || state.briefingPlaying) {
    triggerBargeIn(true);
  }

  state.spokenSentencesCompleted = 0;
  state.isStreamingTurn = true;

  state.messages.push({
    id: `user-${Date.now()}`,
    role: "user",
    text,
  });
  ensureActiveAssistantMessage();
  renderChatTimeline();
  setPipelineStage("thinking", "Processing query…");

  if (state.ws && state.wsConnected) {
    const ok = wsSend({
      type: "text_turn",
      text,
      language: state.language,
      with_audio: state.withAudio,
    });
    if (ok) return;
  }

  // Graceful HTTP fallback: POST /api/chat
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: text,
        session_id: state.sessionId,
        language: state.language,
        with_audio: state.withAudio,
      }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    finalizeAssistantTurn(data);
  } catch (err) {
    state.isStreamingTurn = false;
    if (state.activeAssistantMsg) {
      state.activeAssistantMsg.streaming = false;
      state.activeAssistantMsg.text = `Request failed: ${err.message}`;
      state.activeAssistantMsg = null;
    }
    setPipelineStage("idle", "Error");
    showToast(`Chat request failed: ${err.message}`, "error");
    renderChatTimeline();
  }
}

async function submitAudioBlob(blob, mimeType) {
  if (!blob || blob.size === 0) {
    showToast("Recorded audio was empty — try holding the mic a bit longer.", "info");
    return;
  }

  state.spokenSentencesCompleted = 0;
  state.isStreamingTurn = true;

  const userVoiceMsg = {
    id: `user-voice-${Date.now()}`,
    role: "user",
    text: "Transcribing voice query…",
    transcribing: true,
  };
  state.messages.push(userVoiceMsg);
  state.activeUserVoiceMsg = userVoiceMsg;
  ensureActiveAssistantMessage();
  renderChatTimeline();
  setPipelineStage("stt", "Transcribing speech…");

  if (state.ws && state.wsConnected) {
    try {
      const audio_b64 = await blobToBase64(blob);
      const sent = wsSend({
        type: "audio_turn",
        audio_b64,
        mime_type: mimeType || blob.type || "audio/webm",
        language: state.language,
        with_audio: state.withAudio,
      });
      if (sent) return;
    } catch (err) {
      showToast(`Audio encode error: ${err.message}`, "error");
    }
  }

  // Graceful HTTP fallback: POST /api/voice/turn (FormData)
  try {
    const fd = new FormData();
    fd.append("audio", blob, "voice_turn.webm");
    fd.append("session_id", state.sessionId);
    fd.append("language", state.language);
    fd.append("with_audio", String(state.withAudio));

    const res = await fetch("/api/voice/turn", {
      method: "POST",
      body: fd,
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    if (state.activeUserVoiceMsg) {
      state.activeUserVoiceMsg.text = data?.trace?.user_text || "(voice query)";
      state.activeUserVoiceMsg.sttMs = data?.trace?.latency?.stt_ms;
      state.activeUserVoiceMsg.transcribing = false;
      state.activeUserVoiceMsg = null;
    }
    finalizeAssistantTurn(data);
  } catch (err) {
    state.isStreamingTurn = false;
    if (state.activeUserVoiceMsg) {
      state.activeUserVoiceMsg.text = "(voice upload failed)";
      state.activeUserVoiceMsg.transcribing = false;
      state.activeUserVoiceMsg = null;
    }
    if (state.activeAssistantMsg) {
      state.activeAssistantMsg.streaming = false;
      state.activeAssistantMsg.text = `Voice turn failed: ${err.message}`;
      state.activeAssistantMsg = null;
    }
    setPipelineStage("idle", "Error");
    showToast(`Voice turn failed: ${err.message}`, "error");
    renderChatTimeline();
  }
}

// ============================================================================
// Microphone Recording (MediaRecorder API)
// ============================================================================

function pickSupportedAudioMime() {
  if (typeof MediaRecorder === "undefined") return "";
  const candidates = [
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/ogg;codecs=opus",
    "audio/mp4",
  ];
  for (const mime of candidates) {
    if (MediaRecorder.isTypeSupported(mime)) return mime;
  }
  return "";
}

async function startRecording() {
  showMicNotice("");

  if (
    !navigator.mediaDevices ||
    typeof navigator.mediaDevices.getUserMedia !== "function" ||
    typeof MediaRecorder === "undefined"
  ) {
    showMicNotice(
      "Microphone recording is not supported in this browser or insecure context. You can still type or click any quick-ask NBA chip below.",
    );
    return;
  }

  // Trigger barge-in immediately if assistant or briefing is currently speaking
  if (state.isAudioPlaying || state.audioQueue.length > 0 || state.briefingPlaying) {
    triggerBargeIn(true);
  }

  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    state.mediaStream = stream;
    state.audioChunks = [];

    const mimeType = pickSupportedAudioMime();
    const recorder = mimeType
      ? new MediaRecorder(stream, { mimeType })
      : new MediaRecorder(stream);

    state.mediaRecorder = recorder;
    state.isRecording = true;
    state.recordingStartedAt = Date.now();

    recorder.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) {
        state.audioChunks.push(e.data);
      }
    };

    recorder.onstop = () => {
      const finalMime = recorder.mimeType || mimeType || "audio/webm";
      const blob = new Blob(state.audioChunks, { type: finalMime });
      cleanupMediaStream();
      submitAudioBlob(blob, finalMime);
    };

    recorder.start();
    updateMicUi(true);
    setPipelineStage("stt", "Listening…");

    state.recordingTimerId = window.setInterval(() => {
      const elapsedSec = (Date.now() - state.recordingStartedAt) / 1000;
      el.micTimer.textContent = fmtTimeSec(elapsedSec);
    }, 200);
  } catch (err) {
    cleanupMediaStream();
    updateMicUi(false);
    const reason =
      err?.name === "NotAllowedError" || err?.name === "PermissionDeniedError"
        ? "Microphone permission was denied. Allow mic access in your browser address bar, or use text input & quick-ask chips below."
        : `Could not access microphone (${err?.message || "unknown error"}). Use text input below as a fallback.`;
    showMicNotice(reason);
    showToast("Microphone unavailable — text console ready.", "error");
  }
}

function stopRecording() {
  if (!state.isRecording) return;
  state.isRecording = false;
  updateMicUi(false);
  if (state.recordingTimerId) {
    clearInterval(state.recordingTimerId);
    state.recordingTimerId = null;
  }
  if (state.mediaRecorder && state.mediaRecorder.state !== "inactive") {
    try {
      state.mediaRecorder.stop();
    } catch {
      cleanupMediaStream();
    }
  } else {
    cleanupMediaStream();
  }
}

function cleanupMediaStream() {
  if (state.recordingTimerId) {
    clearInterval(state.recordingTimerId);
    state.recordingTimerId = null;
  }
  if (state.mediaStream) {
    state.mediaStream.getTracks().forEach((t) => t.stop());
    state.mediaStream = null;
  }
  state.mediaRecorder = null;
  state.isRecording = false;
}

function updateMicUi(recording) {
  el.micBtn.classList.toggle("recording", recording);
  el.micBtn.setAttribute("aria-pressed", String(recording));
  el.micBtnLabel.textContent = recording ? "Recording… Release / Click" : "Hold to Talk";
  el.micTimer.classList.toggle("hidden", !recording);
  if (!recording) el.micTimer.textContent = "0:00";
}

// ============================================================================
// Chat Timeline Rendering
// ============================================================================

function renderChatTimeline() {
  if (!state.messages.length) {
    el.chatTimeline.innerHTML = "";
    el.chatTimeline.appendChild(el.welcomeBanner);
    el.welcomeBanner.classList.remove("hidden");
    return;
  }

  const inspectedId = state.inspectedTrace?.turn_id || null;

  const html = state.messages
    .map((m) => {
      if (m.role === "user") {
        const sttBadge =
          m.sttMs !== undefined && m.sttMs !== null
            ? `<span class="pill pill-mono pill-neutral" title="${escapeHtml(m.rosterPromptUsed ? `Roster bias: ${m.rosterPromptUsed}` : "Speech-to-text latency")}">STT ${escapeHtml(fmtMs(m.sttMs))}</span>`
            : "";
        return `
          <div class="msg-row user">
            <div class="msg-bubble">${escapeHtml(m.text)}</div>
            ${sttBadge ? `<div class="msg-sub-meta">${sttBadge}</div>` : ""}
          </div>
        `;
      }

      // Assistant bubble
      const toolsHtml =
        Array.isArray(m.toolCalls) && m.toolCalls.length
          ? `<div class="msg-tools-strip">${m.toolCalls
              .map((tc) => {
                const failed = tc.success === false;
                const rows = tc.row_count !== undefined ? ` · ${tc.row_count}r` : "";
                const dur = tc.duration_ms !== undefined ? ` · ${fmtMs(tc.duration_ms)}` : "";
                return `<span class="tool-pill ${failed ? "failed" : ""}">${escapeHtml(tc.tool_name)}${escapeHtml(rows)}${escapeHtml(dur)}</span>`;
              })
              .join("")}</div>`
          : "";

      let bodyHtml = "";
      if (Array.isArray(m.sentences) && m.sentences.length) {
        bodyHtml = m.sentences
          .map((s, idx) => {
            if (!s) return "";
            const isSpeakingThis =
              state.isAudioPlaying &&
              state.speakingTurnMessageId === m.id &&
              state.speakingSentenceIndex === idx;
            return `<span class="msg-sentence ${isSpeakingThis ? "speaking-now" : ""}" data-msg-id="${escapeHtml(m.id)}" data-sent-idx="${idx}">${escapeHtml(s)}</span> `;
          })
          .join("");
      } else if (m.text) {
        bodyHtml = escapeHtml(m.text);
      } else if (m.streaming) {
        bodyHtml = `<span class="muted-xs">Thinking &amp; querying NBA warehouse…</span>`;
      }

      if (m.streaming) {
        bodyHtml += `<span class="streaming-cursor" aria-hidden="true"></span>`;
      }

      const badges = [];
      if (m.grounding) {
        if (m.grounding.passed) {
          badges.push(`<span class="pill pill-emerald" title="${escapeHtml(m.grounding.summary || "Numeric grounding verified")}">✓ Verified</span>`);
        } else {
          badges.push(`<span class="pill pill-amber" title="${escapeHtml(m.grounding.summary || "Unverified numbers detected")}">⚠ Warning</span>`);
        }
      }
      if (m.abstained) {
        badges.push(`<span class="pill pill-violet">Abstained</span>`);
      }
      if (m.interruptedAt !== null && m.interruptedAt !== undefined) {
        badges.push(`<span class="pill pill-rose">Interrupted at sentence #${escapeHtml(m.interruptedAt)}</span>`);
      }
      if (m.ttfaMs !== null && m.ttfaMs !== undefined) {
        badges.push(`<span class="pill pill-mono pill-cyan">TTFA ${escapeHtml(fmtMs(m.ttfaMs))}</span>`);
      }

      const traceTurnId = m.trace?.turn_id || "";
      const inspectBtn = m.trace
        ? `<button type="button" class="inspect-link-btn" data-inspect-msg="${escapeHtml(m.id)}">Inspect Trace</button>`
        : "";

      const metaRow =
        badges.length || inspectBtn
          ? `<div class="msg-meta-row">${badges.join("")}${inspectBtn}</div>`
          : "";

      const isSelected = Boolean(inspectedId && traceTurnId === inspectedId);

      return `
        <div class="msg-row assistant ${isSelected ? "selected-trace" : ""}">
          <div class="msg-bubble">
            ${toolsHtml}
            <div class="msg-text">${bodyHtml}</div>
            ${metaRow}
          </div>
        </div>
      `;
    })
    .join("");

  el.chatTimeline.innerHTML = html;
  el.chatTimeline.scrollTop = el.chatTimeline.scrollHeight;
}

// ============================================================================
// Tab 1: Latency Waterfall, Entity Resolution, Tools & Grounding Inspector
// ============================================================================

function inspectTrace(trace) {
  if (!trace) return;
  state.inspectedTrace = trace;

  el.inspectedTurnId.textContent = trace.turn_id ? `#${trace.turn_id.slice(0, 12)}` : "Latest turn";
  el.inspectedProviders.textContent = `${trace.provider_llm || "—"} · ${trace.provider_stt || "—"} · ${trace.provider_tts || "—"}`;

  renderWaterfall(trace.latency || {});
  renderEntityInspector(trace.resolved_entities || {});
  renderToolsInspector(trace.tool_calls || []);
  renderGroundingInspector(trace.grounding || null);
  renderLatestEconomicsCard(trace.economics || null);
  renderChatTimeline();
  highlightActiveTraceRow(trace.turn_id);
}

function renderWaterfall(lat) {
  const vad = Number(lat.vad_ms) || 0;
  const stt = Number(lat.stt_ms) || 0;
  const entity = Number(lat.entity_resolve_ms) || 0;
  const tools = Number(lat.tools_ms) || 0;
  const llmTtft = Number(lat.llm_ttft_ms) || 0;
  const ttsFirst = Number(lat.tts_first_chunk_ms) || 0;
  const verifier = Number(lat.verifier_ms) || 0;
  const llmTotal = Number(lat.llm_total_ms) || 0;
  const ttfa = Number(lat.ttfa_ms) || 0;
  const total = Number(lat.total_ms) || 0;

  el.wfTtfaVal.textContent = fmtMs(ttfa);
  el.wfTotalVal.textContent = fmtMs(total);
  el.wfTtftToolsVal.textContent = `${fmtMs(llmTtft)} / ${fmtMs(tools)}`;

  const stages = [
    { key: "vad", label: "VAD", ms: vad, color: "wf-color-vad" },
    { key: "stt", label: "STT", ms: stt, color: "wf-color-stt" },
    { key: "entity", label: "Entity Resolve", ms: entity, color: "wf-color-entity" },
    { key: "tools", label: "Tools (SQL/RAG)", ms: tools, color: "wf-color-tools" },
    { key: "llm", label: "LLM TTFT", ms: llmTtft, color: "wf-color-llm" },
    { key: "tts", label: "TTS 1st Chunk", ms: ttsFirst, color: "wf-color-tts" },
    { key: "verifier", label: "Grounding Verifier", ms: verifier, color: "wf-color-verifier" },
  ];

  const sumStages = stages.reduce((acc, s) => acc + s.ms, 0);
  const scaleMax = Math.max(total, ttfa, sumStages, llmTotal, 1);
  el.wfScaleLabel.textContent = `Scale: ${fmtMs(scaleMax)}`;

  // Stacked summary bar (TTFA path)
  const stackedSum = Math.max(sumStages, 1);
  el.waterfallStacked.innerHTML = stages
    .filter((s) => s.ms > 0)
    .map((s) => {
      const pct = Math.max(1.5, (s.ms / stackedSum) * 100);
      return `<div class="wf-seg ${s.color}" style="width:${pct.toFixed(2)}%" title="${escapeHtml(s.label)}: ${escapeHtml(fmtMs(s.ms))}"></div>`;
    })
    .join("");

  // Layered waterfall rows with sequential cumulative offsets
  let cursor = 0;
  el.waterfallRows.innerHTML = stages
    .map((s) => {
      const leftPct = Math.min(97, (cursor / scaleMax) * 100);
      const widthPct = s.ms > 0 ? Math.max(1.5, Math.min(100 - leftPct, (s.ms / scaleMax) * 100)) : 0;
      cursor += s.ms;
      return `
        <div class="wf-row">
          <span class="wf-label">${escapeHtml(s.label)}</span>
          <div class="wf-track" title="${escapeHtml(s.label)}: ${escapeHtml(fmtMs(s.ms))}">
            ${s.ms > 0 ? `<div class="wf-bar ${s.color}" style="left:${leftPct.toFixed(2)}%;width:${widthPct.toFixed(2)}%"></div>` : ""}
          </div>
          <span class="wf-ms">${escapeHtml(fmtMs(s.ms))}</span>
        </div>
      `;
    })
    .join("");
}

function renderEntityInspector(ent) {
  const teams = Array.isArray(ent.teams) ? ent.teams : [];
  const players = Array.isArray(ent.players) ? ent.players : [];
  const rawMatches = ent.raw_matches && typeof ent.raw_matches === "object" ? Object.entries(ent.raw_matches) : [];
  const usedCoref = Boolean(ent.used_coreference);

  el.entityCorefBadge.textContent = usedCoref ? "Coreference Resolved" : "Direct Entities";
  el.entityCorefBadge.className = `pill ${usedCoref ? "pill-violet" : "pill-neutral"}`;

  if (!teams.length && !players.length && !ent.date_ref && !rawMatches.length) {
    el.entityInspector.innerHTML = `<div class="empty-inline">No specific NBA entities resolved for this turn.</div>`;
    return;
  }

  const teamChips = teams.length
    ? teams.map((t) => `<span class="pill pill-orange pill-mono">${escapeHtml(t)}</span>`).join("")
    : `<span class="muted-xs">None</span>`;

  const playerChips = players.length
    ? players.map((p) => `<span class="pill pill-cyan">${escapeHtml(p)}</span>`).join("")
    : `<span class="muted-xs">None</span>`;

  const rawHtml = rawMatches.length
    ? rawMatches
        .map(([k, v]) => `<span class="raw-match-chip">${escapeHtml(k)} → ${escapeHtml(v)}</span>`)
        .join("")
    : `<span class="muted-xs">None</span>`;

  el.entityInspector.innerHTML = `
    <div class="entity-grid">
      <div class="entity-row">
        <span class="entity-key">Teams</span>
        <div class="chip-wrap">${teamChips}</div>
      </div>
      <div class="entity-row">
        <span class="entity-key">Players</span>
        <div class="chip-wrap">${playerChips}</div>
      </div>
      ${
        ent.date_ref
          ? `<div class="entity-row"><span class="entity-key">Date Ref</span><span class="pill pill-mono pill-neutral">${escapeHtml(ent.date_ref)}</span></div>`
          : ""
      }
      <div class="entity-row">
        <span class="entity-key">Matches</span>
        <div class="raw-match-list">${rawHtml}</div>
      </div>
    </div>
  `;
}

function renderToolsInspector(toolCalls) {
  const list = Array.isArray(toolCalls) ? toolCalls : [];
  el.toolsCountBadge.textContent = `${list.length} call${list.length === 1 ? "" : "s"}`;

  if (!list.length) {
    el.toolsInspector.innerHTML = `<div class="empty-inline">No tool calls executed for this turn.</div>`;
    return;
  }

  el.toolsInspector.innerHTML = list
    .map((tc) => {
      const ok = tc.success !== false;
      const argsJson = JSON.stringify(tc.arguments || {}, null, 2);
      const errBlock = tc.error
        ? `<pre class="json-pre" style="color:#fda4af">Error: ${escapeHtml(tc.error)}</pre>`
        : "";
      return `
        <details class="tool-detail-card">
          <summary>
            <span class="tool-detail-name">${escapeHtml(tc.tool_name)}</span>
            <span class="tool-detail-meta">
              <span class="pill ${ok ? "pill-emerald" : "pill-rose"}">${ok ? "OK" : "ERR"}</span>
              <span>${escapeHtml(tc.row_count ?? 0)} rows</span>
              <span>${escapeHtml(fmtMs(tc.duration_ms))}</span>
            </span>
          </summary>
          <pre class="json-pre">${escapeHtml(argsJson)}</pre>
          ${errBlock}
        </details>
      `;
    })
    .join("");
}

function renderGroundingInspector(grounding) {
  if (!grounding) {
    el.groundingStatusPill.textContent = "—";
    el.groundingStatusPill.className = "pill pill-neutral";
    el.groundingInspector.innerHTML = `<div class="empty-inline">No grounding check recorded.</div>`;
    return;
  }

  const passed = Boolean(grounding.passed);
  const checked = Array.isArray(grounding.checked_numbers) ? grounding.checked_numbers : [];
  const unverified = Array.isArray(grounding.unverified_numbers) ? grounding.unverified_numbers : [];
  const voiceIssues = Array.isArray(grounding.voice_style_issues) ? grounding.voice_style_issues : [];

  el.groundingStatusPill.textContent = passed ? "✓ PASS" : "⚠ REVIEW";
  el.groundingStatusPill.className = `pill ${passed ? "pill-emerald" : "pill-rose"}`;

  const checkedHtml = checked.length
    ? checked.map((n) => `<span class="num-chip ok">${escapeHtml(n)}</span>`).join("")
    : `<span class="muted-xs">No numeric claims</span>`;

  const unverifiedHtml = unverified.length
    ? unverified.map((n) => `<span class="num-chip bad">${escapeHtml(n)}</span>`).join("")
    : `<span class="muted-xs">0 unverified</span>`;

  const voiceHtml = voiceIssues.length
    ? `<ul class="voice-issues-list">${voiceIssues.map((i) => `<li>${escapeHtml(i)}</li>`).join("")}</ul>`
    : `<span class="pill pill-emerald">✓ Voice-style compliant (concise, spoken-ready)</span>`;

  el.groundingInspector.innerHTML = `
    <div class="grounding-banner ${passed ? "pass" : "fail"}">
      <strong>${passed ? "Numeric Grounding Verified" : "Unverified Numbers Flagged"}</strong>
      <span class="mono">${escapeHtml(checked.length - unverified.length)}/${escapeHtml(checked.length)} verified</span>
    </div>
    ${grounding.summary ? `<div class="muted-xs">${escapeHtml(grounding.summary)}</div>` : ""}
    <div class="entity-grid">
      <div class="entity-row">
        <span class="entity-key">Checked</span>
        <div class="chip-wrap">${checkedHtml}</div>
      </div>
      <div class="entity-row">
        <span class="entity-key">Unverified</span>
        <div class="chip-wrap">${unverifiedHtml}</div>
      </div>
      <div class="entity-row">
        <span class="entity-key">Voice Style</span>
        <div>${voiceHtml}</div>
      </div>
    </div>
  `;
}

// ============================================================================
// Tab 2: Unit Economics & Session Traces
// ============================================================================

function renderLatestEconomicsCard(econ) {
  if (!econ) return;
  const actual = Number(econ.actual_cost_usd) || 0;
  const projOpenai = Number(econ.projected_openai_1k_turns_usd) || 0;
  const projEleven = Number(econ.projected_elevenlabs_1k_turns_usd) || 0;
  const projTotal = projOpenai + projEleven;

  el.econActualCost.textContent = fmtUsd(actual, actual === 0 ? 2 : 4);
  el.econActualMeta.textContent = `${econ.prompt_tokens ?? 0} prompt · ${econ.completion_tokens ?? 0} comp tok · ${econ.tts_characters ?? 0} TTS chars`;
  el.econProjectedTotal.textContent = fmtUsd(projTotal, 2);
  el.econProjectedBreakdown.textContent = `GPT-4o+Whisper: ${fmtUsd(projOpenai, 2)} · ElevenLabs: ${fmtUsd(projEleven, 2)}`;
}

async function loadTraces() {
  try {
    const res = await fetch("/api/traces?limit=25");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    const traces = Array.isArray(data.traces) ? data.traces : [];
    state.recentTraces = traces;
    state.tracesSummary = data.summary || {};
    renderTracesPanel(traces, state.tracesSummary);

    // If nothing inspected yet, populate Tab 1 with the latest trace
    if (!state.inspectedTrace && traces.length) {
      inspectTrace(traces[traces.length - 1]);
    }
  } catch {
    // Keep silent on initial load if server hasn't created traces yet
  }
}

function renderTracesPanel(traces, summary) {
  const totalTurns = summary.total_turns ?? summary.trace_count ?? traces.length;
  el.tracesCountLabel.textContent = `${totalTurns} turn${totalTurns === 1 ? "" : "s"}`;
  el.statTotalTurns.textContent = String(Math.round(Number(totalTurns) || 0));
  el.statP50Ttfa.textContent = totalTurns ? fmtMs(summary.p50_ttfa_ms) : "—";
  el.statP95Ttfa.textContent = totalTurns ? fmtMs(summary.p95_ttfa_ms) : "—";
  el.statGroundingRate.textContent = totalTurns ? fmtPct(summary.grounding_pass_rate) : "—";

  // Aggregate unit economics across session traces if available
  if (traces.length) {
    const totalActual = traces.reduce((acc, t) => acc + (Number(t.economics?.actual_cost_usd) || 0), 0);
    const avgOpenai =
      traces.reduce((acc, t) => acc + (Number(t.economics?.projected_openai_1k_turns_usd) || 0), 0) /
      traces.length;
    const avgEleven =
      traces.reduce((acc, t) => acc + (Number(t.economics?.projected_elevenlabs_1k_turns_usd) || 0), 0) /
      traces.length;
    const latest = traces[traces.length - 1];

    el.econActualCost.textContent = fmtUsd(totalActual, totalActual === 0 ? 2 : 4);
    el.econActualMeta.textContent = `Latest: ${latest.economics?.prompt_tokens ?? 0}p / ${latest.economics?.completion_tokens ?? 0}c tok · ${latest.economics?.tts_characters ?? 0} chars`;
    el.econProjectedTotal.textContent = fmtUsd(avgOpenai + avgEleven, 2);
    el.econProjectedBreakdown.textContent = `GPT-4o+Whisper: ${fmtUsd(avgOpenai, 2)} · ElevenLabs: ${fmtUsd(avgEleven, 2)}`;
  }

  if (!traces.length) {
    el.tracesTbody.innerHTML = `<tr><td colspan="5" class="empty-cell">No recorded turns yet.</td></tr>`;
    return;
  }

  // Show newest first
  const ordered = [...traces].reverse();
  const activeId = state.inspectedTrace?.turn_id || null;

  el.tracesTbody.innerHTML = ordered
    .map((t) => {
      const passed = t.grounding?.passed !== false;
      const toolCount = Array.isArray(t.tool_calls) ? t.tool_calls.length : 0;
      const isSelected = activeId && t.turn_id === activeId;
      const intr =
        t.interrupted_at_sentence !== null && t.interrupted_at_sentence !== undefined
          ? ` <span class="pill pill-rose" title="Barge-in">INT#${escapeHtml(t.interrupted_at_sentence)}</span>`
          : "";
      return `
        <tr class="clickable-row ${isSelected ? "active-row" : ""}" data-trace-id="${escapeHtml(t.turn_id)}">
          <td class="query-cell" title="${escapeHtml(t.user_text)}">${escapeHtml(t.user_text)}${intr}</td>
          <td class="num">${toolCount}</td>
          <td class="num">${escapeHtml(fmtMs(t.latency?.ttfa_ms))}</td>
          <td class="num">${escapeHtml(fmtMs(t.latency?.total_ms))}</td>
          <td><span class="pill ${passed ? "pill-emerald" : "pill-rose"}">${passed ? "PASS" : "WARN"}</span></td>
        </tr>
      `;
    })
    .join("");
}

function highlightActiveTraceRow(turnId) {
  const rows = el.tracesTbody.querySelectorAll("tr[data-trace-id]");
  rows.forEach((row) => {
    row.classList.toggle("active-row", row.getAttribute("data-trace-id") === turnId);
  });
}

// ============================================================================
// Tab 3: Eval Ablation Results
// ============================================================================

async function loadEvals() {
  try {
    const res = await fetch("/api/evals/latest");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    state.evalsData = data;
    renderEvals(data);
  } catch (err) {
    el.evalsContainer.innerHTML = `<div class="empty-inline">Could not fetch eval results (${escapeHtml(err.message)}).</div>`;
  }
}

function scoreColorClass(val) {
  const n = Number(val);
  if (!Number.isFinite(n)) return "";
  const ratio = n <= 1.0001 ? n : n / 100;
  if (ratio >= 0.85) return "metric-cell-good";
  if (ratio >= 0.65) return "metric-cell-mid";
  return "metric-cell-low";
}

function renderEvals(data) {
  if (!data || !data.available || !Array.isArray(data.variants) || !data.variants.length) {
    el.evalsGeneratedAt.textContent = "Not run yet";
    el.evalsContainer.innerHTML = `
      <div class="eval-empty-card">
        <strong>No evaluation ablation artifact found yet.</strong>
        <span class="muted-xs">Run the offline ablation harness to populate Tool Acc, Entity Acc, Numeric Acc, Grounding Pass, Abstention F1, Voice OK, and P50 TTFA comparisons:</span>
        <code>python -m nba_voice_agent.evals.runner</code>
      </div>
    `;
    return;
  }

  el.evalsGeneratedAt.textContent = data.generated_at_utc
    ? `Generated ${new Date(data.generated_at_utc).toLocaleString()}`
    : `${data.variants.length} variants`;

  const rowsHtml = data.variants
    .map((v) => {
      return `
        <tr>
          <td class="eval-variant-name" title="${escapeHtml(v.total_cases)} eval cases">
            ${escapeHtml(v.variant_name)}
            <div class="muted-xs">${escapeHtml(v.total_cases)} cases</div>
          </td>
          <td class="num ${scoreColorClass(v.tool_selection_accuracy)}">${escapeHtml(fmtPct(v.tool_selection_accuracy))}</td>
          <td class="num ${scoreColorClass(v.entity_resolution_accuracy)}">${escapeHtml(fmtPct(v.entity_resolution_accuracy))}</td>
          <td class="num ${scoreColorClass(v.numeric_grounding_accuracy)}">${escapeHtml(fmtPct(v.numeric_grounding_accuracy))}</td>
          <td class="num ${scoreColorClass(v.grounding_pass_rate)}">${escapeHtml(fmtPct(v.grounding_pass_rate))}</td>
          <td class="num ${scoreColorClass(v.abstention_f1)}">${escapeHtml(fmtPct(v.abstention_f1))}</td>
          <td class="num ${scoreColorClass(v.voice_compliance_rate)}">${escapeHtml(fmtPct(v.voice_compliance_rate))}</td>
          <td class="num">${escapeHtml(fmtMs(v.p50_ttfa_ms))}</td>
        </tr>
      `;
    })
    .join("");

  const casesDetailsHtml = data.variants
    .filter((v) => Array.isArray(v.cases) && v.cases.length)
    .map((v) => {
      const caseRows = v.cases
        .map(
          (c) => `
          <tr>
            <td class="mono">${escapeHtml(c.case_id)}</td>
            <td>${escapeHtml(c.category)}</td>
            <td class="num ${scoreColorClass(c.tool_accuracy)}">${escapeHtml(fmtPct(c.tool_accuracy))}</td>
            <td class="num ${scoreColorClass(c.numeric_accuracy)}">${escapeHtml(fmtPct(c.numeric_accuracy))}</td>
            <td><span class="pill ${c.grounding_passed ? "pill-emerald" : "pill-rose"}">${c.grounding_passed ? "PASS" : "FAIL"}</span></td>
            <td class="num">${escapeHtml(fmtMs(c.ttfa_ms))}</td>
          </tr>`,
        )
        .join("");

      return `
        <details class="eval-cases-accordion">
          <summary>Inspect ${escapeHtml(v.cases.length)} cases · <span class="mono">${escapeHtml(v.variant_name)}</span></summary>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Case</th>
                  <th>Category</th>
                  <th class="num">Tool</th>
                  <th class="num">Num</th>
                  <th>Ground</th>
                  <th class="num">TTFA</th>
                </tr>
              </thead>
              <tbody>${caseRows}</tbody>
            </table>
          </div>
        </details>
      `;
    })
    .join("");

  el.evalsContainer.innerHTML = `
    <div class="table-wrap">
      <table class="data-table">
        <thead>
          <tr>
            <th>Variant</th>
            <th class="num">Tool Acc</th>
            <th class="num">Entity Acc</th>
            <th class="num">Numeric Acc</th>
            <th class="num">Grounding Pass</th>
            <th class="num">Abstention F1</th>
            <th class="num">Voice OK</th>
            <th class="num">P50 TTFA</th>
          </tr>
        </thead>
        <tbody>${rowsHtml}</tbody>
      </table>
    </div>
    ${casesDetailsHtml}
  `;
}

// ============================================================================
// Header Actions: Health, Language, Favorite Teams, Sync ESPN Live
// ============================================================================

async function loadHealth() {
  try {
    const res = await fetch("/health");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();

    state.latestDate = data.latest_date || null;
    if (data.providers) {
      state.providers = data.providers;
      el.providersPill.textContent = `LLM: ${data.providers.llm || "—"} · STT: ${data.providers.stt || "—"} · TTS: ${data.providers.tts || "—"}`;
    }
    el.slateDatePill.textContent = `Slate: ${data.latest_date || "—"}`;

    if (data.language === "es" || data.language === "en") {
      state.language = data.language;
      syncLanguageUi();
    }
    if (Array.isArray(data.favorite_teams) && data.favorite_teams.length) {
      state.favoriteTeams = data.favorite_teams;
      el.favoritesInput.value = data.favorite_teams.join(", ");
    }
  } catch {
    el.providersPill.textContent = "Backend unreachable";
  }
}

function syncLanguageUi() {
  el.langEsBtn.classList.toggle("active", state.language === "es");
  el.langEnBtn.classList.toggle("active", state.language === "en");
  el.chatInput.placeholder =
    state.language === "es"
      ? "Pregunta por los partidos de anoche, box scores, clutch o lesiones…"
      : "Ask about last night's NBA slate, box scores, clutch plays, or injuries…";
  renderQuickPrompts();
}

function renderQuickPrompts() {
  const prompts = QUICK_PROMPTS[state.language] || QUICK_PROMPTS.es;
  el.promptChips.innerHTML = prompts
    .map(
      (q) =>
        `<button type="button" class="prompt-chip" data-prompt="${escapeHtml(q)}">${escapeHtml(q)}</button>`,
    )
    .join("");
}

async function saveConfig({ favoriteTeams = state.favoriteTeams, language = state.language } = {}) {
  try {
    const res = await fetch("/api/config/favorites", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        favorite_teams: favoriteTeams,
        language,
      }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    state.favoriteTeams = Array.isArray(data.favorite_teams) ? data.favorite_teams : favoriteTeams;
    state.language = data.language === "en" ? "en" : "es";
    el.favoritesInput.value = state.favoriteTeams.join(", ");
    syncLanguageUi();
    showToast(`Saved config: ${state.language.toUpperCase()} · ★ ${state.favoriteTeams.join(", ")}`, "success");
    await loadBriefing({ refresh: false });
  } catch (err) {
    showToast(`Failed to save preferences: ${err.message}`, "error");
  }
}

async function syncEspnLive() {
  el.syncEspnBtn.disabled = true;
  el.syncSpinner.classList.remove("hidden");
  el.syncIcon.classList.add("hidden");
  el.syncBtnLabel.textContent = "Syncing…";

  try {
    const res = await fetch("/api/sync", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ date: null, source: "espn" }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    if (data.latest_date) {
      state.latestDate = data.latest_date;
      el.slateDatePill.textContent = `Slate: ${data.latest_date}`;
    }
    const countsText = data.counts
      ? Object.entries(data.counts)
          .map(([k, v]) => `${k}: ${v}`)
          .join(", ")
      : "synced";
    showToast(`ESPN sync complete (${data.latest_date || "latest"}) — ${countsText}`, "success", 4500);
    await loadBriefing({ refresh: true });
  } catch (err) {
    showToast(`ESPN sync failed: ${err.message}`, "error");
  } finally {
    el.syncEspnBtn.disabled = false;
    el.syncSpinner.classList.add("hidden");
    el.syncIcon.classList.remove("hidden");
    el.syncBtnLabel.textContent = "Sync ESPN Live";
  }
}

// ============================================================================
// Inspector Tabs Switching
// ============================================================================

function switchTab(tabName) {
  el.tabButtons.forEach((btn) => {
    const active = btn.dataset.tab === tabName;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", String(active));
  });
  Object.entries(el.tabPanels).forEach(([name, panel]) => {
    panel.classList.toggle("active", name === tabName);
  });

  if (tabName === "economics") loadTraces();
  if (tabName === "evals") loadEvals();
}

// ============================================================================
// Event Listeners Binding
// ============================================================================

function bindEvents() {
  // Language toggle
  el.langEsBtn.addEventListener("click", () => {
    if (state.language === "es") return;
    state.language = "es";
    syncLanguageUi();
    saveConfig({ language: "es" });
  });

  el.langEnBtn.addEventListener("click", () => {
    if (state.language === "en") return;
    state.language = "en";
    syncLanguageUi();
    saveConfig({ language: "en" });
  });

  // Favorite teams form
  el.favoritesForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const parsed = el.favoritesInput.value
      .split(/[\s,;]+/)
      .map((t) => t.trim().toUpperCase())
      .filter((t) => /^[A-Z]{2,4}$/.test(t));
    if (!parsed.length) {
      showToast("Enter 3-letter NBA team codes (e.g. BOS, LAL, DEN).", "error");
      return;
    }
    saveConfig({ favoriteTeams: Array.from(new Set(parsed)) });
  });

  // Sync ESPN
  el.syncEspnBtn.addEventListener("click", syncEspnLive);

  // Briefing buttons
  el.playBriefingBtn.addEventListener("click", playBriefingAudio);
  el.refreshBriefingBtn.addEventListener("click", () => loadBriefing({ refresh: true }));

  // Seek briefing progress bar
  el.briefingProgressTrack.addEventListener("click", (e) => {
    if (!state.briefingAudio || !Number.isFinite(state.briefingAudio.duration)) return;
    const rect = el.briefingProgressTrack.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    state.briefingAudio.currentTime = ratio * state.briefingAudio.duration;
  });

  // Click a storyline card -> ask about that game
  el.storylinesList.addEventListener("click", (e) => {
    const card = e.target.closest(".storyline-item");
    if (!card) return;
    const matchup = card.getAttribute("data-matchup");
    if (!matchup) return;
    const q =
      state.language === "es"
        ? `Cuéntame más sobre el partido ${matchup} y los cuatro factores clave.`
        : `Tell me more about ${matchup} and the key four factors.`;
    submitTextTurn(q);
  });

  // TTS toggle
  el.ttsToggle.addEventListener("change", () => {
    state.withAudio = el.ttsToggle.checked;
    if (!state.withAudio) {
      stopQueuedAudioOnly();
    }
  });

  // Clear / New session
  el.clearChatBtn.addEventListener("click", () => {
    triggerBargeIn(false);
    stopBriefingAudio();
    state.sessionId = generateSessionId();
    state.messages = [];
    state.activeAssistantMsg = null;
    state.activeUserVoiceMsg = null;
    state.isStreamingTurn = false;
    setPipelineStage("idle", "New session");
    renderChatTimeline();
    connectWebSocket();
    showToast(`Started new session (${state.sessionId})`, "info", 2400);
  });

  // Quick-ask prompt chips
  el.promptChips.addEventListener("click", (e) => {
    const chip = e.target.closest(".prompt-chip");
    if (!chip) return;
    const prompt = chip.getAttribute("data-prompt");
    if (prompt) submitTextTurn(prompt);
  });

  // Text form submit
  el.chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const text = el.chatInput.value;
    if (!text.trim()) return;
    el.chatInput.value = "";
    submitTextTurn(text);
  });

  // Chat timeline click -> Inspect Trace button
  el.chatTimeline.addEventListener("click", (e) => {
    const btn = e.target.closest(".inspect-link-btn");
    if (!btn) return;
    const msgId = btn.getAttribute("data-inspect-msg");
    const msg = state.messages.find((m) => m.id === msgId);
    if (msg?.trace) {
      inspectTrace(msg.trace);
      switchTab("waterfall");
    }
  });

  // Hold-to-Talk / Click-to-Toggle Mic Button
  el.micBtn.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 && e.pointerType === "mouse") return;
    e.preventDefault();
    if (state.isRecording) {
      stopRecording();
      return;
    }
    state.micPointerDownAt = Date.now();
    state.micHoldMode = true;
    startRecording();
  });

  const handlePointerRelease = () => {
    if (!state.micHoldMode) return;
    state.micHoldMode = false;
    const heldMs = Date.now() - state.micPointerDownAt;
    // If held longer than 350ms, treat as push-to-talk and stop on release;
    // otherwise keep recording so a quick click works as click-to-toggle!
    if (heldMs >= 350 && state.isRecording) {
      stopRecording();
    }
  };

  window.addEventListener("pointerup", handlePointerRelease);
  window.addEventListener("pointercancel", handlePointerRelease);

  // Barge-In (Interrupt) button
  el.bargeInBtn.addEventListener("click", () => {
    triggerBargeIn(true);
  });

  // Keyboard shortcut: Escape triggers barge-in when speaking
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !el.bargeInBtn.disabled) {
      triggerBargeIn(true);
    }
  });

  // Inspector Tabs
  el.tabButtons.forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  // Tab 2: Refresh & Clickable Trace Rows
  el.refreshTracesBtn.addEventListener("click", loadTraces);
  el.tracesTbody.addEventListener("click", (e) => {
    const row = e.target.closest("tr[data-trace-id]");
    if (!row) return;
    const id = row.getAttribute("data-trace-id");
    const found = state.recentTraces.find((t) => t.turn_id === id);
    if (found) {
      inspectTrace(found);
      switchTab("waterfall");
    }
  });

  // Tab 3: Refresh Evals
  el.refreshEvalsBtn.addEventListener("click", loadEvals);
}

// ============================================================================
// Bootstrap
// ============================================================================

async function init() {
  bindEvents();
  syncLanguageUi();
  updateBargeInButtonState();

  await loadHealth();
  connectWebSocket();

  // Load briefing, traces, and evals in parallel
  await Promise.allSettled([
    loadBriefing({ refresh: false }),
    loadTraces(),
    loadEvals(),
  ]);
}

init();
