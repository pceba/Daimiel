/**
 * NBA Morning Voice Agent — Light-Mode HappyRobot × Linear × NBA Studio
 * Pure vanilla ES module · Zero CDN dependencies · Strict XSS escaping
 */

// ============================================================================
// Localization & Presets
// ============================================================================

const VOICE_TOPICS = {
  es: [
    { label: "Resumen de anoche", prompt: "Dame un resumen rápido de los partidos de anoche en la NBA." },
    { label: "¿Cómo jugó Luka?", prompt: "¿Cómo jugó Luka Doncic anoche?" },
    { label: "Partidos apretados", prompt: "¿Qué partidos apretados o de prórroga hubo anoche?" },
    { label: "Últimas lesiones", prompt: "¿Cuáles son las últimas lesiones importantes de la NBA?" },
  ],
  en: [
    { label: "Last night's recap", prompt: "Give me a quick recap of last night's NBA games." },
    { label: "How did Luka play?", prompt: "How did Luka Doncic play last night?" },
    { label: "Close games", prompt: "Which close or overtime games happened last night?" },
    { label: "Latest injuries", prompt: "What are the latest NBA injury updates?" },
  ],
};

const PROVIDER_META = {
  gemini: { defaultModel: "gemini-3-flash-preview", needsKey: true },
  groq: { defaultModel: "llama-3.3-70b-versatile", needsKey: true },
  openai: { defaultModel: "gpt-4.1-mini", needsKey: true },
  ollama: { defaultModel: "qwen3.5:4b", needsKey: false },
  mock: { defaultModel: "mock-deterministic", needsKey: false },
};

const I18N = {
  es: {
    ready: "Listo",
    listening: "Escuchando…",
    thinking: "Consultando datos NBA…",
    speaking: "Hablando…",
    briefing: "Reproduciendo resumen…",
    interrupted: "Interrumpido",
    syncBtn: "Actualizar NBA",
    syncing: "Actualizando…",
    connectBtn: "Conectar IA",
    inspectorBtn: "Inspector",
    briefingBtn: "Escuchar resumen de hoy",
    briefingStop: "Detener",
    talkBtn: "Hablar con el agente",
    listeningBtn: "Escuchando…",
    sendVoiceBtn: "Enviar voz",
    interruptBtn: "Interrumpir",
    endCallBtn: "Colgar",
    callActive: "Llamada activa",
    you: "Tú",
    placeholder:
      "Pulsa <strong>Escuchar resumen de hoy</strong> o inicia una conversación por voz sobre la última jornada NBA.",
    scoreboardHeading: "Partidos",
    scoreboardHint: "Pulsa cualquier partido para escucharlo",
    noGames: "No hay partidos disponibles para esta fecha.",
    verifiedBox: "Box score verificado",
    verifiedSources: "fuentes NBA verificadas",
    groundingWarn: "Revisar datos numéricos",
    liveBadge: "EN VIVO",
    scheduledBadge: "PRÓXIMO",
    finalBadge: "FINAL",
    fetchModelsBtn: "Cargar modelos de mi API",
    fetchingModels: "Cargando…",
    detectOllamaBtn: "Detectar modelos",
    modelsLoadedApi: (n) => `${n} modelos cargados desde la API`,
    modelsPresetsOnly: (n) => `${n} modelos recomendados`,
    modelsFetchErr: (msg) => `Error al cargar: ${msg}`,
  },
  en: {
    ready: "Ready",
    listening: "Listening…",
    thinking: "Checking NBA data…",
    speaking: "Speaking…",
    briefing: "Playing briefing…",
    interrupted: "Interrupted",
    syncBtn: "Sync NBA",
    syncing: "Syncing…",
    connectBtn: "Connect AI",
    inspectorBtn: "Inspector",
    briefingBtn: "Listen to today's briefing",
    briefingStop: "Stop",
    talkBtn: "Talk to the agent",
    listeningBtn: "Listening…",
    sendVoiceBtn: "Send voice",
    interruptBtn: "Interrupt",
    endCallBtn: "End call",
    callActive: "Call active",
    you: "You",
    placeholder:
      "Click <strong>Listen to today's briefing</strong> or start a live voice call about last night's NBA slate.",
    scoreboardHeading: "Games",
    scoreboardHint: "Click any game to hear a spoken breakdown",
    noGames: "No games available for this date.",
    verifiedBox: "Box score verified",
    verifiedSources: "NBA sources verified",
    groundingWarn: "Verify numeric claims",
    liveBadge: "LIVE",
    scheduledBadge: "UPCOMING",
    finalBadge: "FINAL",
    fetchModelsBtn: "Load models from API",
    fetchingModels: "Loading…",
    detectOllamaBtn: "Detect models",
    modelsLoadedApi: (n) => `${n} models loaded from API`,
    modelsPresetsOnly: (n) => `${n} recommended models`,
    modelsFetchErr: (msg) => `Fetch failed: ${msg}`,
  },
};

const MONTHS_SHORT = {
  es: ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"],
  en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
};

// Tiny valid silent WAV for synchronous autoplay unlock inside user click handlers
const SILENT_WAV_DATA_URI =
  "data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA";

// ============================================================================
// Application State
// ============================================================================

const state = {
  sessionId: generateSessionId(),
  language: "es",
  favoriteTeams: ["BOS", "LAL", "DEN"],
  latestDate: null,
  selectedSlateDate: null,
  availableDates: [],
  providers: { llm: "mock", model: "mock-deterministic", stt: "mock", tts: "edge" },

  // WebSocket
  ws: null,
  wsConnected: false,
  wsReconnectAttempt: 0,
  wsReconnectTimer: null,

  // Voice Stage Mode: idle | listening | thinking | speaking | briefing
  orbState: "idle",
  callActive: false,
  isStreamingTurn: false,

  // Single reusable audio element unlocked on user gesture
  audioUnlocked: false,
  player: new Audio(),
  activeBlobUrl: null,

  // Web Audio API AnalyserNode for real-time audio-reactive Basketball Orb
  audioCtx: null,
  analyser: null,
  mediaSource: null,
  freqData: null,
  audioVisRaf: null,
  audioVisSmooth: 0,
  audioSilentFrames: 0,

  // Streamed sentence TTS queue
  audioQueue: [],
  isAudioPlaying: false,
  spokenSentencesCompleted: 0,
  speakingSentenceIndex: null,

  // Briefing playback
  briefingPlaying: false,
  briefingData: null,

  // Live subtitle state (latest turn only — no scrolling chat feed)
  lastUserText: "",
  lastUserInterim: false,
  currentSentences: [],
  currentTrace: null,
  currentToolCalls: [],
  currentGrounding: null,
  currentTtfaMs: null,

  // SpeechRecognition (browser $0 instant voice input)
  recognition: null,
  isRecognizing: false,

  // MediaRecorder (used when stt_provider === "groq" or "faster_whisper" for Whisper Roster Biasing)
  mediaRecorder: null,
  mediaStream: null,
  audioChunks: [],
  isRecordingAudio: false,

  // Right Sidebar Scoreboard
  slateGames: [],
  slateStorylines: [],

  // Modal & Inspector
  selectedProviderInModal: "gemini",
  modelCatalogRequestId: 0,
  inspectedTrace: null,
  recentTraces: [],
  tracesSummary: null,
  evalsData: null,
};

state.player.preload = "auto";
state.player.crossOrigin = "anonymous";

// ============================================================================
// DOM Cache
// ============================================================================

const el = {
  // Topbar
  wsDot: document.getElementById("ws-dot"),
  slateDateText: document.getElementById("slate-date-text"),
  modelPillBtn: document.getElementById("model-pill-btn"),
  activeModelText: document.getElementById("active-model-text"),
  langEsBtn: document.getElementById("lang-es-btn"),
  langEnBtn: document.getElementById("lang-en-btn"),
  syncNbaBtn: document.getElementById("sync-nba-btn"),
  syncSpinner: document.getElementById("sync-spinner"),
  syncIcon: document.getElementById("sync-icon"),
  syncNbaLabel: document.getElementById("sync-nba-label"),
  openConnectBtn: document.getElementById("open-connect-btn"),
  openConnectLabel: document.getElementById("open-connect-label"),
  openInspectorBtn: document.getElementById("open-inspector-btn"),
  openInspectorLabel: document.getElementById("open-inspector-label"),

  // Voice Stage
  voiceStatusPill: document.getElementById("voice-status-pill"),
  voiceStatusText: document.getElementById("voice-status-text"),
  callModeBadge: document.getElementById("call-mode-badge"),
  callModeLabel: document.getElementById("call-mode-label"),
  voiceOrb: document.getElementById("voice-orb"),
  briefingBtn: document.getElementById("briefing-btn"),
  briefingBtnIcon: document.getElementById("briefing-btn-icon"),
  briefingBtnLabel: document.getElementById("briefing-btn-label"),
  callBtn: document.getElementById("call-btn"),
  callBtnIcon: document.getElementById("call-btn-icon"),
  callBtnLabel: document.getElementById("call-btn-label"),
  endCallBtn: document.getElementById("end-call-btn"),
  endCallLabel: document.getElementById("end-call-label"),

  // Live Subtitles
  subtitleUserRow: document.getElementById("subtitle-user-row"),
  subtitleUserWho: document.getElementById("subtitle-user-who"),
  subtitleUserText: document.getElementById("subtitle-user-text"),
  subtitlePlaceholder: document.getElementById("subtitle-placeholder"),
  subtitleSentences: document.getElementById("subtitle-sentences"),
  briefingProgressWrap: document.getElementById("briefing-progress-wrap"),
  briefingProgressTrack: document.getElementById("briefing-progress-track"),
  briefingProgressFill: document.getElementById("briefing-progress-fill"),
  briefingTime: document.getElementById("briefing-time"),
  subtitleFooter: document.getElementById("subtitle-footer"),
  verificationPill: document.getElementById("verification-pill"),
  verifDot: document.getElementById("verif-dot"),
  verifText: document.getElementById("verif-text"),
  topicPills: document.getElementById("topic-pills"),

  // Right Sidebar Scoreboard
  scoreboardHeading: document.getElementById("scoreboard-heading"),
  gamesCountPill: document.getElementById("games-count-pill"),
  scoreboardDate: document.getElementById("scoreboard-date"),
  scoreboardHint: document.getElementById("scoreboard-hint"),
  datePillsBar: document.getElementById("date-pills-bar"),
  scoreboardGrid: document.getElementById("scoreboard-grid"),

  // Connect AI Modal
  connectModal: document.getElementById("connect-modal"),
  closeConnectBtn: document.getElementById("close-connect-btn"),
  cancelConnectBtn: document.getElementById("cancel-connect-btn"),
  connectForm: document.getElementById("connect-form"),
  providerSelect: document.getElementById("provider-select"),
  apiKeyGroup: document.getElementById("api-key-group"),
  providerApiKey: document.getElementById("provider-api-key"),
  fetchModelsBtn: document.getElementById("fetch-models-btn"),
  fetchModelsSpinner: document.getElementById("fetch-models-spinner"),
  fetchModelsLabel: document.getElementById("fetch-models-label"),
  ollamaGroup: document.getElementById("ollama-group"),
  ollamaUrlInput: document.getElementById("ollama-url-input"),
  fetchOllamaBtn: document.getElementById("fetch-ollama-btn"),
  fetchOllamaSpinner: document.getElementById("fetch-ollama-spinner"),
  fetchOllamaLabel: document.getElementById("fetch-ollama-label"),
  modelsFetchStatus: document.getElementById("models-fetch-status"),
  providerModelSelect: document.getElementById("provider-model-select"),
  customModelGroup: document.getElementById("custom-model-group"),
  customModelInput: document.getElementById("custom-model-input"),
  geminiModelHint: document.getElementById("gemini-model-hint"),
  ttsSelect: document.getElementById("tts-select"),
  favoritesInput: document.getElementById("favorites-input"),
  useMockBtn: document.getElementById("use-mock-btn"),
  saveConnectBtn: document.getElementById("save-connect-btn"),
  saveConnectLabel: document.getElementById("save-connect-label"),

  // Inspector Drawer
  inspectorBackdrop: document.getElementById("inspector-backdrop"),
  inspectorDrawer: document.getElementById("inspector-drawer"),
  closeInspectorBtn: document.getElementById("close-inspector-btn"),
  inspectorContext: document.getElementById("inspector-context"),
  drawerTabs: Array.from(document.querySelectorAll(".drawer-tab")),
  drawerPanels: {
    waterfall: document.getElementById("panel-waterfall"),
    economics: document.getElementById("panel-economics"),
    evals: document.getElementById("panel-evals"),
  },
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
  refreshTracesBtn: document.getElementById("refresh-traces-btn"),
  econActualCost: document.getElementById("econ-actual-cost"),
  econActualMeta: document.getElementById("econ-actual-meta"),
  econProjectedTotal: document.getElementById("econ-projected-total"),
  econProjectedBreakdown: document.getElementById("econ-projected-breakdown"),
  statP50Ttfa: document.getElementById("stat-p50-ttfa"),
  statP95Ttfa: document.getElementById("stat-p95-ttfa"),
  statGroundingRate: document.getElementById("stat-grounding-rate"),
  statTotalTurns: document.getElementById("stat-total-turns"),
  tracesTbody: document.getElementById("traces-tbody"),
  evalsGeneratedAt: document.getElementById("evals-generated-at"),
  refreshEvalsBtn: document.getElementById("refresh-evals-btn"),
  evalsContainer: document.getElementById("evals-container"),

  // Toasts
  toastContainer: document.getElementById("toast-container"),
};

// ============================================================================
// Utilities (XSS-safe)
// ============================================================================

function t(key) {
  const dict = I18N[state.language] || I18N.es;
  return dict[key] !== undefined ? dict[key] : I18N.es[key] || key;
}

function generateSessionId() {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `voice-${crypto.randomUUID().slice(0, 8)}`;
  }
  return `voice-${Math.random().toString(36).slice(2, 10)}`;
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

function formatDatePillLabel(isoDate) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(isoDate || "").trim());
  if (!m) return String(isoDate || "—");
  const monthIdx = Math.max(0, Math.min(11, parseInt(m[2], 10) - 1));
  const day = parseInt(m[3], 10);
  const months = MONTHS_SHORT[state.language] || MONTHS_SHORT.es;
  return state.language === "en" ? `${months[monthIdx]} ${day}` : `${day} ${months[monthIdx]}`;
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
    reader.onerror = () => reject(new Error("Audio encode error"));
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

// ============================================================================
// Web Audio API Real-Time Audio-Reactive Basketball Orb Visualizer
// ============================================================================

function ensureAudioAnalyser() {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;

    if (!state.audioCtx) {
      state.audioCtx = new AudioCtx();
    }
    if (state.audioCtx.state === "suspended") {
      state.audioCtx.resume().catch(() => {});
    }
    if (!state.mediaSource) {
      state.mediaSource = state.audioCtx.createMediaElementSource(state.player);
      state.analyser = state.audioCtx.createAnalyser();
      state.analyser.fftSize = 128;
      state.analyser.smoothingTimeConstant = 0.78;
      state.mediaSource.connect(state.analyser);
      state.analyser.connect(state.audioCtx.destination);
      state.freqData = new Uint8Array(state.analyser.frequencyBinCount);
    }
  } catch {
    // Gracefully fall back to smooth harmonic pulse if browser/CORS restricts Web Audio
    state.analyser = null;
  }
}

function applyOrbAudioVars(level) {
  const clamped = Math.max(0, Math.min(1, level));
  const orbScale = 1 + clamped * 0.115;
  const r1 = 1 + clamped * 0.13;
  const r2 = 1 + clamped * 0.17;
  const r3 = 1 + clamped * 0.21;
  const glow = 0.24 + clamped * 0.34;

  el.voiceOrb.style.setProperty("--audio-level", clamped.toFixed(3));
  el.voiceOrb.style.setProperty("--orb-scale", orbScale.toFixed(4));
  el.voiceOrb.style.setProperty("--ring-scale-1", r1.toFixed(4));
  el.voiceOrb.style.setProperty("--ring-scale-2", r2.toFixed(4));
  el.voiceOrb.style.setProperty("--ring-scale-3", r3.toFixed(4));
  el.voiceOrb.style.setProperty("--orb-glow", glow.toFixed(3));
}

function resetOrbAudioVars() {
  state.audioVisSmooth = 0;
  state.audioSilentFrames = 0;
  el.voiceOrb.style.removeProperty("--audio-level");
  el.voiceOrb.style.removeProperty("--orb-scale");
  el.voiceOrb.style.removeProperty("--ring-scale-1");
  el.voiceOrb.style.removeProperty("--ring-scale-2");
  el.voiceOrb.style.removeProperty("--ring-scale-3");
  el.voiceOrb.style.removeProperty("--orb-glow");
}

function startAudioVisualizer() {
  ensureAudioAnalyser();
  if (state.audioVisRaf !== null) return;
  state.audioSilentFrames = 0;

  const tick = (now) => {
    const active = state.orbState === "speaking" || state.orbState === "briefing";
    if (!active) {
      stopAudioVisualizer();
      return;
    }

    let rawLevel = 0;
    let hasAnalyserSignal = false;

    if (state.analyser && state.freqData && state.audioCtx && state.audioCtx.state === "running") {
      try {
        state.analyser.getByteFrequencyData(state.freqData);
        // Focus on voice fundamental & formant bins (approx 100 Hz – 4 kHz)
        let sumSq = 0;
        const count = Math.min(28, state.freqData.length);
        for (let i = 1; i < count; i += 1) {
          const v = state.freqData[i] / 255;
          sumSq += v * v;
        }
        const rms = Math.sqrt(sumSq / Math.max(1, count - 1));
        if (rms > 0.008) {
          hasAnalyserSignal = true;
          state.audioSilentFrames = 0;
          rawLevel = Math.min(1, rms * 1.9);
        } else {
          state.audioSilentFrames += 1;
        }
      } catch {
        hasAnalyserSignal = false;
      }
    }

    // Smooth harmonic fallback if AnalyserNode is restricted or receives silent mock WAV
    if (!hasAnalyserSignal && (!state.analyser || state.audioSilentFrames > 14)) {
      const sec = now * 0.001;
      const harmonic =
        0.34 +
        0.24 * Math.sin(sec * 5.2) +
        0.16 * Math.sin(sec * 11.4 + 0.8) +
        0.09 * Math.cos(sec * 17.1);
      rawLevel = Math.max(0.08, Math.min(0.85, harmonic));
    }

    state.audioVisSmooth = state.audioVisSmooth * 0.68 + rawLevel * 0.32;
    applyOrbAudioVars(state.audioVisSmooth);
    state.audioVisRaf = window.requestAnimationFrame(tick);
  };

  state.audioVisRaf = window.requestAnimationFrame(tick);
}

function stopAudioVisualizer() {
  if (state.audioVisRaf !== null) {
    window.cancelAnimationFrame(state.audioVisRaf);
    state.audioVisRaf = null;
  }
  resetOrbAudioVars();
}

/**
 * Unlock HTMLAudioElement synchronously inside a user click gesture so
 * subsequent async fetch/WS audio playback is never blocked by browser autoplay.
 */
function unlockAudioPlayback() {
  ensureAudioAnalyser();
  if (state.audioUnlocked || state.isAudioPlaying || state.briefingPlaying) return;
  try {
    state.player.src = SILENT_WAV_DATA_URI;
    const p = state.player.play();
    if (p && typeof p.then === "function") {
      p.then(() => {
        state.player.pause();
        state.player.currentTime = 0;
        state.audioUnlocked = true;
      }).catch(() => {
        // Will retry on next click
      });
    } else {
      state.audioUnlocked = true;
    }
  } catch {
    // ignore
  }
}

function revokeActiveBlobUrl() {
  if (state.activeBlobUrl) {
    URL.revokeObjectURL(state.activeBlobUrl);
    state.activeBlobUrl = null;
  }
}

// ============================================================================
// Voice Stage UI & State Machine
// ============================================================================

function setOrbState(nextState, customStatusText = "") {
  state.orbState = nextState;
  el.voiceOrb.dataset.state = nextState;
  el.voiceStatusPill.dataset.state = nextState;

  const defaultMap = {
    idle: t("ready"),
    listening: t("listening"),
    thinking: t("thinking"),
    speaking: t("speaking"),
    briefing: t("briefing"),
  };
  el.voiceStatusText.textContent = customStatusText || defaultMap[nextState] || t("ready");

  if (nextState === "speaking" || nextState === "briefing") {
    startAudioVisualizer();
  } else {
    stopAudioVisualizer();
  }

  syncStageButtons();
}

function syncStageButtons() {
  const isSpeaking =
    state.isAudioPlaying ||
    state.audioQueue.length > 0 ||
    state.orbState === "speaking";
  const isListening = state.isRecognizing || state.isRecordingAudio || state.orbState === "listening";

  // Briefing button
  el.briefingBtn.classList.toggle("is-playing", state.briefingPlaying);
  el.briefingBtnLabel.textContent = state.briefingPlaying ? t("briefingStop") : t("briefingBtn");
  el.briefingBtnIcon.innerHTML = state.briefingPlaying
    ? '<rect x="5" y="5" width="10" height="10" rx="2" />'
    : '<path d="M6.4 4.3a1 1 0 0 0-1.5.86v9.68a1 1 0 0 0 1.5.86l8.4-4.84a1 1 0 0 0 0-1.72L6.4 4.3Z" />';

  // Main voice call / interrupt button
  el.callBtn.classList.remove("is-listening", "is-interrupt");
  if (isSpeaking) {
    el.callBtn.classList.add("is-interrupt");
    el.callBtnLabel.textContent = t("interruptBtn");
    el.callBtnIcon.innerHTML =
      '<rect x="5" y="5" width="10" height="10" rx="2" fill="currentColor" stroke="none" />';
  } else if (state.isRecordingAudio) {
    el.callBtn.classList.add("is-listening");
    el.callBtnLabel.textContent = t("sendVoiceBtn");
    el.callBtnIcon.innerHTML =
      '<path d="M4 10h12m0 0-4.5-4.5M16 10l-4.5 4.5" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" />';
  } else if (isListening) {
    el.callBtn.classList.add("is-listening");
    el.callBtnLabel.textContent = t("listeningBtn");
    el.callBtnIcon.innerHTML =
      '<rect x="7" y="2.6" width="6" height="9.8" rx="3" stroke="currentColor" stroke-width="1.8" /><path d="M4.6 9.8a5.4 5.4 0 0 0 10.8 0M10 15.2v2.4M7.4 17.6h5.2" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" />';
  } else {
    el.callBtnLabel.textContent = t("talkBtn");
    el.callBtnIcon.innerHTML =
      '<rect x="7" y="2.6" width="6" height="9.8" rx="3" stroke="currentColor" stroke-width="1.8" /><path d="M4.6 9.8a5.4 5.4 0 0 0 10.8 0M10 15.2v2.4M7.4 17.6h5.2" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" />';
  }

  // Hands-free call badge + End Call button
  el.callModeBadge.classList.toggle("hidden", !state.callActive);
  el.callModeLabel.textContent = t("callActive");
  el.endCallBtn.classList.toggle("hidden", !state.callActive);
  el.endCallLabel.textContent = t("endCallBtn");
}

function renderSubtitles() {
  // User latest phrase
  if (state.lastUserText) {
    el.subtitleUserRow.classList.remove("hidden");
    el.subtitleUserWho.textContent = t("you");
    el.subtitleUserText.textContent = state.lastUserText;
    el.subtitleUserText.classList.toggle("interim", state.lastUserInterim);
  } else {
    el.subtitleUserRow.classList.add("hidden");
  }

  // Agent spoken sentences
  const nonEmpty = state.currentSentences.filter((s) => s && s.trim());
  if (!nonEmpty.length) {
    el.subtitlePlaceholder.classList.remove("hidden");
    el.subtitleSentences.classList.add("hidden");
    el.subtitlePlaceholder.innerHTML = t("placeholder");
  } else {
    el.subtitlePlaceholder.classList.add("hidden");
    el.subtitleSentences.classList.remove("hidden");
    el.subtitleSentences.innerHTML = state.currentSentences
      .map((sent, idx) => {
        if (!sent) return "";
        let cls = "spoken-sentence";
        if (state.isAudioPlaying && state.speakingSentenceIndex === idx) {
          cls += " active";
        } else if (state.speakingSentenceIndex !== null && idx < state.speakingSentenceIndex) {
          cls += " done";
        }
        return `<span class="${cls}">${escapeHtml(sent)}</span> `;
      })
      .join("");
  }

  // Grounding & tool verification pill
  const hasTools = state.currentToolCalls.length > 0;
  const hasGrounding = Boolean(state.currentGrounding);
  if (hasTools || hasGrounding) {
    el.subtitleFooter.classList.remove("hidden");
    const passed = state.currentGrounding ? state.currentGrounding.passed !== false : true;
    el.verifDot.classList.toggle("warn", !passed);

    let label = passed
      ? state.currentToolCalls.length > 1
        ? `${state.currentToolCalls.length} ${t("verifiedSources")}`
        : t("verifiedBox")
      : t("groundingWarn");

    const ms = state.currentTtfaMs ?? state.currentTrace?.latency?.ttfa_ms ?? state.currentTrace?.latency?.tools_ms;
    if (ms !== null && ms !== undefined && Number(ms) > 0) {
      label += ` · ${fmtMs(ms)}`;
    }
    el.verifText.textContent = label;
  } else {
    el.subtitleFooter.classList.add("hidden");
  }
}

// ============================================================================
// Seamless Audio Playback Queue + Barge-In
// ============================================================================

function stopAllAudioPlayback() {
  state.player.onended = null;
  state.player.onerror = null;
  state.player.ontimeupdate = null;
  state.player.onloadedmetadata = null;
  try {
    state.player.pause();
    state.player.currentTime = 0;
  } catch {
    // ignore
  }
  revokeActiveBlobUrl();
  state.audioQueue = [];
  state.isAudioPlaying = false;
  state.speakingSentenceIndex = null;
  state.briefingPlaying = false;
  el.briefingProgressWrap.classList.add("hidden");
  el.briefingProgressFill.style.width = "0%";
  stopAudioVisualizer();
}

function enqueueSentenceAudio({ index, audio_b64, audio_mime }) {
  if (!audio_b64) return;
  if (state.briefingPlaying) {
    stopAllAudioPlayback();
  }
  state.audioQueue.push({
    index: typeof index === "number" ? index : state.audioQueue.length,
    audio_b64,
    audio_mime: audio_mime || "audio/mpeg",
  });
  if (!state.isAudioPlaying) {
    playNextQueuedSentence();
  }
}

function playNextQueuedSentence() {
  const next = state.audioQueue.shift();
  if (!next) {
    state.isAudioPlaying = false;
    state.speakingSentenceIndex = null;
    revokeActiveBlobUrl();
    renderSubtitles();

    if (!state.isStreamingTurn) {
      if (state.callActive) {
        // Hands-free phone-call loop: resume listening cleanly after agent finishes speaking
        setOrbState("idle");
        window.setTimeout(() => {
          if (state.callActive && !state.isAudioPlaying && !state.isStreamingTurn && !state.briefingPlaying) {
            beginListeningTurn();
          }
        }, 320);
      } else {
        setOrbState("idle");
      }
    }
    return;
  }

  state.isAudioPlaying = true;
  state.speakingSentenceIndex = next.index;
  setOrbState("speaking");
  renderSubtitles();

  try {
    revokeActiveBlobUrl();
    const url = base64ToBlobUrl(next.audio_b64, next.audio_mime);
    state.activeBlobUrl = url;
    state.player.onended = () => {
      state.spokenSentencesCompleted += 1;
      playNextQueuedSentence();
    };
    state.player.onerror = () => {
      showToast(
        state.language === "es"
          ? "No se pudo reproducir el segmento de audio."
          : "Could not play audio chunk.",
        "error",
      );
      playNextQueuedSentence();
    };
    state.player.src = url;
    const playPromise = state.player.play();
    if (playPromise && typeof playPromise.catch === "function") {
      playPromise.catch((err) => {
        if (err && err.name === "NotAllowedError") {
          showToast(
            state.language === "es"
              ? "El navegador bloqueó el audio automático. Pulsa el botón de nuevo para permitir sonido."
              : "Browser blocked autoplay. Click again to allow audio playback.",
            "info",
            4500,
          );
        } else {
          showToast(`Audio error: ${err?.message || "playback failed"}`, "error");
        }
        stopAllAudioPlayback();
        setOrbState("idle");
      });
    }
  } catch (err) {
    showToast(`Audio decode error: ${err?.message || "invalid audio"}`, "error");
    playNextQueuedSentence();
  }
}

function triggerBargeIn({ notifyServer = true, resumeListening = false } = {}) {
  const wasBriefing = state.briefingPlaying;
  const wasSpeakingOrStreaming =
    state.isAudioPlaying || state.audioQueue.length > 0 || state.isStreamingTurn;
  const completed = state.spokenSentencesCompleted;

  stopAllAudioPlayback();
  state.isStreamingTurn = false;

  if (notifyServer && wasSpeakingOrStreaming && !wasBriefing) {
    wsSend({
      type: "barge_in",
      spoken_sentences_completed: completed,
    });
  }

  if (resumeListening && state.callActive) {
    beginListeningTurn();
  } else {
    setOrbState("idle", wasSpeakingOrStreaming && !wasBriefing ? t("interrupted") : t("ready"));
  }
  renderSubtitles();
}

// ============================================================================
// Morning Briefing Playback (GET /api/briefing)
// ============================================================================

async function handleBriefingToggle() {
  unlockAudioPlayback();

  if (state.briefingPlaying) {
    stopAllAudioPlayback();
    setOrbState("idle");
    return;
  }

  // Stop any active call or voice response cleanly
  if (state.callActive) {
    stopCallMode();
  } else if (state.isAudioPlaying || state.isStreamingTurn) {
    triggerBargeIn({ notifyServer: true, resumeListening: false });
  }

  setOrbState("thinking", state.language === "es" ? "Preparando resumen de hoy…" : "Preparing today's briefing…");

  const params = new URLSearchParams({
    language: state.language,
    with_audio: "true",
    refresh: "false",
  });

  try {
    const res = await fetch(`/api/briefing?${params.toString()}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    state.briefingData = data;

    const b = data.briefing || {};
    state.lastUserText = "";
    state.lastUserInterim = false;
    state.currentSentences = Array.isArray(b.sentences) && b.sentences.length
      ? b.sentences
      : b.script
        ? [b.script]
        : [];
    state.currentToolCalls = [{ tool_name: "morning_briefing", duration_ms: data.load_ms || 0 }];
    state.currentGrounding = b.grounding || { passed: true };
    state.currentTtfaMs = data.load_ms ?? null;
    state.currentTrace = null;
    renderSubtitles();

    if (!data.audio_b64) {
      setOrbState("idle");
      showToast(
        state.language === "es"
          ? "Resumen cargado en texto, pero el proveedor TTS no devolvió audio."
          : "Briefing loaded as text, but the active TTS provider returned no audio.",
        "info",
      );
      return;
    }

    playBriefingBlob(data.audio_b64, data.audio_mime || "audio/mpeg");
  } catch (err) {
    setOrbState("idle");
    showToast(
      state.language === "es"
        ? `No se pudo cargar el resumen: ${err.message}`
        : `Failed to load briefing: ${err.message}`,
      "error",
    );
  }
}

function playBriefingBlob(audioB64, audioMime) {
  stopAllAudioPlayback();
  try {
    const url = base64ToBlobUrl(audioB64, audioMime);
    state.activeBlobUrl = url;
    state.briefingPlaying = true;
    el.briefingProgressWrap.classList.remove("hidden");
    setOrbState("briefing");

    state.player.onloadedmetadata = () => {
      el.briefingTime.textContent = `0:00 / ${fmtTimeSec(state.player.duration)}`;
    };

    state.player.ontimeupdate = () => {
      const cur = state.player.currentTime || 0;
      const dur = Number.isFinite(state.player.duration) ? state.player.duration : 0;
      const pct = dur > 0 ? Math.min(100, (cur / dur) * 100) : 0;
      el.briefingProgressFill.style.width = `${pct.toFixed(1)}%`;
      el.briefingTime.textContent = `${fmtTimeSec(cur)} / ${fmtTimeSec(dur)}`;
    };

    state.player.onended = () => {
      stopAllAudioPlayback();
      setOrbState("idle");
    };

    state.player.onerror = () => {
      stopAllAudioPlayback();
      setOrbState("idle");
      showToast(
        state.language === "es"
          ? "Error al decodificar el audio del resumen."
          : "Error decoding briefing audio.",
        "error",
      );
    };

    state.player.src = url;
    const p = state.player.play();
    if (p && typeof p.catch === "function") {
      p.catch((err) => {
        stopAllAudioPlayback();
        setOrbState("idle");
        if (err && err.name === "NotAllowedError") {
          showToast(
            state.language === "es"
              ? "El navegador bloqueó el audio. Pulsa Escuchar resumen de hoy otra vez."
              : "Browser blocked autoplay. Click Listen to today's briefing again.",
            "info",
          );
        } else {
          showToast(`Audio error: ${err?.message || "playback blocked"}`, "error");
        }
      });
    }
  } catch (err) {
    stopAllAudioPlayback();
    setOrbState("idle");
    showToast(`Briefing audio error: ${err.message}`, "error");
  }
}

// ============================================================================
// Live Voice Call: SpeechRecognition (Instant $0) + MediaRecorder (Groq Whisper)
// ============================================================================

function shouldUseServerAudioStt() {
  return state.providers.stt === "groq" || state.providers.stt === "faster_whisper";
}

function getSpeechRecognitionCtor() {
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

function handleCallButtonClick() {
  unlockAudioPlayback();

  const isSpeaking =
    state.isAudioPlaying || state.audioQueue.length > 0 || state.orbState === "speaking";

  // If agent is speaking -> instant barge-in!
  if (isSpeaking) {
    triggerBargeIn({ notifyServer: true, resumeListening: state.callActive });
    return;
  }

  // If currently recording audio blob (Groq Whisper mode) -> stop & send now
  if (state.isRecordingAudio) {
    stopAudioRecorder();
    return;
  }

  // If currently listening via SpeechRecognition -> stop call cleanly
  if (state.isRecognizing) {
    stopCallMode();
    return;
  }

  // Stop briefing if playing
  if (state.briefingPlaying) {
    stopAllAudioPlayback();
  }

  // Enter hands-free live voice call mode and start listening immediately
  state.callActive = true;
  beginListeningTurn();
}

function stopCallMode() {
  state.callActive = false;
  stopSpeechRecognition();
  cancelAudioRecorder();
  if (state.isAudioPlaying || state.audioQueue.length > 0 || state.isStreamingTurn) {
    triggerBargeIn({ notifyServer: true, resumeListening: false });
  } else {
    setOrbState("idle");
  }
}

function beginListeningTurn() {
  if (shouldUseServerAudioStt()) {
    startAudioRecorder();
    return;
  }

  const SpeechRec = getSpeechRecognitionCtor();
  if (!SpeechRec) {
    if (navigator.mediaDevices && typeof MediaRecorder !== "undefined") {
      startAudioRecorder();
      return;
    }
    state.callActive = false;
    setOrbState("idle");
    showToast(
      state.language === "es"
        ? "Tu navegador no soporta reconocimiento de voz. Prueba Chrome/Edge o pulsa uno de los temas rápidos."
        : "Your browser does not support voice recognition. Try Chrome/Edge or click a topic pill.",
      "error",
      5000,
    );
    return;
  }

  stopSpeechRecognition();

  const recognition = new SpeechRec();
  recognition.lang = state.language === "es" ? "es-ES" : "en-US";
  recognition.interimResults = true;
  recognition.continuous = false;
  recognition.maxAlternatives = 1;

  let finalTranscript = "";
  let sent = false;

  state.recognition = recognition;
  state.isRecognizing = true;
  setOrbState("listening");

  recognition.onresult = (event) => {
    let interim = "";
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const chunk = event.results[i][0]?.transcript || "";
      if (event.results[i].isFinal) {
        finalTranscript += ` ${chunk}`;
      } else {
        interim += chunk;
      }
    }
    const preview = (finalTranscript + " " + interim).trim();
    if (preview) {
      state.lastUserText = preview;
      state.lastUserInterim = !finalTranscript.trim();
      renderSubtitles();
    }
    if (finalTranscript.trim() && !sent) {
      sent = true;
      const clean = finalTranscript.trim();
      state.isRecognizing = false;
      try {
        recognition.stop();
      } catch {
        // ignore
      }
      sendSpokenTextTurn(clean);
    }
  };

  recognition.onerror = (event) => {
    state.isRecognizing = false;
    state.recognition = null;
    const code = event?.error || "";

    if (code === "not-allowed" || code === "service-not-allowed") {
      state.callActive = false;
      setOrbState("idle");
      showToast(
        state.language === "es"
          ? "Permiso de micrófono denegado. Habilítalo en tu navegador."
          : "Microphone permission denied. Enable mic access in your browser.",
        "error",
        4500,
      );
      return;
    }

    if (code === "no-speech" && state.callActive && !sent) {
      window.setTimeout(() => {
        if (state.callActive && !state.isRecognizing && !state.isStreamingTurn && !state.isAudioPlaying) {
          beginListeningTurn();
        }
      }, 250);
      return;
    }

    if (code !== "aborted") {
      setOrbState("idle");
    }
  };

  recognition.onend = () => {
    state.isRecognizing = false;
    if (state.recognition === recognition) {
      state.recognition = null;
    }
    if (!sent && finalTranscript.trim()) {
      sent = true;
      sendSpokenTextTurn(finalTranscript.trim());
      return;
    }
    if (!sent && state.callActive && !state.isStreamingTurn && !state.isAudioPlaying) {
      setOrbState("idle");
    }
  };

  try {
    recognition.start();
  } catch {
    state.isRecognizing = false;
    state.callActive = false;
    setOrbState("idle");
  }
}

function stopSpeechRecognition() {
  if (state.recognition) {
    try {
      state.recognition.onresult = null;
      state.recognition.onerror = null;
      state.recognition.onend = null;
      state.recognition.abort();
    } catch {
      // ignore
    }
    state.recognition = null;
  }
  state.isRecognizing = false;
}

// MediaRecorder for Groq Whisper Roster Biasing
function pickSupportedAudioMime() {
  if (typeof MediaRecorder === "undefined") return "";
  for (const mime of ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"]) {
    if (MediaRecorder.isTypeSupported(mime)) return mime;
  }
  return "";
}

async function startAudioRecorder() {
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
    state.callActive = false;
    setOrbState("idle");
    showToast(
      state.language === "es"
        ? "Micrófono no disponible en este navegador."
        : "Microphone unavailable in this browser.",
      "error",
    );
    return;
  }

  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    state.mediaStream = stream;
    state.audioChunks = [];

    const mimeType = pickSupportedAudioMime();
    const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
    state.mediaRecorder = recorder;
    state.isRecordingAudio = true;

    recorder.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) state.audioChunks.push(e.data);
    };

    recorder.onstop = () => {
      const finalMime = recorder.mimeType || mimeType || "audio/webm";
      const blob = new Blob(state.audioChunks, { type: finalMime });
      cleanupMediaRecorder();
      if (blob.size > 0) {
        sendAudioTurnBlob(blob, finalMime);
      } else {
        setOrbState("idle");
      }
    };

    recorder.start();
    setOrbState(
      "listening",
      state.language === "es" ? "Escuchando (Whisper)… pulsa para enviar" : "Listening (Whisper)… tap to send",
    );
  } catch (err) {
    cleanupMediaRecorder();
    state.callActive = false;
    setOrbState("idle");
    showToast(
      state.language === "es"
        ? `No se pudo abrir el micrófono: ${err?.message || "permiso denegado"}`
        : `Microphone access failed: ${err?.message || "permission denied"}`,
      "error",
    );
  }
}

function stopAudioRecorder() {
  if (!state.isRecordingAudio) return;
  state.isRecordingAudio = false;
  if (state.mediaRecorder && state.mediaRecorder.state !== "inactive") {
    try {
      state.mediaRecorder.stop();
    } catch {
      cleanupMediaRecorder();
    }
  } else {
    cleanupMediaRecorder();
  }
}

function cancelAudioRecorder() {
  if (state.mediaRecorder) {
    state.mediaRecorder.onstop = null;
    try {
      if (state.mediaRecorder.state !== "inactive") state.mediaRecorder.stop();
    } catch {
      // ignore
    }
  }
  cleanupMediaRecorder();
}

function cleanupMediaRecorder() {
  if (state.mediaStream) {
    state.mediaStream.getTracks().forEach((tr) => tr.stop());
    state.mediaStream = null;
  }
  state.mediaRecorder = null;
  state.isRecordingAudio = false;
}

// ============================================================================
// WebSocket Real-Time Voice Channel (/ws/voice/{session_id})
// ============================================================================

function getWsUrl() {
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/ws/voice/${encodeURIComponent(state.sessionId)}`;
}

function setWsIndicator(status) {
  el.wsDot.className = `live-dot ${status}`;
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

  setWsIndicator("reconnecting");

  try {
    const ws = new WebSocket(getWsUrl());
    state.ws = ws;

    ws.onopen = () => {
      if (state.ws !== ws) return;
      state.wsConnected = true;
      state.wsReconnectAttempt = 0;
      setWsIndicator("connected");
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
      setWsIndicator("reconnecting");
      const delay = Math.min(10000, 1000 * Math.pow(1.7, state.wsReconnectAttempt));
      state.wsReconnectAttempt += 1;
      state.wsReconnectTimer = window.setTimeout(connectWebSocket, delay);
    };
  } catch {
    state.wsConnected = false;
    setWsIndicator("error");
  }
}

function wsSend(payload) {
  if (!state.ws || state.ws.readyState !== WebSocket.OPEN) return false;
  state.ws.send(JSON.stringify(payload));
  return true;
}

function prepareNewTurn(userText) {
  stopAllAudioPlayback();
  state.spokenSentencesCompleted = 0;
  state.isStreamingTurn = true;
  state.lastUserText = userText;
  state.lastUserInterim = false;
  state.currentSentences = [];
  state.currentToolCalls = [];
  state.currentGrounding = null;
  state.currentTtfaMs = null;
  state.currentTrace = null;
  renderSubtitles();
  setOrbState("thinking");
}

async function sendSpokenTextTurn(rawText) {
  const text = (rawText || "").trim();
  if (!text) return;

  unlockAudioPlayback();
  prepareNewTurn(text);

  if (state.ws && state.wsConnected) {
    const sent = wsSend({
      type: "text_turn",
      text,
      language: state.language,
      with_audio: true,
    });
    if (sent) return;
  }

  // Graceful HTTP fallback
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: text,
        session_id: state.sessionId,
        language: state.language,
        with_audio: true,
      }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    finalizeTurnResponse(data);
  } catch (err) {
    state.isStreamingTurn = false;
    setOrbState("idle");
    showToast(`Error: ${err.message}`, "error");
  }
}

async function sendAudioTurnBlob(blob, mimeType) {
  unlockAudioPlayback();
  prepareNewTurn(state.language === "es" ? "Transcribiendo voz…" : "Transcribing voice…");
  state.lastUserInterim = true;
  renderSubtitles();

  if (state.ws && state.wsConnected) {
    try {
      const audio_b64 = await blobToBase64(blob);
      const sent = wsSend({
        type: "audio_turn",
        audio_b64,
        mime_type: mimeType || blob.type || "audio/webm",
        language: state.language,
        with_audio: true,
      });
      if (sent) return;
    } catch (err) {
      showToast(`Audio error: ${err.message}`, "error");
    }
  }

  // HTTP fallback
  try {
    const fd = new FormData();
    fd.append("audio", blob, "voice.webm");
    fd.append("session_id", state.sessionId);
    fd.append("language", state.language);
    fd.append("with_audio", "true");

    const res = await fetch("/api/voice/turn", { method: "POST", body: fd });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    state.lastUserText = data?.trace?.user_text || state.lastUserText;
    state.lastUserInterim = false;
    finalizeTurnResponse(data);
  } catch (err) {
    state.isStreamingTurn = false;
    setOrbState("idle");
    showToast(`Voice turn failed: ${err.message}`, "error");
  }
}

function handleWsEvent(evt) {
  const type = evt?.type;

  if (type === "status") {
    const stage = (evt.stage || "idle").toLowerCase();
    if (stage === "stt") {
      setOrbState("thinking", state.language === "es" ? "Transcribiendo voz…" : "Transcribing speech…");
    } else if (stage === "thinking" || stage === "tools") {
      setOrbState("thinking");
    } else if (stage === "speaking") {
      setOrbState("speaking");
    } else if (stage === "idle" && !state.isAudioPlaying && !state.briefingPlaying && !state.isRecognizing) {
      setOrbState("idle");
    }
    return;
  }

  if (type === "transcript") {
    state.lastUserText = evt.text || "";
    state.lastUserInterim = false;
    renderSubtitles();
    return;
  }

  if (type === "tool_call") {
    if (evt.record) {
      state.currentToolCalls.push(evt.record);
      renderSubtitles();
    }
    return;
  }

  if (type === "sentence") {
    const idx = typeof evt.index === "number" ? evt.index : state.currentSentences.length;
    state.currentSentences[idx] = evt.text || "";
    if (evt.ttfa_ms !== undefined && evt.ttfa_ms !== null && state.currentTtfaMs === null) {
      state.currentTtfaMs = evt.ttfa_ms;
    }
    renderSubtitles();
    if (evt.audio_b64) {
      enqueueSentenceAudio({
        index: idx,
        audio_b64: evt.audio_b64,
        audio_mime: evt.audio_mime,
      });
    }
    return;
  }

  if (type === "turn_complete") {
    finalizeTurnResponse(evt.response);
    return;
  }

  if (type === "interrupted") {
    stopAllAudioPlayback();
    state.isStreamingTurn = false;
    if (evt.truncated_text) {
      state.currentSentences = [evt.truncated_text];
    }
    setOrbState("idle", t("interrupted"));
    renderSubtitles();
    loadTraces();
    return;
  }

  if (type === "error") {
    state.isStreamingTurn = false;
    setOrbState("idle");
    showToast(evt.message || "Voice pipeline error", "error");
  }
}

function finalizeTurnResponse(resp) {
  state.isStreamingTurn = false;
  if (resp) {
    if (Array.isArray(resp.spoken_sentences) && resp.spoken_sentences.length) {
      state.currentSentences = resp.spoken_sentences;
    } else if (resp.answer && !state.currentSentences.length) {
      state.currentSentences = [resp.answer];
    }

    if (resp.trace) {
      state.currentTrace = resp.trace;
      state.currentGrounding = resp.trace.grounding || null;
      if (Array.isArray(resp.trace.tool_calls) && resp.trace.tool_calls.length) {
        state.currentToolCalls = resp.trace.tool_calls;
      }
      if (resp.trace.latency?.ttfa_ms !== undefined) {
        state.currentTtfaMs = resp.trace.latency.ttfa_ms;
      }
      inspectTrace(resp.trace);
    }

    if (!state.isAudioPlaying && !state.audioQueue.length && resp.audio_b64) {
      enqueueSentenceAudio({
        index: 0,
        audio_b64: resp.audio_b64,
        audio_mime: resp.audio_mime || "audio/mpeg",
      });
    }
  }

  renderSubtitles();
  if (!state.isAudioPlaying && !state.audioQueue.length) {
    if (state.callActive) {
      setOrbState("idle");
      window.setTimeout(() => {
        if (state.callActive && !state.isAudioPlaying && !state.isStreamingTurn) {
          beginListeningTurn();
        }
      }, 350);
    } else {
      setOrbState("idle");
    }
  }
  loadTraces();
}

// ============================================================================
// Right Sidebar: Games & Date Switcher (GET /api/slate[?date=...])
// ============================================================================

async function loadSlate(targetDate = null) {
  try {
    const query = targetDate ? `?date=${encodeURIComponent(targetDate)}` : "";
    const res = await fetch(`/api/slate${query}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();

    state.slateGames = Array.isArray(data.games) ? data.games : [];
    state.slateStorylines = Array.isArray(data.storylines) ? data.storylines : [];
    if (Array.isArray(data.available_dates) && data.available_dates.length) {
      state.availableDates = data.available_dates;
    }

    if (data.date) {
      state.selectedSlateDate = data.date;
      if (!targetDate) {
        state.latestDate = data.date;
        el.slateDateText.textContent = data.date;
      }
      el.scoreboardDate.textContent = data.date;
    }

    renderDatePills();
    renderScoreboard();
  } catch (err) {
    el.scoreboardGrid.innerHTML = `<div class="scoreboard-empty">${escapeHtml(err.message)}</div>`;
  }
}

function renderDatePills() {
  const dates = state.availableDates || [];
  if (!dates.length) {
    el.datePillsBar.innerHTML = "";
    return;
  }
  el.datePillsBar.innerHTML = dates
    .map((iso) => {
      const active = iso === state.selectedSlateDate;
      return `<button type="button" class="date-pill ${active ? "active" : ""}" role="tab" aria-selected="${active}" data-date="${escapeHtml(iso)}" title="${escapeHtml(iso)}">${escapeHtml(formatDatePillLabel(iso))}</button>`;
    })
    .join("");
}

function parseGameStatus(game) {
  const raw = String(game.status || "FINAL").trim();
  const upper = raw.toUpperCase();
  const parts = raw.split("·").map((s) => s.trim());
  const detail = parts.length > 1 ? parts.slice(1).join(" · ") : "";

  if (upper.startsWith("LIVE")) {
    return { kind: "live", badge: t("liveBadge"), detail };
  }
  if (upper.startsWith("SCHEDULED")) {
    return { kind: "scheduled", badge: t("scheduledBadge"), detail };
  }
  const ot = Number(game.overtime_periods) || 0;
  const otSuffix = ot > 1 ? ` · ${ot}OT` : ot === 1 ? " · OT" : "";
  return { kind: "final", badge: `${t("finalBadge")}${otSuffix}`, detail: "" };
}

function renderTeamRow({ code, name, score, logo, rowClass, isScheduled }) {
  const displayScore = isScheduled ? "—" : String(score);
  const safeLogo = logo ? escapeHtml(logo) : "";
  const safeCode = escapeHtml(code);
  const safeName = escapeHtml(name || code);

  return `
    <div class="team-row ${rowClass}">
      <div class="team-identity">
        <span class="team-logo-wrap">
          ${
            safeLogo
              ? `<img class="team-logo" src="${safeLogo}" alt="${safeCode}" loading="lazy" />`
              : ""
          }
          <span class="team-monogram ${safeLogo ? "" : "visible"}">${safeCode}</span>
        </span>
        <span class="team-text">
          <span class="team-code">${safeCode}</span>
          <span class="team-name">${safeName}</span>
        </span>
      </div>
      <span class="team-score mono">${escapeHtml(displayScore)}</span>
    </div>
  `;
}

function renderScoreboard() {
  el.gamesCountPill.textContent = String(state.slateGames.length);

  if (!state.slateGames.length) {
    el.scoreboardGrid.innerHTML = `<div class="scoreboard-empty">${escapeHtml(t("noGames"))}</div>`;
    return;
  }

  const storylineByGameId = new Map();
  state.slateStorylines.forEach((s) => {
    if (s.game_id) storylineByGameId.set(s.game_id, s);
  });

  const favSet = new Set(state.favoriteTeams.map((f) => String(f).toUpperCase()));

  el.scoreboardGrid.innerHTML = state.slateGames
    .map((g) => {
      const away = String(g.away_team || "").toUpperCase();
      const home = String(g.home_team || "").toUpperCase();
      const awayScore = Number(g.away_score ?? 0);
      const homeScore = Number(g.home_score ?? 0);
      const statusInfo = parseGameStatus(g);
      const isScheduled = statusInfo.kind === "scheduled";
      const isLive = statusInfo.kind === "live";
      const isFinal = statusInfo.kind === "final";

      const awayWon = !isScheduled && awayScore > homeScore;
      const homeWon = !isScheduled && homeScore > awayScore;
      const awayCls = isScheduled ? "scheduled" : awayWon ? "winner" : isFinal && homeWon ? "loser" : "";
      const homeCls = isScheduled ? "scheduled" : homeWon ? "winner" : isFinal && awayWon ? "loser" : "";

      const isFav = favSet.has(away) || favSet.has(home);

      const badges = [];
      if (isFav) badges.push('<span class="micro-badge badge-fav" title="Equipo favorito">★</span>');
      if (g.is_close_game && !isScheduled) {
        badges.push('<span class="micro-badge badge-clutch">Clutch</span>');
      }
      if (g.is_upset && isFinal) {
        badges.push('<span class="micro-badge badge-upset">Upset</span>');
      }

      const story = storylineByGameId.get(g.game_id);
      const topPerf = String(g.top_performer || story?.top_performer || "").trim();
      const footerText = topPerf || (g.headline && !isScheduled ? String(g.headline).trim() : "");

      const statusHtml = isLive
        ? `<span class="status-tag status-live"><span class="live-pulse-dot"></span>${escapeHtml(statusInfo.badge)}</span>`
        : isScheduled
          ? `<span class="status-tag status-scheduled">${escapeHtml(statusInfo.badge)}</span>`
          : `<span class="status-tag status-final">${escapeHtml(statusInfo.badge)}</span>`;

      const detailHtml = statusInfo.detail
        ? `<span class="status-detail mono">${escapeHtml(statusInfo.detail)}</span>`
        : "";

      return `
        <button
          type="button"
          class="game-card ${isFav ? "is-fav" : ""} ${isLive ? "is-live" : ""}"
          data-away="${escapeHtml(g.away_team_name || away)}"
          data-home="${escapeHtml(g.home_team_name || home)}"
          data-matchup="${escapeHtml(away)} @ ${escapeHtml(home)}"
          data-status-kind="${escapeHtml(statusInfo.kind)}"
          data-game-date="${escapeHtml(g.game_date || state.selectedSlateDate || "")}"
        >
          <div class="game-card-top">
            <div class="game-status-wrap">
              ${statusHtml}
              ${detailHtml}
            </div>
            <div class="game-badges">${badges.join("")}</div>
          </div>

          <div class="game-teams-stack">
            ${renderTeamRow({
              code: away,
              name: g.away_team_name,
              score: awayScore,
              logo: g.away_logo,
              rowClass: awayCls,
              isScheduled,
            })}
            ${renderTeamRow({
              code: home,
              name: g.home_team_name,
              score: homeScore,
              logo: g.home_logo,
              rowClass: homeCls,
              isScheduled,
            })}
          </div>

          ${
            footerText
              ? `
            <div class="game-card-footer">
              <span class="game-top-performer" title="${escapeHtml(footerText)}">${escapeHtml(footerText)}</span>
              <span class="game-listen-cue" aria-hidden="true">
                <svg viewBox="0 0 16 16" width="13" height="13" fill="none">
                  <path d="M5.5 3.8v8.4L12 8 5.5 3.8Z" fill="currentColor" />
                </svg>
              </span>
            </div>
          `
              : ""
          }
        </button>
      `;
    })
    .join("");
}

// ============================================================================
// Health, Language, Sync ESPN, Enhanced Connect AI Modal
// ============================================================================

async function loadHealth() {
  try {
    const res = await fetch("/health");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();

    if (data.latest_date) {
      state.latestDate = data.latest_date;
      el.slateDateText.textContent = data.latest_date;
      if (!state.selectedSlateDate) {
        el.scoreboardDate.textContent = data.latest_date;
      }
    }

    if (data.providers) {
      state.providers = {
        llm: data.providers.llm || "mock",
        model: data.providers.model || "mock-deterministic",
        stt: data.providers.stt || "mock",
        tts: data.providers.tts || "edge",
      };
      updateActiveModelPill();
    }

    if (data.language === "es" || data.language === "en") {
      state.language = data.language;
    }
    if (Array.isArray(data.favorite_teams)) {
      state.favoriteTeams = data.favorite_teams;
      el.favoritesInput.value = data.favorite_teams.join(", ");
    }
    syncLanguageUi();
  } catch {
    el.activeModelText.textContent = "offline";
  }
}

function updateActiveModelPill() {
  const llm = state.providers.llm || "mock";
  const model = state.providers.model || "";
  el.activeModelText.textContent = llm === "mock" ? "mock" : `${llm} · ${model}`;
}

function syncLanguageUi() {
  document.documentElement.lang = state.language;
  el.langEsBtn.classList.toggle("active", state.language === "es");
  el.langEnBtn.classList.toggle("active", state.language === "en");

  el.syncNbaLabel.textContent = t("syncBtn");
  el.openConnectLabel.textContent = t("connectBtn");
  el.openInspectorLabel.textContent = t("inspectorBtn");
  el.scoreboardHeading.textContent = t("scoreboardHeading");
  el.scoreboardHint.textContent = t("scoreboardHint");
  el.fetchModelsLabel.textContent = t("fetchModelsBtn");
  el.fetchOllamaLabel.textContent = t("detectOllamaBtn");

  setOrbState(state.orbState);
  renderSubtitles();
  renderTopicPills();
  renderDatePills();
  renderScoreboard();
}

function renderTopicPills() {
  const topics = VOICE_TOPICS[state.language] || VOICE_TOPICS.es;
  el.topicPills.innerHTML = topics
    .map(
      (item) =>
        `<button type="button" class="topic-pill" data-prompt="${escapeHtml(item.prompt)}">${escapeHtml(item.label)}</button>`,
    )
    .join("");
}

async function updateLanguage(nextLang) {
  if (state.language === nextLang) return;
  state.language = nextLang;
  syncLanguageUi();
  try {
    await fetch("/api/config/favorites", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        favorite_teams: state.favoriteTeams,
        language: nextLang,
      }),
    });
  } catch {
    // Non-blocking
  }
}

async function syncNbaNow() {
  el.syncNbaBtn.disabled = true;
  el.syncSpinner.classList.remove("hidden");
  el.syncIcon.classList.add("hidden");
  el.syncNbaLabel.textContent = t("syncing");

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
      el.slateDateText.textContent = data.latest_date;
    }
    await Promise.allSettled([
      loadSlate(null),
      fetch(`/api/briefing?language=${encodeURIComponent(state.language)}&with_audio=false&refresh=true`),
    ]);
    showToast(
      state.language === "es"
        ? `NBA sincronizada (${data.latest_date || "última jornada"})`
        : `NBA synced (${data.latest_date || "latest slate"})`,
      "success",
    );
  } catch (err) {
    showToast(
      state.language === "es"
        ? `Error al sincronizar NBA: ${err.message}`
        : `NBA sync failed: ${err.message}`,
      "error",
    );
  } finally {
    el.syncNbaBtn.disabled = false;
    el.syncSpinner.classList.add("hidden");
    el.syncIcon.classList.remove("hidden");
    el.syncNbaLabel.textContent = t("syncBtn");
  }
}

// --- Enhanced Connect AI Modal with Dynamic Model Catalog ---

function openConnectModal() {
  const initialProvider =
    state.providers.llm && PROVIDER_META[state.providers.llm] ? state.providers.llm : "gemini";
  el.providerSelect.value = initialProvider;
  el.providerApiKey.value = "";
  el.customModelInput.value = "";
  el.ttsSelect.value = state.providers.tts || "edge";
  el.favoritesInput.value = state.favoriteTeams.join(", ");
  el.connectModal.classList.remove("hidden");

  onModalProviderChange(initialProvider, {
    preferModel: state.providers.llm === initialProvider ? state.providers.model : null,
    explicitFetch: false,
  });
}

function closeConnectModal() {
  el.connectModal.classList.add("hidden");
}

function setModelsFetchStatus(text = "", kind = "") {
  if (!text) {
    el.modelsFetchStatus.classList.add("hidden");
    el.modelsFetchStatus.textContent = "";
    el.modelsFetchStatus.className = "catalog-badge hidden";
    return;
  }
  el.modelsFetchStatus.textContent = text;
  el.modelsFetchStatus.className = `catalog-badge ${kind ? `is-${kind}` : ""}`;
}

function onModalProviderChange(provider, { preferModel = null, explicitFetch = false } = {}) {
  state.selectedProviderInModal = provider;
  const meta = PROVIDER_META[provider] || PROVIDER_META.gemini;

  el.apiKeyGroup.classList.toggle("hidden", !meta.needsKey);
  el.ollamaGroup.classList.toggle("hidden", provider !== "ollama");
  el.customModelGroup.classList.toggle("hidden", provider === "mock");
  el.geminiModelHint.classList.toggle("hidden", provider !== "gemini");

  fetchProviderModels(provider, { preferModel, explicitFetch });
}

async function fetchProviderModels(provider, { preferModel = null, explicitFetch = false } = {}) {
  const reqId = ++state.modelCatalogRequestId;
  const isOllama = provider === "ollama";

  el.fetchModelsBtn.disabled = true;
  el.fetchOllamaBtn.disabled = true;
  if (explicitFetch) {
    el.fetchModelsSpinner.classList.toggle("hidden", isOllama);
    el.fetchOllamaSpinner.classList.toggle("hidden", !isOllama);
    el.fetchModelsLabel.textContent = t("fetchingModels");
  }
  setModelsFetchStatus(state.language === "es" ? "Cargando catálogo…" : "Loading catalog…");

  const apiKey = el.providerApiKey.value.trim();
  const ollamaUrl = el.ollamaUrlInput.value.trim();

  const payload = {
    provider,
    api_key: apiKey || null,
    ollama_base_url: isOllama && ollamaUrl ? ollamaUrl : null,
  };

  try {
    const res = await fetch("/api/config/models", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const errJson = await res.json().catch(() => ({}));
      throw new Error(errJson.detail || `HTTP ${res.status}`);
    }
    const data = await res.json();
    if (reqId !== state.modelCatalogRequestId) return;

    const models = Array.isArray(data.models) ? data.models : [];
    populateModelSelect(models, provider, preferModel);

    if (data.error) {
      setModelsFetchStatus(t("modelsFetchErr")(data.error.slice(0, 68)), "error");
      if (explicitFetch) {
        showToast(
          state.language === "es"
            ? `No se pudo consultar la API de ${provider}: ${data.error}`
            : `Failed to fetch ${provider} models: ${data.error}`,
          "error",
          5000,
        );
      }
    } else if (data.live_fetched) {
      setModelsFetchStatus(t("modelsLoadedApi")(models.length), "success");
      if (explicitFetch) {
        showToast(t("modelsLoadedApi")(models.length), "success");
      }
    } else {
      setModelsFetchStatus(t("modelsPresetsOnly")(models.length), "");
      if (explicitFetch && PROVIDER_META[provider]?.needsKey && !apiKey) {
        showToast(
          state.language === "es"
            ? "Introduce tu API key para consultar los modelos de tu cuenta."
            : "Enter your API key to load models from your account.",
          "info",
        );
      }
    }
  } catch (err) {
    if (reqId !== state.modelCatalogRequestId) return;
    populateModelSelect([], provider, preferModel);
    setModelsFetchStatus(t("modelsFetchErr")(err.message), "error");
  } finally {
    if (reqId === state.modelCatalogRequestId) {
      el.fetchModelsBtn.disabled = false;
      el.fetchOllamaBtn.disabled = false;
      el.fetchModelsSpinner.classList.add("hidden");
      el.fetchOllamaSpinner.classList.add("hidden");
      el.fetchModelsLabel.textContent = t("fetchModelsBtn");
    }
  }
}

function populateModelSelect(models, provider, preferModel = null) {
  const list = Array.isArray(models) && models.length
    ? [...models]
    : [{ id: PROVIDER_META[provider]?.defaultModel || "mock-deterministic", label: PROVIDER_META[provider]?.defaultModel || "mock-deterministic" }];

  const desired = preferModel || (state.providers.llm === provider ? state.providers.model : null);
  if (desired && !list.some((m) => m.id === desired)) {
    list.unshift({ id: desired, label: `${desired} (actual)` });
  }

  el.providerModelSelect.innerHTML = list
    .map((m) => `<option value="${escapeHtml(m.id)}">${escapeHtml(m.label || m.id)}</option>`)
    .join("");

  if (desired && list.some((m) => m.id === desired)) {
    el.providerModelSelect.value = desired;
  } else if (list.length) {
    el.providerModelSelect.value = list[0].id;
  }
}

async function saveProviderAndFavorites(overrideProvider = null) {
  const provider = overrideProvider || el.providerSelect.value || state.selectedProviderInModal;
  const apiKey = el.providerApiKey.value.trim();
  const customModel = el.customModelInput.value.trim();
  const selectedModel = el.providerModelSelect.value.trim();
  const model = provider === "mock" ? "mock-deterministic" : customModel || selectedModel;
  const ttsProvider = el.ttsSelect.value;
  const ollamaUrl = el.ollamaUrlInput.value.trim();

  const parsedFavs = el.favoritesInput.value
    .split(/[\s,;]+/)
    .map((x) => x.trim().toUpperCase())
    .filter((x) => /^[A-Z]{2,4}$/.test(x));
  const favs = parsedFavs.length ? Array.from(new Set(parsedFavs)) : state.favoriteTeams;

  el.saveConnectBtn.disabled = true;

  try {
    const providerPayload = {
      llm_provider: provider,
      tts_provider: ttsProvider,
      persist_env: true,
    };
    if (provider !== "mock" && model) providerPayload.model = model;
    if (apiKey && (provider === "groq" || provider === "gemini" || provider === "openai")) {
      providerPayload.api_key = apiKey;
    }
    if (provider === "ollama" && ollamaUrl) {
      providerPayload.ollama_base_url = ollamaUrl;
    }
    if (provider !== "groq") {
      providerPayload.stt_provider = "mock";
    }

    const [provRes, favRes] = await Promise.all([
      fetch("/api/config/provider", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(providerPayload),
      }),
      fetch("/api/config/favorites", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          favorite_teams: favs,
          language: state.language,
        }),
      }),
    ]);

    if (!provRes.ok) {
      const errData = await provRes.json().catch(() => ({}));
      throw new Error(errData.detail || `HTTP ${provRes.status}`);
    }

    const provData = await provRes.json();
    if (provData.providers) {
      state.providers = provData.providers;
      updateActiveModelPill();
    }

    if (favRes.ok) {
      const favData = await favRes.json();
      if (Array.isArray(favData.favorite_teams)) {
        state.favoriteTeams = favData.favorite_teams;
      }
    }

    closeConnectModal();
    renderScoreboard();
    showToast(
      state.language === "es"
        ? `Conectado a ${state.providers.llm} (${state.providers.model})`
        : `Connected to ${state.providers.llm} (${state.providers.model})`,
      "success",
    );
  } catch (err) {
    showToast(
      state.language === "es"
        ? `No se pudo guardar la configuración: ${err.message}`
        : `Could not update provider: ${err.message}`,
      "error",
    );
  } finally {
    el.saveConnectBtn.disabled = false;
  }
}

// ============================================================================
// Slide-Over Inspector Drawer (Waterfall, Tools, Grounding, Economics, Evals)
// ============================================================================

function openInspectorDrawer(tabName = null) {
  el.inspectorBackdrop.classList.remove("hidden");
  el.inspectorDrawer.classList.add("open");
  el.inspectorDrawer.setAttribute("aria-hidden", "false");
  if (tabName) switchDrawerTab(tabName);
  loadTraces();
  loadEvals();
}

function closeInspectorDrawer() {
  el.inspectorBackdrop.classList.add("hidden");
  el.inspectorDrawer.classList.remove("open");
  el.inspectorDrawer.setAttribute("aria-hidden", "true");
}

function switchDrawerTab(tabName) {
  el.drawerTabs.forEach((btn) => {
    const active = btn.dataset.tab === tabName;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", String(active));
  });
  Object.entries(el.drawerPanels).forEach(([key, panel]) => {
    panel.classList.toggle("active", key === tabName);
  });
  if (tabName === "economics") loadTraces();
  if (tabName === "evals") loadEvals();
}

function inspectTrace(trace) {
  if (!trace) return;
  state.inspectedTrace = trace;
  const tid = trace.turn_id ? `#${trace.turn_id.slice(0, 10)}` : "Último turno";
  el.inspectorContext.textContent = `${tid} · ${trace.provider_llm || "—"} / ${trace.provider_stt || "—"} / ${trace.provider_tts || "—"}`;

  renderWaterfall(trace.latency || {});
  renderEntityInspector(trace.resolved_entities || {});
  renderToolsInspector(trace.tool_calls || []);
  renderGroundingInspector(trace.grounding || null);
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
  const ttfa = Number(lat.ttfa_ms) || 0;
  const total = Number(lat.total_ms) || 0;

  el.wfTtfaVal.textContent = fmtMs(ttfa);
  el.wfTotalVal.textContent = fmtMs(total);
  el.wfTtftToolsVal.textContent = `${fmtMs(llmTtft)} / ${fmtMs(tools)}`;

  const stages = [
    { label: "VAD", ms: vad, cls: "wf-c-vad" },
    { label: "STT", ms: stt, cls: "wf-c-stt" },
    { label: "Entity Resolve", ms: entity, cls: "wf-c-entity" },
    { label: "Tools (SQL/RAG)", ms: tools, cls: "wf-c-tools" },
    { label: "LLM TTFT", ms: llmTtft, cls: "wf-c-llm" },
    { label: "TTS 1st Chunk", ms: ttsFirst, cls: "wf-c-tts" },
    { label: "Verifier", ms: verifier, cls: "wf-c-verifier" },
  ];

  const sumStages = stages.reduce((acc, s) => acc + s.ms, 0);
  const scaleMax = Math.max(total, ttfa, sumStages, 1);
  el.wfScaleLabel.textContent = `Scale: ${fmtMs(scaleMax)}`;

  const stackedSum = Math.max(sumStages, 1);
  el.waterfallStacked.innerHTML = stages
    .filter((s) => s.ms > 0)
    .map(
      (s) =>
        `<div class="wf-seg ${s.cls}" style="width:${Math.max(1.5, (s.ms / stackedSum) * 100).toFixed(2)}%" title="${escapeHtml(s.label)}: ${escapeHtml(fmtMs(s.ms))}"></div>`,
    )
    .join("");

  let cursor = 0;
  el.waterfallRows.innerHTML = stages
    .map((s) => {
      const leftPct = Math.min(97, (cursor / scaleMax) * 100);
      const widthPct = s.ms > 0 ? Math.max(1.8, Math.min(100 - leftPct, (s.ms / scaleMax) * 100)) : 0;
      cursor += s.ms;
      return `
        <div class="wf-row">
          <span class="wf-label">${escapeHtml(s.label)}</span>
          <div class="wf-track">
            ${s.ms > 0 ? `<div class="wf-bar ${s.cls}" style="left:${leftPct.toFixed(2)}%;width:${widthPct.toFixed(2)}%"></div>` : ""}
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
  const usedCoref = Boolean(ent.used_coreference);

  el.entityCorefBadge.textContent = usedCoref ? "Coreference" : "Direct";
  el.entityCorefBadge.className = `tag-pill ${usedCoref ? "tag-teal" : ""}`;

  if (!teams.length && !players.length && !ent.date_ref) {
    el.entityInspector.innerHTML = '<div class="empty-msg">No specific NBA entities resolved.</div>';
    return;
  }

  const teamChips = teams.length
    ? teams.map((x) => `<span class="tag-pill mono">${escapeHtml(x)}</span>`).join("")
    : '<span class="muted-xs">—</span>';
  const playerChips = players.length
    ? players.map((x) => `<span class="tag-pill tag-teal">${escapeHtml(x)}</span>`).join("")
    : '<span class="muted-xs">—</span>';

  el.entityInspector.innerHTML = `
    <div class="kv-list">
      <div class="kv-row"><span class="kv-key">Teams</span><div class="chip-wrap">${teamChips}</div></div>
      <div class="kv-row"><span class="kv-key">Players</span><div class="chip-wrap">${playerChips}</div></div>
      ${ent.date_ref ? `<div class="kv-row"><span class="kv-key">Date</span><span class="tag-pill mono">${escapeHtml(ent.date_ref)}</span></div>` : ""}
    </div>
  `;
}

function renderToolsInspector(toolCalls) {
  const list = Array.isArray(toolCalls) ? toolCalls : [];
  el.toolsCountBadge.textContent = `${list.length} call${list.length === 1 ? "" : "s"}`;

  if (!list.length) {
    el.toolsInspector.innerHTML = '<div class="empty-msg">No tool calls executed for this turn.</div>';
    return;
  }

  el.toolsInspector.innerHTML = list
    .map((tc) => {
      const ok = tc.success !== false;
      const argsJson = JSON.stringify(tc.arguments || {}, null, 2);
      return `
        <details class="tool-acc">
          <summary>
            <span class="mono">${escapeHtml(tc.tool_name)}</span>
            <span class="chip-wrap">
              <span class="tag-pill ${ok ? "tag-teal" : "tag-rose"}">${ok ? "OK" : "ERR"}</span>
              <span class="muted-xs mono">${escapeHtml(tc.row_count ?? 0)}r · ${escapeHtml(fmtMs(tc.duration_ms))}</span>
            </span>
          </summary>
          <pre class="json-pre">${escapeHtml(argsJson)}</pre>
        </details>
      `;
    })
    .join("");
}

function renderGroundingInspector(grounding) {
  if (!grounding) {
    el.groundingStatusPill.textContent = "—";
    el.groundingStatusPill.className = "tag-pill";
    el.groundingInspector.innerHTML = '<div class="empty-msg">No grounding data.</div>';
    return;
  }

  const passed = Boolean(grounding.passed);
  const checked = Array.isArray(grounding.checked_numbers) ? grounding.checked_numbers : [];
  const unverified = Array.isArray(grounding.unverified_numbers) ? grounding.unverified_numbers : [];

  el.groundingStatusPill.textContent = passed ? "PASS" : "REVIEW";
  el.groundingStatusPill.className = `tag-pill ${passed ? "tag-teal" : "tag-rose"}`;

  const checkedHtml = checked.length
    ? checked.map((n) => `<span class="tag-pill tag-teal mono">${escapeHtml(n)}</span>`).join("")
    : '<span class="muted-xs">0</span>';
  const unverifiedHtml = unverified.length
    ? unverified.map((n) => `<span class="tag-pill tag-rose mono">${escapeHtml(n)}</span>`).join("")
    : '<span class="muted-xs">0</span>';

  el.groundingInspector.innerHTML = `
    <div class="grounding-box ${passed ? "pass" : "fail"}">
      <strong>${passed ? "Numeric Grounding Verified" : "Unverified Numbers Flagged"}</strong>
      <span class="mono">${escapeHtml(checked.length - unverified.length)}/${escapeHtml(checked.length)}</span>
    </div>
    <div class="kv-list" style="margin-top:8px">
      <div class="kv-row"><span class="kv-key">Checked</span><div class="chip-wrap">${checkedHtml}</div></div>
      <div class="kv-row"><span class="kv-key">Unverified</span><div class="chip-wrap">${unverifiedHtml}</div></div>
    </div>
  `;
}

async function loadTraces() {
  try {
    const res = await fetch("/api/traces?limit=25");
    if (!res.ok) return;
    const data = await res.json();
    const traces = Array.isArray(data.traces) ? data.traces : [];
    state.recentTraces = traces;
    state.tracesSummary = data.summary || {};
    renderTracesPanel(traces, state.tracesSummary);
    if (!state.inspectedTrace && traces.length) {
      inspectTrace(traces[traces.length - 1]);
    }
  } catch {
    // ignore
  }
}

function renderTracesPanel(traces, summary) {
  const totalTurns = summary.total_turns ?? summary.trace_count ?? traces.length;
  el.statTotalTurns.textContent = String(Math.round(Number(totalTurns) || 0));
  el.statP50Ttfa.textContent = totalTurns ? fmtMs(summary.p50_ttfa_ms) : "—";
  el.statP95Ttfa.textContent = totalTurns ? fmtMs(summary.p95_ttfa_ms) : "—";
  el.statGroundingRate.textContent = totalTurns ? fmtPct(summary.grounding_pass_rate) : "—";

  if (traces.length) {
    const totalActual = traces.reduce((acc, tr) => acc + (Number(tr.economics?.actual_cost_usd) || 0), 0);
    const avgOpenai =
      traces.reduce((acc, tr) => acc + (Number(tr.economics?.projected_openai_1k_turns_usd) || 0), 0) /
      traces.length;
    const avgEleven =
      traces.reduce((acc, tr) => acc + (Number(tr.economics?.projected_elevenlabs_1k_turns_usd) || 0), 0) /
      traces.length;
    const latest = traces[traces.length - 1];

    el.econActualCost.textContent = fmtUsd(totalActual, totalActual === 0 ? 2 : 4);
    el.econActualMeta.textContent = `${latest.economics?.prompt_tokens ?? 0}p / ${latest.economics?.completion_tokens ?? 0}c tok · ${latest.economics?.tts_characters ?? 0} chars`;
    el.econProjectedTotal.textContent = fmtUsd(avgOpenai + avgEleven, 2);
    el.econProjectedBreakdown.textContent = `OpenAI: ${fmtUsd(avgOpenai, 2)} · 11Labs: ${fmtUsd(avgEleven, 2)}`;
  }

  if (!traces.length) {
    el.tracesTbody.innerHTML = '<tr><td colspan="4" class="empty-cell">Sin trazas registradas.</td></tr>';
    return;
  }

  const ordered = [...traces].reverse();
  const activeId = state.inspectedTrace?.turn_id || null;

  el.tracesTbody.innerHTML = ordered
    .map((tr) => {
      const passed = tr.grounding?.passed !== false;
      const toolCount = Array.isArray(tr.tool_calls) ? tr.tool_calls.length : 0;
      const isSelected = activeId && tr.turn_id === activeId;
      return `
        <tr class="clickable-row ${isSelected ? "active-row" : ""}" data-trace-id="${escapeHtml(tr.turn_id)}">
          <td class="query-cell" title="${escapeHtml(tr.user_text)}">${escapeHtml(tr.user_text)}</td>
          <td class="num">${toolCount}</td>
          <td class="num">${escapeHtml(fmtMs(tr.latency?.ttfa_ms))}</td>
          <td><span class="tag-pill ${passed ? "tag-teal" : "tag-rose"}">${passed ? "PASS" : "WARN"}</span></td>
        </tr>
      `;
    })
    .join("");
}

function highlightActiveTraceRow(turnId) {
  el.tracesTbody.querySelectorAll("tr[data-trace-id]").forEach((row) => {
    row.classList.toggle("active-row", row.getAttribute("data-trace-id") === turnId);
  });
}

async function loadEvals() {
  try {
    const res = await fetch("/api/evals/latest");
    if (!res.ok) return;
    const data = await res.json();
    state.evalsData = data;
    renderEvals(data);
  } catch (err) {
    el.evalsContainer.innerHTML = `<div class="empty-msg">${escapeHtml(err.message)}</div>`;
  }
}

function scoreCls(val) {
  const n = Number(val);
  if (!Number.isFinite(n)) return "";
  const ratio = n <= 1.0001 ? n : n / 100;
  if (ratio >= 0.85) return "score-good";
  if (ratio >= 0.65) return "score-mid";
  return "score-low";
}

function renderEvals(data) {
  if (!data || !data.available || !Array.isArray(data.variants) || !data.variants.length) {
    el.evalsGeneratedAt.textContent = "Not run yet";
    el.evalsContainer.innerHTML = `
      <div class="insp-block">
        <strong>Sin artefacto de evaluación todavía</strong>
        <span class="muted-xs">Ejecuta <code>python -m nba_voice_agent.evals.runner</code> para poblar las ablaciones.</span>
      </div>
    `;
    return;
  }

  el.evalsGeneratedAt.textContent = data.generated_at_utc
    ? new Date(data.generated_at_utc).toLocaleString()
    : `${data.variants.length} variants`;

  const rows = data.variants
    .map(
      (v) => `
      <tr>
        <td class="mono">${escapeHtml(v.variant_name)}</td>
        <td class="num ${scoreCls(v.tool_selection_accuracy)}">${escapeHtml(fmtPct(v.tool_selection_accuracy))}</td>
        <td class="num ${scoreCls(v.numeric_grounding_accuracy)}">${escapeHtml(fmtPct(v.numeric_grounding_accuracy))}</td>
        <td class="num ${scoreCls(v.grounding_pass_rate)}">${escapeHtml(fmtPct(v.grounding_pass_rate))}</td>
        <td class="num ${scoreCls(v.abstention_f1)}">${escapeHtml(fmtPct(v.abstention_f1))}</td>
        <td class="num">${escapeHtml(fmtMs(v.p50_ttfa_ms))}</td>
      </tr>
    `,
    )
    .join("");

  el.evalsContainer.innerHTML = `
    <div class="insp-block">
      <div class="table-scroll">
        <table class="clean-table">
          <thead>
            <tr>
              <th>Variant</th>
              <th class="num">Tool</th>
              <th class="num">Num</th>
              <th class="num">Ground</th>
              <th class="num">Abst F1</th>
              <th class="num">P50 TTFA</th>
            </tr>
          </thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
    </div>
  `;
}

// ============================================================================
// Event Bindings
// ============================================================================

function bindEvents() {
  // Language switch
  el.langEsBtn.addEventListener("click", () => updateLanguage("es"));
  el.langEnBtn.addEventListener("click", () => updateLanguage("en"));

  // Sync NBA
  el.syncNbaBtn.addEventListener("click", syncNbaNow);

  // Voice Orb & Primary Actions
  el.briefingBtn.addEventListener("click", handleBriefingToggle);
  el.callBtn.addEventListener("click", handleCallButtonClick);
  el.voiceOrb.addEventListener("click", handleCallButtonClick);
  el.endCallBtn.addEventListener("click", stopCallMode);

  // Seek briefing progress bar
  el.briefingProgressTrack.addEventListener("click", (e) => {
    if (!state.briefingPlaying || !Number.isFinite(state.player.duration)) return;
    const rect = el.briefingProgressTrack.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    state.player.currentTime = ratio * state.player.duration;
  });

  // Verification pill -> opens Inspector on Latency tab
  el.verificationPill.addEventListener("click", () => openInspectorDrawer("waterfall"));

  // 4 Voice-Topic Pills -> speak answer directly
  el.topicPills.addEventListener("click", (e) => {
    const btn = e.target.closest(".topic-pill");
    if (!btn) return;
    const prompt = btn.getAttribute("data-prompt");
    if (prompt) {
      unlockAudioPlayback();
      sendSpokenTextTurn(prompt);
    }
  });

  // Date Switcher Pills in Right Sidebar -> fetch GET /api/slate?date={date}
  el.datePillsBar.addEventListener("click", (e) => {
    const pill = e.target.closest(".date-pill");
    if (!pill) return;
    const dateVal = pill.getAttribute("data-date");
    if (dateVal && dateVal !== state.selectedSlateDate) {
      loadSlate(dateVal);
    }
  });

  // Graceful offline fallback for NBA team logos (capture phase catches <img> load errors)
  el.scoreboardGrid.addEventListener(
    "error",
    (e) => {
      const target = e.target;
      if (!target || target.tagName !== "IMG" || !target.classList.contains("team-logo")) return;
      target.style.display = "none";
      const monogram = target.nextElementSibling;
      if (monogram && monogram.classList.contains("team-monogram")) {
        monogram.classList.add("visible");
      }
    },
    true,
  );

  // Right Sidebar Game Card -> ask voice agent aloud about that exact game
  el.scoreboardGrid.addEventListener("click", (e) => {
    const card = e.target.closest(".game-card");
    if (!card) return;
    const away = card.getAttribute("data-away") || "";
    const home = card.getAttribute("data-home") || "";
    const matchup = card.getAttribute("data-matchup") || `${away} vs ${home}`;
    const statusKind = card.getAttribute("data-status-kind") || "final";
    unlockAudioPlayback();

    let q;
    if (statusKind === "scheduled") {
      q =
        state.language === "es"
          ? `Hazme una previa rápida del próximo partido ${matchup} entre ${away} y ${home}.`
          : `Give me a quick preview of the upcoming ${matchup} game between ${away} and ${home}.`;
    } else if (statusKind === "live") {
      q =
        state.language === "es"
          ? `¿Cómo va en vivo el partido ${matchup} entre ${away} y ${home}, y quién está destacando?`
          : `How is the live ${matchup} game between ${away} and ${home} going, and who is standing out?`;
    } else {
      q =
        state.language === "es"
          ? `Cuéntame cómo fue el partido ${matchup} entre ${away} y ${home}, y quién destacó.`
          : `Tell me about the ${matchup} game between ${away} and ${home}, and who stood out.`;
    }
    sendSpokenTextTurn(q);
  });

  // Connect AI Modal
  el.openConnectBtn.addEventListener("click", openConnectModal);
  el.modelPillBtn.addEventListener("click", openConnectModal);
  el.closeConnectBtn.addEventListener("click", closeConnectModal);
  el.cancelConnectBtn.addEventListener("click", closeConnectModal);
  el.connectModal.addEventListener("click", (e) => {
    if (e.target === el.connectModal) closeConnectModal();
  });

  el.providerSelect.addEventListener("change", () => {
    el.customModelInput.value = "";
    onModalProviderChange(el.providerSelect.value, { preferModel: null, explicitFetch: false });
  });

  el.fetchModelsBtn.addEventListener("click", () => {
    fetchProviderModels(el.providerSelect.value, {
      preferModel: el.providerModelSelect.value || null,
      explicitFetch: true,
    });
  });

  el.fetchOllamaBtn.addEventListener("click", () => {
    fetchProviderModels("ollama", {
      preferModel: el.providerModelSelect.value || null,
      explicitFetch: true,
    });
  });

  el.connectForm.addEventListener("submit", (e) => {
    e.preventDefault();
    saveProviderAndFavorites();
  });

  el.useMockBtn.addEventListener("click", () => saveProviderAndFavorites("mock"));

  // Inspector Slide-Over Drawer
  el.openInspectorBtn.addEventListener("click", () => openInspectorDrawer());
  el.closeInspectorBtn.addEventListener("click", closeInspectorDrawer);
  el.inspectorBackdrop.addEventListener("click", closeInspectorDrawer);

  el.drawerTabs.forEach((btn) => {
    btn.addEventListener("click", () => switchDrawerTab(btn.dataset.tab));
  });

  el.refreshTracesBtn.addEventListener("click", loadTraces);
  el.refreshEvalsBtn.addEventListener("click", loadEvals);

  el.tracesTbody.addEventListener("click", (e) => {
    const row = e.target.closest("tr[data-trace-id]");
    if (!row) return;
    const id = row.getAttribute("data-trace-id");
    const found = state.recentTraces.find((tr) => tr.turn_id === id);
    if (found) {
      inspectTrace(found);
      switchDrawerTab("waterfall");
    }
  });

  // Escape key: close modal/drawer or barge-in if speaking
  window.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (!el.connectModal.classList.contains("hidden")) {
      closeConnectModal();
    } else if (el.inspectorDrawer.classList.contains("open")) {
      closeInspectorDrawer();
    } else if (state.isAudioPlaying || state.briefingPlaying) {
      triggerBargeIn({ notifyServer: true, resumeListening: false });
    }
  });
}

// ============================================================================
// Bootstrap
// ============================================================================

async function init() {
  bindEvents();
  syncLanguageUi();
  await loadHealth();
  connectWebSocket();
  await Promise.allSettled([loadSlate(), loadTraces(), loadEvals()]);
}

init();
