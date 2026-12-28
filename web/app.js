/**
 * Daimiel — NBA Morning Voice Agent (Light-Mode HappyRobot × Linear × NBA Studio)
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

// Refined 30-team NBA franchise color palette for subtle Ambient Team Tint
const NBA_TEAMS = {
  ATL: { name: "Atlanta Hawks", color: "#E03A3E" },
  BOS: { name: "Boston Celtics", color: "#007A33" },
  BKN: { name: "Brooklyn Nets", color: "#1E293B" },
  CHA: { name: "Charlotte Hornets", color: "#00788C" },
  CHI: { name: "Chicago Bulls", color: "#CE1141" },
  CLE: { name: "Cleveland Cavaliers", color: "#860038" },
  DAL: { name: "Dallas Mavericks", color: "#00538C" },
  DEN: { name: "Denver Nuggets", color: "#0E2240" },
  DET: { name: "Detroit Pistons", color: "#C8102E" },
  GSW: { name: "Golden State Warriors", color: "#1D428A" },
  HOU: { name: "Houston Rockets", color: "#CE1141" },
  IND: { name: "Indiana Pacers", color: "#002D62" },
  LAC: { name: "LA Clippers", color: "#C8102E" },
  LAL: { name: "Los Angeles Lakers", color: "#552583" },
  MEM: { name: "Memphis Grizzlies", color: "#5D76A9" },
  MIA: { name: "Miami Heat", color: "#98002E" },
  MIL: { name: "Milwaukee Bucks", color: "#00471B" },
  MIN: { name: "Minnesota Timberwolves", color: "#0C2340" },
  NOP: { name: "New Orleans Pelicans", color: "#0C2340" },
  NYK: { name: "New York Knicks", color: "#006BB6" },
  OKC: { name: "Oklahoma City Thunder", color: "#007AC1" },
  ORL: { name: "Orlando Magic", color: "#0077C0" },
  PHI: { name: "Philadelphia 76ers", color: "#006BB6" },
  PHX: { name: "Phoenix Suns", color: "#E56020" },
  POR: { name: "Portland Trail Blazers", color: "#E03A3E" },
  SAC: { name: "Sacramento Kings", color: "#5A2D81" },
  SAS: { name: "San Antonio Spurs", color: "#334155" },
  TOR: { name: "Toronto Raptors", color: "#CE1141" },
  UTA: { name: "Utah Jazz", color: "#002B5C" },
  WAS: { name: "Washington Wizards", color: "#002B5C" },
};

const NBA_TEAM_ALIASES = {
  GS: "GSW",
  NY: "NYK",
  NO: "NOP",
  SA: "SAS",
  UTAH: "UTA",
  WSH: "WAS",
  BRK: "BKN",
  CHO: "CHA",
  PHO: "PHX",
};

const BRIEFING_CHAPTERS = [
  { id: "favorites", es: "1. Favoritos", en: "1. Favorites" },
  { id: "top_game", es: "2. Partidazo", en: "2. Top Game" },
  { id: "watchlist", es: "3. Watchlist", en: "3. Watchlist" },
  { id: "around_league", es: "4. Liga y hoy", en: "4. League & Today" },
];

const BRIEFING_TONES = [
  { id: "express", es: "Exprés", en: "Express", modalEs: "Exprés 45s", modalEn: "Express 45s" },
  { id: "radio", es: "Radio", en: "Radio", modalEs: "Radio deportiva 90s", modalEn: "Sports radio 90s" },
  { id: "analytic", es: "Analítico", en: "Analytic", modalEs: "Analítico profundo", modalEn: "Deep analytical" },
];

const FALLBACK_VOICES = [
  { provider: "gemini", id: "Charon", label: "Gemini · Charon", badge: "Studio" },
  { provider: "gemini", id: "Kore", label: "Gemini · Kore", badge: "Studio" },
  { provider: "gemini", id: "Puck", label: "Gemini · Puck", badge: "Studio" },
  { provider: "edge", id: "en-US-AndrewMultilingualNeural", label: "Andrew Multilingual", badge: "$0" },
  { provider: "edge", id: "es-ES-AlvaroNeural", label: "Álvaro ES", badge: "$0" },
  { provider: "edge", id: "es-ES-ElviraNeural", label: "Elvira ES", badge: "$0" },
  { provider: "local", id: "local", label: "Local TTS", badge: "Offline" },
  { provider: "mock", id: "mock", label: "Mock (Solo pruebas)", badge: "Demo" },
];

const LEADER_CATEGORY_NAMES = {
  points: { es: "puntos por partido", en: "points per game" },
  rebounds: { es: "rebotes por partido", en: "rebounds per game" },
  assists: { es: "asistencias por partido", en: "assists per game" },
  three_pointers: { es: "triples anotados", en: "three-pointers made" },
  blocks: { es: "tapones por partido", en: "blocks per game" },
};

const I18N = {
  es: {
    greetingMorning: "Buenos días",
    greetingAfternoon: "Buenas tardes",
    greetingEvening: "Buenas noches",
    slateSubtitlePrefix: "Jornada NBA",
    ready: "Listo",
    paused: "Pausado",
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
    programLabel: "Programa matutino",
    shortcutTalk: "Hablar",
    shortcutPause: "Pausar",
    shortcutFocus: "Enfoque",
    shortcutInterrupt: "Interrumpir",
    focusEnterTitle: "Modo enfoque (F)",
    focusExitTitle: "Salir de enfoque (Esc)",
    installAppBtn: "Instalar app",
    installAppSuccess: "Daimiel instalada correctamente.",
    autoRefreshPaused: "Auto · Pausa",
    autoRefreshTitle: "Auto-actualización en vivo cada 60s (pulsa para pausar)",
    autoRefreshPausedTitle: "Auto-actualización pausada (pulsa para reanudar)",
    last5Label: "Últimos 5",
    replayBtn: "Repetir",
    speedTitle: "Velocidad de reproducción",
    tabGames: "Partidos",
    tabStandings: "Clasificación",
    tabLeaders: "Líderes",
    mobileNavVoice: "Voz",
    scoreboardHeading: "Partidos",
    scoreboardHint: "Pulsa cualquier partido para escucharlo",
    filterAll: "Todos",
    filterFavs: "★ Favoritos",
    noFavGames: "Ninguno de tus equipos favoritos jugó en esta fecha.",
    upcomingHeading: "Próximos partidos",
    standingsHint: "Pulsa un equipo para análisis avanzado por voz",
    leadersHint: "Pulsa un jugador para escuchar su temporada y forma",
    confEast: "Este",
    confWest: "Oeste",
    playoffsDivider: "Playoffs · Top 6",
    playInDivider: "Play-In · 7–10",
    noGames: "No hay partidos disponibles para esta fecha.",
    noStandings: "Sin datos de clasificación disponibles.",
    noLeaders: "Sin líderes disponibles para esta categoría.",
    loadingStandings: "Cargando clasificación NBA…",
    loadingLeaders: "Cargando líderes NBA…",
    colTeam: "Equipo",
    colWL: "G-P",
    colGB: "GB",
    colNet: "Net",
    colStreak: "Racha",
    lblVoice: "Voz del agente",
    lblTone: "Tono del resumen",
    lblFavorites: "Equipos favoritos",
    lblWatchlist: "Watchlist de jugadores",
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
    greetingMorning: "Good morning",
    greetingAfternoon: "Good afternoon",
    greetingEvening: "Good evening",
    slateSubtitlePrefix: "NBA Slate",
    ready: "Ready",
    paused: "Paused",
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
    programLabel: "Morning program",
    shortcutTalk: "Talk",
    shortcutPause: "Pause",
    shortcutFocus: "Focus",
    shortcutInterrupt: "Interrupt",
    focusEnterTitle: "Focus mode (F)",
    focusExitTitle: "Exit focus mode (Esc)",
    installAppBtn: "Install app",
    installAppSuccess: "Daimiel installed successfully.",
    autoRefreshPaused: "Auto · Paused",
    autoRefreshTitle: "Live auto-refresh every 60s (click to pause)",
    autoRefreshPausedTitle: "Auto-refresh paused (click to resume)",
    last5Label: "Last 5",
    replayBtn: "Replay",
    speedTitle: "Playback speed",
    tabGames: "Games",
    tabStandings: "Standings",
    tabLeaders: "Leaders",
    mobileNavVoice: "Voice",
    scoreboardHeading: "Games",
    scoreboardHint: "Click any game to hear a spoken breakdown",
    filterAll: "All",
    filterFavs: "★ Favorites",
    noFavGames: "None of your favorite teams played on this date.",
    upcomingHeading: "Upcoming games",
    standingsHint: "Click any team for spoken advanced analytics",
    leadersHint: "Click any player to hear their season & recent form",
    confEast: "East",
    confWest: "West",
    playoffsDivider: "Playoffs · Top 6",
    playInDivider: "Play-In · 7–10",
    noGames: "No games available for this date.",
    noStandings: "No standings data available.",
    noLeaders: "No leaders available for this category.",
    loadingStandings: "Loading NBA standings…",
    loadingLeaders: "Loading NBA leaders…",
    colTeam: "Team",
    colWL: "W-L",
    colGB: "GB",
    colNet: "Net",
    colStreak: "Strk",
    lblVoice: "Agent voice",
    lblTone: "Briefing tone",
    lblFavorites: "Favorite teams",
    lblWatchlist: "Player watchlist",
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

const PLAYBACK_RATES = [1, 1.15, 1.25];
const PLAYBACK_RATE_STORAGE_KEY = "nba_voice_playback_rate";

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
  watchlistPlayers: ["Luka Doncic", "Victor Wembanyama", "Nikola Jokic", "Jayson Tatum"],
  briefingTone: "radio",
  latestDate: null,
  selectedSlateDate: null,
  availableDates: [],
  providers: {
    llm: "mock",
    model: "mock-deterministic",
    stt: "mock",
    tts: "edge",
    tts_voice: "en-US-AndrewMultilingualNeural",
  },
  availableVoices: [...FALLBACK_VOICES],

  // Ambient Team Tint
  activeTeamTint: null,
  teamTintResetTimer: null,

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
  playbackRate: 1,

  // Web Audio API AnalyserNode for real-time audio-reactive Basketball Orb + 18-bar EQ
  audioCtx: null,
  analyser: null,
  mediaSource: null,
  freqData: null,
  audioVisRaf: null,
  audioVisSmooth: 0,
  audioSilentFrames: 0,
  eqSmoothBins: new Float32Array(18),

  // Streamed sentence TTS queue & Replay cache
  audioQueue: [],
  isAudioPlaying: false,
  speechPaused: false,
  spokenSentencesCompleted: 0,
  speakingSentenceIndex: null,
  currentTurnAudioChunks: [],
  lastAudioReplay: null,

  // Briefing & Chapter playback
  briefingPlaying: false,
  briefingPaused: false,
  briefingData: null,
  briefingChapters: [],
  briefingSentenceIndex: null,
  activeChapterId: null,
  loadingChapterId: null,
  playingSingleChapter: false,

  // Focus Mode & PWA Install
  focusMode: false,
  deferredInstallPrompt: null,

  // Live subtitle state (latest turn only — no scrolling chat feed)
  lastUserText: "",
  lastUserInterim: false,
  currentSentences: [],
  renderedSubtitleKey: "",
  lastScrolledLyricsIdx: null,
  followupChips: [],
  currentTrace: null,
  currentToolCalls: [],
  currentGrounding: null,
  currentTtfaMs: null,

  // Live Auto-Refresh (60s countdown + Score Flash diff)
  liveAutoRefreshEnabled: true,
  liveAutoRefreshCountdown: 60,
  liveAutoRefreshTimer: null,
  liveAutoRefreshBusy: false,
  prevScoresByGameId: {},
  flashingScoreKeys: new Set(),
  scoreFlashClearTimer: null,

  // SpeechRecognition (browser $0 instant voice input)
  recognition: null,
  isRecognizing: false,

  // MediaRecorder (used when stt_provider === "groq" or "faster_whisper" for Whisper Roster Biasing)
  mediaRecorder: null,
  mediaStream: null,
  audioChunks: [],
  isRecordingAudio: false,

  // Right Sidebar Multi-Tab Hub (games | standings | leaders)
  mobileView: "voice",
  activeSidebarTab: "games",
  gamesFilter: "all",
  activeGameKey: null,
  slateGames: [],
  slateStorylines: [],
  slateUpcoming: [],
  standingsData: null,
  standingsConf: "east",
  standingsLoading: false,
  leadersCategory: "points",
  leadersCache: {},
  leadersLoading: false,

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
  activeVoiceText: document.getElementById("active-voice-text"),
  langEsBtn: document.getElementById("lang-es-btn"),
  langEnBtn: document.getElementById("lang-en-btn"),
  syncNbaBtn: document.getElementById("sync-nba-btn"),
  syncSpinner: document.getElementById("sync-spinner"),
  syncIcon: document.getElementById("sync-icon"),
  syncNbaLabel: document.getElementById("sync-nba-label"),
  openConnectBtn: document.getElementById("open-connect-btn"),
  openConnectLabel: document.getElementById("open-connect-label"),
  installPwaBtn: document.getElementById("install-pwa-btn"),
  installPwaLabel: document.getElementById("install-pwa-label"),
  openInspectorBtn: document.getElementById("open-inspector-btn"),
  openInspectorLabel: document.getElementById("open-inspector-label"),

  // Voice Stage
  voiceStage: document.getElementById("voice-stage"),
  focusModeBtn: document.getElementById("focus-mode-btn"),
  focusIconExpand: document.getElementById("focus-icon-expand"),
  focusIconCollapse: document.getElementById("focus-icon-collapse"),
  stageGreeting: document.getElementById("stage-greeting"),
  stageGreetingTitle: document.getElementById("stage-greeting-title"),
  stageGreetingSub: document.getElementById("stage-greeting-sub"),
  voiceStatusPill: document.getElementById("voice-status-pill"),
  voiceStatusText: document.getElementById("voice-status-text"),
  teamTintPill: document.getElementById("team-tint-pill"),
  teamTintDot: document.getElementById("team-tint-dot"),
  teamTintName: document.getElementById("team-tint-name"),
  callModeBadge: document.getElementById("call-mode-badge"),
  callModeLabel: document.getElementById("call-mode-label"),
  voiceOrb: document.getElementById("voice-orb"),
  orbGroundShadow: document.getElementById("orb-ground-shadow"),
  voiceEqBars: document.getElementById("voice-eq-bars"),
  briefingBtn: document.getElementById("briefing-btn"),
  briefingBtnIcon: document.getElementById("briefing-btn-icon"),
  briefingBtnLabel: document.getElementById("briefing-btn-label"),
  callBtn: document.getElementById("call-btn"),
  callBtnIcon: document.getElementById("call-btn-icon"),
  callBtnLabel: document.getElementById("call-btn-label"),
  endCallBtn: document.getElementById("end-call-btn"),
  endCallLabel: document.getElementById("end-call-label"),

  // Interactive 4-Chapter Morning Program
  programLabel: document.getElementById("program-label"),
  toneSegmented: document.getElementById("tone-segmented"),
  playbackSpeedBtn: document.getElementById("playback-speed-btn"),
  playbackSpeedLabel: document.getElementById("playback-speed-label"),
  chapterPills: document.getElementById("chapter-pills"),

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
  followupChipsRow: document.getElementById("followup-chips-row"),
  subtitleFooter: document.getElementById("subtitle-footer"),
  verificationPill: document.getElementById("verification-pill"),
  verifDot: document.getElementById("verif-dot"),
  verifText: document.getElementById("verif-text"),
  replayAudioBtn: document.getElementById("replay-audio-btn"),
  replayAudioLabel: document.getElementById("replay-audio-label"),
  topicPills: document.getElementById("topic-pills"),
  stageShortcutsHint: document.getElementById("stage-shortcuts-hint"),
  shortcutSpaceLabel: document.getElementById("shortcut-space-label"),
  shortcutFocusLabel: document.getElementById("shortcut-focus-label"),
  shortcutEscLabel: document.getElementById("shortcut-esc-label"),

  // Right Sidebar Multi-Tab Hub
  studioMain: document.getElementById("studio-main"),
  mobileBottomNav: document.getElementById("mobile-bottom-nav"),
  mobileNavButtons: Array.from(document.querySelectorAll(".mobile-nav-btn")),
  mobileNavVoiceLabel: document.getElementById("mobile-nav-voice-label"),
  mobileNavGamesLabel: document.getElementById("mobile-nav-games-label"),
  mobileNavStandingsLabel: document.getElementById("mobile-nav-standings-label"),
  mobileNavLeadersLabel: document.getElementById("mobile-nav-leaders-label"),
  sidebarTabs: Array.from(document.querySelectorAll(".sidebar-tab")),
  sidebarPanels: {
    games: document.getElementById("sidebar-panel-games"),
    standings: document.getElementById("sidebar-panel-standings"),
    leaders: document.getElementById("sidebar-panel-leaders"),
  },
  tabBtnGames: document.getElementById("tab-btn-games"),
  tabBtnStandings: document.getElementById("tab-btn-standings"),
  tabBtnLeaders: document.getElementById("tab-btn-leaders"),

  // Tab 1: Partidos + Upcoming
  scoreboardHeading: document.getElementById("scoreboard-heading"),
  gamesCountPill: document.getElementById("games-count-pill"),
  liveAutorefreshBtn: document.getElementById("live-autorefresh-btn"),
  liveAutorefreshLabel: document.getElementById("live-autorefresh-label"),
  scoreboardDate: document.getElementById("scoreboard-date"),
  scoreboardHint: document.getElementById("scoreboard-hint"),
  datePillsBar: document.getElementById("date-pills-bar"),
  favFilterToggle: document.getElementById("fav-filter-toggle"),
  filterAllBtn: document.getElementById("filter-all-btn"),
  filterFavBtn: document.getElementById("filter-fav-btn"),
  scoreboardGrid: document.getElementById("scoreboard-grid"),
  upcomingSection: document.getElementById("upcoming-games-section"),
  upcomingHeading: document.getElementById("upcoming-heading"),
  upcomingCountPill: document.getElementById("upcoming-count-pill"),
  upcomingList: document.getElementById("upcoming-games-list"),

  // Tab 2: Clasificación
  standingsConfToggle: document.getElementById("standings-conf-toggle"),
  confEastBtn: document.getElementById("conf-east-btn"),
  confWestBtn: document.getElementById("conf-west-btn"),
  standingsHint: document.getElementById("standings-hint"),
  standingsList: document.getElementById("standings-list"),

  // Tab 3: Líderes
  leadersCatsBar: document.getElementById("leaders-cats-bar"),
  leadersHint: document.getElementById("leaders-hint"),
  leadersList: document.getElementById("leaders-list"),

  // Connect AI & Personalization Modal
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
  lblVoice: document.getElementById("lbl-voice"),
  voiceSelect: document.getElementById("voice-select"),
  lblTone: document.getElementById("lbl-tone"),
  toneSelect: document.getElementById("tone-select"),
  lblFavorites: document.getElementById("lbl-favorites"),
  favoritesInput: document.getElementById("favorites-input"),
  lblWatchlist: document.getElementById("lbl-watchlist"),
  watchlistInput: document.getElementById("watchlist-input"),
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
// Ambient Team Tint (Subtle Franchise Color Halo on .voice-stage)
// ============================================================================

function normalizeTeamCode(raw) {
  if (!raw) return null;
  const cleaned = String(raw).trim().toUpperCase();
  if (NBA_TEAMS[cleaned]) return cleaned;
  if (NBA_TEAM_ALIASES[cleaned]) return NBA_TEAM_ALIASES[cleaned];
  const lower = String(raw).trim().toLowerCase();
  for (const [code, info] of Object.entries(NBA_TEAMS)) {
    if (info.name.toLowerCase() === lower || info.name.toLowerCase().includes(lower)) {
      return code;
    }
  }
  return null;
}

function hexToRgbTriplet(hex) {
  const clean = String(hex || "").replace("#", "");
  if (clean.length !== 6) return "234, 88, 12";
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  if ([r, g, b].some((n) => Number.isNaN(n))) return "234, 88, 12";
  return `${r}, ${g}, ${b}`;
}

function scheduleAmbientTeamTintFade(delayMs = 32000) {
  if (state.teamTintResetTimer) {
    clearTimeout(state.teamTintResetTimer);
    state.teamTintResetTimer = null;
  }
  state.teamTintResetTimer = window.setTimeout(() => {
    if (state.orbState === "idle" && !state.isAudioPlaying && !state.briefingPlaying && !state.isStreamingTurn) {
      clearAmbientTeamTint();
    } else {
      scheduleAmbientTeamTintFade(18000);
    }
  }, delayMs);
}

function setAmbientTeamTint(rawTeam) {
  const code = normalizeTeamCode(rawTeam);
  if (!code) return;
  const info = NBA_TEAMS[code];
  if (!info || !el.voiceStage) return;

  state.activeTeamTint = code;
  const rgb = hexToRgbTriplet(info.color);
  el.voiceStage.style.setProperty("--team-tint", info.color);
  el.voiceStage.style.setProperty("--team-tint-rgb", rgb);
  el.voiceStage.style.setProperty("--team-tint-soft", `rgba(${rgb}, 0.14)`);
  el.voiceStage.classList.add("has-team-tint");

  if (el.teamTintPill && el.teamTintName) {
    el.teamTintName.textContent = info.name;
    el.teamTintPill.classList.remove("hidden");
  }
  scheduleAmbientTeamTintFade(32000);
}

function clearAmbientTeamTint() {
  if (state.teamTintResetTimer) {
    clearTimeout(state.teamTintResetTimer);
    state.teamTintResetTimer = null;
  }
  state.activeTeamTint = null;
  if (el.voiceStage) {
    el.voiceStage.classList.remove("has-team-tint");
    el.voiceStage.style.removeProperty("--team-tint");
    el.voiceStage.style.removeProperty("--team-tint-rgb");
    el.voiceStage.style.removeProperty("--team-tint-soft");
  }
  if (el.teamTintPill) {
    el.teamTintPill.classList.add("hidden");
  }
}

function pickPreferredTeamForMatchup(awayCode, homeCode) {
  const favSet = new Set(state.favoriteTeams.map((f) => String(f).toUpperCase()));
  const a = normalizeTeamCode(awayCode);
  const h = normalizeTeamCode(homeCode);
  if (h && favSet.has(h)) return h;
  if (a && favSet.has(a)) return a;
  return h || a;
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
  const shadowScale = 1 - clamped * 0.16;
  const shadowOpacity = 0.86 - clamped * 0.24;

  el.voiceOrb.style.setProperty("--audio-level", clamped.toFixed(3));
  el.voiceOrb.style.setProperty("--orb-scale", orbScale.toFixed(4));
  el.voiceOrb.style.setProperty("--ring-scale-1", r1.toFixed(4));
  el.voiceOrb.style.setProperty("--ring-scale-2", r2.toFixed(4));
  el.voiceOrb.style.setProperty("--ring-scale-3", r3.toFixed(4));
  el.voiceOrb.style.setProperty("--orb-glow", glow.toFixed(3));

  if (el.orbGroundShadow) {
    el.orbGroundShadow.style.setProperty("--shadow-scale", shadowScale.toFixed(4));
    el.orbGroundShadow.style.setProperty("--shadow-opacity", shadowOpacity.toFixed(3));
  }
}

function getEqBarElements() {
  if (!el.voiceEqBars) return [];
  return Array.from(el.voiceEqBars.querySelectorAll(".eq-bar"));
}

function updateEqualizerBars(freqData, hasAnalyserSignal, now) {
  const bars = getEqBarElements();
  const barCount = bars.length;
  if (!barCount) return;

  const sec = now * 0.001;
  const center = (barCount - 1) / 2;

  for (let i = 0; i < barCount; i += 1) {
    // Natural studio bell-curve envelope (richer near center, tapering smoothly at edges)
    const distNorm = Math.abs(i - center) / Math.max(1, center);
    const envelope = 0.42 + 0.58 * Math.cos(distNorm * Math.PI * 0.48);

    let target = 0;
    if (hasAnalyserSignal && freqData && freqData.length > 2) {
      // Map symmetric voice formant bins (1..26) smoothly across the 18 bars
      const binIdx = Math.min(
        freqData.length - 1,
        1 + Math.round(distNorm * 18) + (i % 3),
      );
      const neighborIdx = Math.min(freqData.length - 1, binIdx + 1);
      const raw = (freqData[binIdx] * 0.65 + freqData[neighborIdx] * 0.35) / 255;
      target = Math.min(1, raw * 1.45 * envelope);
    } else {
      // Organic ambient wave fallback when AnalyserNode is restricted or silent mock audio
      const wave =
        0.38 +
        0.3 * Math.sin(sec * 6.4 + i * 0.58) +
        0.2 * Math.cos(sec * 11.2 - i * 0.42) +
        0.12 * Math.sin(sec * 16.5 + i * 0.9);
      target = Math.max(0.08, Math.min(0.95, wave * envelope));
    }

    const prev = state.eqSmoothBins[i] || 0;
    const smooth = prev * 0.58 + target * 0.42;
    state.eqSmoothBins[i] = smooth;

    const heightPx = 4 + smooth * 20;
    bars[i].style.height = `${heightPx.toFixed(1)}px`;
    bars[i].style.opacity = `${(0.55 + smooth * 0.45).toFixed(2)}`;
  }
}

function resetOrbAudioVars() {
  state.audioVisSmooth = 0;
  state.audioSilentFrames = 0;
  state.eqSmoothBins.fill(0);
  el.voiceOrb.style.removeProperty("--audio-level");
  el.voiceOrb.style.removeProperty("--orb-scale");
  el.voiceOrb.style.removeProperty("--ring-scale-1");
  el.voiceOrb.style.removeProperty("--ring-scale-2");
  el.voiceOrb.style.removeProperty("--ring-scale-3");
  el.voiceOrb.style.removeProperty("--orb-glow");
  if (el.orbGroundShadow) {
    el.orbGroundShadow.style.removeProperty("--shadow-scale");
    el.orbGroundShadow.style.removeProperty("--shadow-opacity");
  }
  getEqBarElements().forEach((bar) => {
    bar.style.removeProperty("height");
    bar.style.removeProperty("opacity");
  });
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
    const useFallback = !hasAnalyserSignal && (!state.analyser || state.audioSilentFrames > 14);
    if (useFallback) {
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
    updateEqualizerBars(state.freqData, hasAnalyserSignal, now);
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
// Contextual Greeting & Playback Speed Controls
// ============================================================================

function updateGreeting() {
  if (!el.stageGreetingTitle || !el.stageGreetingSub) return;
  const hour = new Date().getHours();
  const titleKey =
    hour < 12 ? "greetingMorning" : hour < 20 ? "greetingAfternoon" : "greetingEvening";
  el.stageGreetingTitle.textContent = t(titleKey);

  const isoDate =
    state.selectedSlateDate ||
    state.latestDate ||
    new Date().toISOString().slice(0, 10);
  const formattedDate = formatDatePillLabel(isoDate);
  el.stageGreetingSub.textContent = `${t("slateSubtitlePrefix")} · ${formattedDate}`;
}

function loadSavedPlaybackRate() {
  try {
    const raw = window.localStorage.getItem(PLAYBACK_RATE_STORAGE_KEY);
    const parsed = Number(raw);
    if (PLAYBACK_RATES.includes(parsed)) {
      state.playbackRate = parsed;
    }
  } catch {
    // ignore storage restrictions
  }
  applyPlaybackRate(state.playbackRate, { persist: false });
}

function formatPlaybackRateLabel(rate) {
  return `${rate === 1 ? "1" : String(rate)}×`;
}

function applyPlaybackRate(rate, { persist = true } = {}) {
  const valid = PLAYBACK_RATES.includes(rate) ? rate : 1;
  state.playbackRate = valid;
  try {
    state.player.playbackRate = valid;
    state.player.defaultPlaybackRate = valid;
  } catch {
    // ignore
  }
  if (el.playbackSpeedLabel) {
    el.playbackSpeedLabel.textContent = formatPlaybackRateLabel(valid);
  }
  if (el.playbackSpeedBtn) {
    el.playbackSpeedBtn.classList.toggle("is-boosted", valid > 1);
    el.playbackSpeedBtn.title = `${t("speedTitle")}: ${formatPlaybackRateLabel(valid)}`;
  }
  if (persist) {
    try {
      window.localStorage.setItem(PLAYBACK_RATE_STORAGE_KEY, String(valid));
    } catch {
      // ignore
    }
  }
}

function cyclePlaybackRate() {
  const idx = PLAYBACK_RATES.indexOf(state.playbackRate);
  const next = PLAYBACK_RATES[(idx + 1) % PLAYBACK_RATES.length];
  applyPlaybackRate(next, { persist: true });
}

// ============================================================================
// Voice Stage UI & State Machine
// ============================================================================

function setOrbState(nextState, customStatusText = "") {
  state.orbState = nextState;
  el.voiceOrb.dataset.state = nextState;
  if (el.voiceOrb.parentElement) {
    el.voiceOrb.parentElement.dataset.state = nextState;
  }
  if (el.voiceEqBars) {
    el.voiceEqBars.dataset.state = nextState;
  }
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

  if (el.shortcutSpaceLabel) {
    const isPlayingNow = nextState === "speaking" || nextState === "briefing";
    el.shortcutSpaceLabel.textContent = isPlayingNow ? t("shortcutPause") : t("shortcutTalk");
  }
  if (el.shortcutFocusLabel) {
    el.shortcutFocusLabel.textContent = t("shortcutFocus");
  }
  if (el.shortcutEscLabel) {
    el.shortcutEscLabel.textContent = t("shortcutInterrupt");
  }

  syncStageButtons();
  syncActiveGameHighlight();
}

// ============================================================================
// Focus Mode (Modo Enfoque Matutino)
// ============================================================================

function syncFocusModeUi() {
  const active = Boolean(state.focusMode);
  document.body.classList.toggle("focus-mode", active);
  if (el.focusModeBtn) {
    const label = active ? t("focusExitTitle") : t("focusEnterTitle");
    el.focusModeBtn.title = label;
    el.focusModeBtn.setAttribute("aria-label", label);
    el.focusModeBtn.setAttribute("aria-pressed", String(active));
  }
  if (el.focusIconExpand) el.focusIconExpand.classList.toggle("hidden", active);
  if (el.focusIconCollapse) el.focusIconCollapse.classList.toggle("hidden", !active);
}

function toggleFocusMode(forceVal = null) {
  const next = typeof forceVal === "boolean" ? forceVal : !state.focusMode;
  if (next === state.focusMode) return;
  state.focusMode = next;
  syncFocusModeUi();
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

function getActiveLyricsIndex() {
  if (state.isAudioPlaying && state.speakingSentenceIndex !== null) {
    return state.speakingSentenceIndex;
  }
  if (state.briefingPlaying && state.briefingSentenceIndex !== null) {
    return state.briefingSentenceIndex;
  }
  return null;
}

function syncLyricsClassesAndScroll() {
  if (!el.subtitleSentences || el.subtitleSentences.classList.contains("hidden")) return;
  const activeIdx = getActiveLyricsIndex();
  const nodes = el.subtitleSentences.querySelectorAll(".spoken-sentence");
  let activeNode = null;

  nodes.forEach((node) => {
    const idx = Number(node.getAttribute("data-sentence-idx"));
    node.classList.remove("is-past", "is-active", "is-upcoming");
    if (activeIdx !== null) {
      if (idx < activeIdx) {
        node.classList.add("is-past");
      } else if (idx === activeIdx) {
        node.classList.add("is-active");
        activeNode = node;
      } else {
        node.classList.add("is-upcoming");
      }
    }
  });

  if (activeNode && activeIdx !== state.lastScrolledLyricsIdx) {
    state.lastScrolledLyricsIdx = activeIdx;
    const container = el.subtitleSentences;
    if (container.scrollHeight > container.clientHeight + 4) {
      const targetTop = Math.max(
        0,
        activeNode.offsetTop - container.clientHeight / 2 + activeNode.offsetHeight / 2,
      );
      container.scrollTo({ top: targetTop, behavior: "smooth" });
    }
  } else if (activeIdx === null) {
    state.lastScrolledLyricsIdx = null;
  }
}

function buildFollowupChipsFromTrace(trace) {
  if (!trace) return [];
  const es = state.language !== "en";
  const resolved = trace.resolved_entities || {};
  const players = Array.isArray(resolved.players) ? resolved.players.filter(Boolean) : [];
  const teams = Array.isArray(resolved.teams) ? resolved.teams.filter(Boolean) : [];
  const toolNames = new Set(
    (Array.isArray(trace.tool_calls) ? trace.tool_calls : [])
      .map((tc) => String(tc?.tool_name || "").toLowerCase()),
  );

  const chips = [];
  const seen = new Set();
  const pushChip = (label, prompt) => {
    const key = label.toLowerCase();
    if (!label || !prompt || seen.has(key) || chips.length >= 3) return;
    seen.add(key);
    chips.push({ label, prompt });
  };

  if (players[0]) {
    const p = String(players[0]).trim();
    pushChip(
      es ? `Últimos 5 de ${p}` : `${p} last 5 games`,
      es
        ? `¿Cómo ha jugado ${p} en sus últimos 5 partidos?`
        : `How has ${p} performed in their last 5 games?`,
    );
  }

  if (teams[0]) {
    const code = normalizeTeamCode(teams[0]) || String(teams[0]).trim().toUpperCase();
    const full = NBA_TEAMS[code]?.name || String(teams[0]).trim();
    pushChip(
      es ? `Four Factors de ${code}` : `${code} Four Factors`,
      es
        ? `Dame los Four Factors y perfil avanzado de ${full} (${code}).`
        : `Give me the Four Factors and advanced profile for ${full} (${code}).`,
    );
    pushChip(
      es ? `Momentos clutch de ${code}` : `${code} clutch moments`,
      es
        ? `¿Cómo rindió ${full} (${code}) en momentos clutch y finales apretados?`
        : `How did ${full} (${code}) perform in clutch moments and close games?`,
    );
  }

  if (teams[1] && chips.length < 3) {
    const c1 = normalizeTeamCode(teams[0]) || String(teams[0]).trim().toUpperCase();
    const c2 = normalizeTeamCode(teams[1]) || String(teams[1]).trim().toUpperCase();
    const f1 = NBA_TEAMS[c1]?.name || c1;
    const f2 = NBA_TEAMS[c2]?.name || c2;
    pushChip(
      es ? `Comparar ${c1} vs ${c2}` : `Compare ${c1} vs ${c2}`,
      es
        ? `Compara las claves estadísticas entre ${f1} y ${f2}.`
        : `Compare the key stats between ${f1} and ${f2}.`,
    );
  }

  if (chips.length < 2 && !toolNames.has("get_standings")) {
    pushChip(
      es ? "Ver clasificación" : "View standings",
      es
        ? "¿Cómo está la clasificación actual de la NBA en el Este y el Oeste?"
        : "What do the current NBA East and West standings look like?",
    );
  }

  if (chips.length < 2 && !toolNames.has("get_league_leaders")) {
    pushChip(
      es ? "Líderes NBA" : "NBA leaders",
      es
        ? "¿Quiénes lideran la NBA en puntos, rebotes y asistencias esta temporada?"
        : "Who leads the NBA in points, rebounds, and assists this season?",
    );
  }

  if (chips.length < 2 && !toolNames.has("get_injury_report")) {
    pushChip(
      es ? "Últimas lesiones" : "Latest injuries",
      es
        ? "¿Cuáles son las lesiones más importantes de la NBA hoy?"
        : "What are the most important NBA injury updates today?",
    );
  }

  return chips.slice(0, 3);
}

function renderFollowupChips() {
  if (!el.followupChipsRow) return;
  const chips = state.followupChips || [];
  if (!chips.length) {
    el.followupChipsRow.classList.add("hidden");
    el.followupChipsRow.innerHTML = "";
    return;
  }
  el.followupChipsRow.classList.remove("hidden");
  el.followupChipsRow.innerHTML = chips
    .map(
      (chip) => `
        <button type="button" class="followup-chip" data-prompt="${escapeHtml(chip.prompt)}">
          <span>${escapeHtml(chip.label)}</span>
          <span class="followup-chip-arrow" aria-hidden="true">↗</span>
        </button>
      `,
    )
    .join("");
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

  // Agent spoken sentences (Apple Music Lyrics style)
  const nonEmpty = state.currentSentences.filter((s) => s && s.trim());
  if (!nonEmpty.length) {
    el.subtitlePlaceholder.classList.remove("hidden");
    el.subtitleSentences.classList.add("hidden");
    el.subtitlePlaceholder.innerHTML = t("placeholder");
    state.renderedSubtitleKey = "";
    state.lastScrolledLyricsIdx = null;
  } else {
    el.subtitlePlaceholder.classList.add("hidden");
    el.subtitleSentences.classList.remove("hidden");

    const nextKey = state.currentSentences.join("\u001f");
    if (nextKey !== state.renderedSubtitleKey) {
      const prevFirst = state.renderedSubtitleKey.split("\u001f")[0] || "";
      const nextFirst = state.currentSentences[0] || "";
      state.renderedSubtitleKey = nextKey;

      if (prevFirst !== nextFirst) {
        state.lastScrolledLyricsIdx = null;
        el.subtitleSentences.classList.remove("is-entering");
        void el.subtitleSentences.offsetWidth;
        el.subtitleSentences.classList.add("is-entering");
      }

      el.subtitleSentences.innerHTML = state.currentSentences
        .map((sent, idx) => {
          if (!sent || !sent.trim()) return "";
          return `<span class="spoken-sentence" data-sentence-idx="${idx}">${escapeHtml(sent)}</span>`;
        })
        .join("");
    }
    syncLyricsClassesAndScroll();
  }

  renderFollowupChips();

  // Grounding & tool verification pill + Replay button
  const hasTools = state.currentToolCalls.length > 0;
  const hasGrounding = Boolean(state.currentGrounding);
  const hasReplay = Boolean(state.lastAudioReplay);

  if (hasTools || hasGrounding || hasReplay) {
    el.subtitleFooter.classList.remove("hidden");
  } else {
    el.subtitleFooter.classList.add("hidden");
  }

  if (hasTools || hasGrounding) {
    el.verificationPill.classList.remove("hidden");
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
    el.verificationPill.classList.add("hidden");
  }

  if (el.replayAudioBtn) {
    el.replayAudioBtn.classList.toggle("hidden", !hasReplay);
    if (el.replayAudioLabel) {
      el.replayAudioLabel.textContent = t("replayBtn");
    }
  }
}

// ============================================================================
// Seamless Audio Playback Queue + Barge-In + Replay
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
  state.speechPaused = false;
  state.speakingSentenceIndex = null;
  state.briefingPlaying = false;
  state.briefingPaused = false;
  state.briefingSentenceIndex = null;
  state.activeChapterId = null;
  state.playingSingleChapter = false;
  el.briefingProgressWrap.classList.add("hidden");
  el.briefingProgressFill.style.width = "0%";
  stopAudioVisualizer();
  renderChapterPills();
}

function enqueueSentenceAudio({ index, audio_b64, audio_mime, isReplay = false }) {
  if (!audio_b64) return;
  if (state.briefingPlaying) {
    stopAllAudioPlayback();
  }
  const chunk = {
    index: typeof index === "number" ? index : state.audioQueue.length,
    audio_b64,
    audio_mime: audio_mime || "audio/mpeg",
  };
  if (!isReplay) {
    state.currentTurnAudioChunks.push(chunk);
    state.lastAudioReplay = {
      kind: "sentences",
      chunks: [...state.currentTurnAudioChunks],
    };
    renderSubtitles();
  }
  state.audioQueue.push(chunk);
  if (!state.isAudioPlaying) {
    playNextQueuedSentence();
  }
}

function handleReplayLastAudio() {
  if (!state.lastAudioReplay) return;
  unlockAudioPlayback();
  if (state.callActive) {
    stopCallMode();
  } else {
    stopAllAudioPlayback();
    state.isStreamingTurn = false;
  }

  const replay = state.lastAudioReplay;
  if (replay.kind === "briefing" && replay.audio_b64) {
    playBriefingBlob(replay.audio_b64, replay.audio_mime || "audio/mpeg", {
      chapterId: replay.chapterId || null,
      singleChapter: Boolean(replay.singleChapter),
    });
    return;
  }

  if (replay.kind === "sentences" && Array.isArray(replay.chunks) && replay.chunks.length) {
    state.spokenSentencesCompleted = 0;
    replay.chunks.forEach((chunk) => {
      enqueueSentenceAudio({ ...chunk, isReplay: true });
    });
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
    state.player.playbackRate = state.playbackRate;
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
// Morning Briefing & Interactive 4-Chapter Program
// (GET /api/briefing · POST /api/briefing/chapter)
// ============================================================================

function syncToneUi() {
  if (el.toneSegmented) {
    el.toneSegmented.querySelectorAll(".tone-pill").forEach((btn) => {
      const toneId = btn.getAttribute("data-tone");
      const meta = BRIEFING_TONES.find((item) => item.id === toneId);
      if (meta) {
        btn.textContent = state.language === "en" ? meta.en : meta.es;
      }
      btn.classList.toggle("active", toneId === state.briefingTone);
    });
  }
  if (el.toneSelect) {
    el.toneSelect.innerHTML = BRIEFING_TONES.map((item) => {
      const lbl = state.language === "en" ? item.modalEn : item.modalEs;
      return `<option value="${escapeHtml(item.id)}">${escapeHtml(lbl)}</option>`;
    }).join("");
    el.toneSelect.value = state.briefingTone;
  }
}

function renderChapterPills() {
  if (!el.chapterPills) return;
  const labelById = new Map();
  BRIEFING_CHAPTERS.forEach((ch) => {
    labelById.set(ch.id, state.language === "en" ? ch.en : ch.es);
  });

  el.chapterPills.querySelectorAll(".chapter-pill").forEach((btn) => {
    const cid = btn.getAttribute("data-chapter");
    const isActive = state.briefingPlaying && state.activeChapterId === cid;
    const isLoading = state.loadingChapterId === cid;
    btn.classList.toggle("is-active", isActive);
    btn.classList.toggle("is-loading", isLoading);
    btn.setAttribute("aria-pressed", String(isActive));
    const textEl = btn.querySelector(".chapter-text");
    if (textEl && labelById.has(cid)) {
      textEl.textContent = labelById.get(cid);
    }
  });
}

async function persistUserProfile(overrides = {}) {
  const payload = {
    favorite_teams: overrides.favorite_teams ?? state.favoriteTeams,
    watchlist_players: overrides.watchlist_players ?? state.watchlistPlayers,
    briefing_tone: overrides.briefing_tone ?? state.briefingTone,
    language: overrides.language ?? state.language,
  };
  try {
    const res = await fetch("/api/profile", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      const data = await res.json();
      if (Array.isArray(data.favorite_teams)) state.favoriteTeams = data.favorite_teams;
      if (Array.isArray(data.watchlist_players)) state.watchlistPlayers = data.watchlist_players;
      if (data.briefing_tone) state.briefingTone = data.briefing_tone;
      if (data.language === "es" || data.language === "en") state.language = data.language;
      return data;
    }
  } catch {
    // Graceful fallback if endpoint is unavailable
  }
  return null;
}

async function handleToneChange(nextTone) {
  if (!["express", "radio", "analytic"].includes(nextTone) || nextTone === state.briefingTone) return;
  state.briefingTone = nextTone;
  syncToneUi();
  await persistUserProfile({ briefing_tone: nextTone });
  const meta = BRIEFING_TONES.find((item) => item.id === nextTone);
  const label = meta ? (state.language === "en" ? meta.en : meta.es) : nextTone;
  showToast(
    state.language === "es"
      ? `Tono del resumen: ${label}`
      : `Briefing tone: ${label}`,
    "info",
    2200,
  );
}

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
  if (state.activeGameKey) setActiveGameKey(null);

  setOrbState("thinking", state.language === "es" ? "Preparando resumen de hoy…" : "Preparing today's briefing…");

  const params = new URLSearchParams({
    language: state.language,
    tone: state.briefingTone,
    with_audio: "true",
    refresh: "false",
  });

  try {
    const res = await fetch(`/api/briefing?${params.toString()}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    state.briefingData = data;

    const b = data.briefing || {};
    state.briefingChapters = Array.isArray(b.chapters) ? b.chapters : [];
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
    state.followupChips = [];

    // Seed Ambient Team Tint from first chapter if available
    const firstChapter = state.briefingChapters[0];
    if (firstChapter && Array.isArray(firstChapter.teams) && firstChapter.teams[0]) {
      setAmbientTeamTint(firstChapter.teams[0]);
    }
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

    playBriefingBlob(data.audio_b64, data.audio_mime || "audio/mpeg", {
      chapterId: firstChapter?.chapter_id || null,
      singleChapter: false,
    });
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

async function handleChapterClick(chapterId) {
  unlockAudioPlayback();

  // Clicking the currently playing single chapter stops it cleanly
  if (state.briefingPlaying && state.playingSingleChapter && state.activeChapterId === chapterId) {
    stopAllAudioPlayback();
    setOrbState("idle");
    return;
  }

  // Stop any active call or voice response cleanly
  if (state.callActive) {
    stopCallMode();
  } else if (state.isAudioPlaying || state.isStreamingTurn || state.briefingPlaying) {
    stopAllAudioPlayback();
    state.isStreamingTurn = false;
  }
  if (state.activeGameKey) setActiveGameKey(null);

  state.loadingChapterId = chapterId;
  renderChapterPills();

  const chMeta = BRIEFING_CHAPTERS.find((c) => c.id === chapterId);
  const chLabel = chMeta ? (state.language === "en" ? chMeta.en : chMeta.es) : chapterId;
  setOrbState(
    "thinking",
    state.language === "es" ? `Preparando ${chLabel}…` : `Loading ${chLabel}…`,
  );

  try {
    const res = await fetch("/api/briefing/chapter", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        chapter_id: chapterId,
        language: state.language,
        tone: state.briefingTone,
        with_audio: true,
      }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    const chapter = data.chapter || {};

    state.lastUserText = "";
    state.lastUserInterim = false;
    state.currentSentences = Array.isArray(chapter.sentences) && chapter.sentences.length
      ? chapter.sentences
      : chapter.script
        ? [chapter.script]
        : [];
    state.currentToolCalls = [{ tool_name: `briefing_${chapterId}`, duration_ms: 0 }];
    state.currentGrounding = { passed: true };
    state.currentTtfaMs = null;
    state.currentTrace = null;
    state.followupChips = [];

    if (Array.isArray(chapter.teams) && chapter.teams[0]) {
      setAmbientTeamTint(chapter.teams[0]);
    }

    renderSubtitles();

    if (!data.audio_b64) {
      state.loadingChapterId = null;
      renderChapterPills();
      setOrbState("idle");
      showToast(
        state.language === "es"
          ? "Capítulo cargado en texto sin audio TTS."
          : "Chapter loaded as text without TTS audio.",
        "info",
      );
      return;
    }

    state.loadingChapterId = null;
    playBriefingBlob(data.audio_b64, data.audio_mime || "audio/mpeg", {
      chapterId,
      singleChapter: true,
    });
  } catch (err) {
    state.loadingChapterId = null;
    renderChapterPills();
    setOrbState("idle");
    showToast(
      state.language === "es"
        ? `No se pudo cargar el capítulo: ${err.message}`
        : `Failed to load chapter: ${err.message}`,
      "error",
    );
  }
}

function estimateBriefingSentenceIndex(ratio) {
  const sentences = state.currentSentences || [];
  if (!sentences.length) return null;
  const clamped = Math.max(0, Math.min(0.9999, Number(ratio) || 0));

  // Weight each sentence proportionally by character length for realistic TTS sync
  const weights = sentences.map((s) => Math.max(12, String(s || "").trim().length));
  const totalWeight = weights.reduce((acc, w) => acc + w, 0);
  if (totalWeight <= 0) {
    return Math.min(sentences.length - 1, Math.floor(clamped * sentences.length));
  }

  const target = clamped * totalWeight;
  let accum = 0;
  for (let i = 0; i < sentences.length; i += 1) {
    accum += weights[i];
    if (target < accum) return i;
  }
  return sentences.length - 1;
}

function updateActiveChapterFromProgress(ratio) {
  const estIdx = estimateBriefingSentenceIndex(ratio);
  if (estIdx !== null && estIdx !== state.briefingSentenceIndex) {
    state.briefingSentenceIndex = estIdx;
    syncLyricsClassesAndScroll();
  }

  if (state.playingSingleChapter || !state.briefingChapters.length) return;
  const idxForChapter = estIdx !== null ? estIdx : 0;

  let matched = state.briefingChapters[0];
  for (const ch of state.briefingChapters) {
    const startIdx = Number(ch.start_sentence_index) || 0;
    if (idxForChapter >= startIdx) {
      matched = ch;
    }
  }

  if (matched && matched.chapter_id && matched.chapter_id !== state.activeChapterId) {
    state.activeChapterId = matched.chapter_id;
    renderChapterPills();
    if (Array.isArray(matched.teams) && matched.teams[0]) {
      setAmbientTeamTint(matched.teams[0]);
    }
  }
}

function playBriefingBlob(audioB64, audioMime, { chapterId = null, singleChapter = false } = {}) {
  stopAllAudioPlayback();
  state.lastAudioReplay = {
    kind: "briefing",
    audio_b64: audioB64,
    audio_mime: audioMime || "audio/mpeg",
    chapterId,
    singleChapter,
  };
  try {
    const url = base64ToBlobUrl(audioB64, audioMime);
    state.activeBlobUrl = url;
    state.briefingPlaying = true;
    state.briefingPaused = false;
    state.briefingSentenceIndex = state.currentSentences.length ? 0 : null;
    state.activeChapterId = chapterId;
    state.playingSingleChapter = singleChapter;
    el.briefingProgressWrap.classList.remove("hidden");
    setOrbState("briefing");
    renderChapterPills();
    renderSubtitles();

    state.player.onloadedmetadata = () => {
      el.briefingTime.textContent = `0:00 / ${fmtTimeSec(state.player.duration)}`;
    };

    state.player.ontimeupdate = () => {
      const cur = state.player.currentTime || 0;
      const dur = Number.isFinite(state.player.duration) ? state.player.duration : 0;
      const ratio = dur > 0 ? Math.max(0, Math.min(1, cur / dur)) : 0;
      el.briefingProgressFill.style.width = `${(ratio * 100).toFixed(1)}%`;
      el.briefingTime.textContent = `${fmtTimeSec(cur)} / ${fmtTimeSec(dur)}`;
      if (dur > 0) {
        updateActiveChapterFromProgress(ratio);
      }
    };

    state.player.onended = () => {
      stopAllAudioPlayback();
      setOrbState("idle");
      renderSubtitles();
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
    state.player.playbackRate = state.playbackRate;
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
  state.currentTurnAudioChunks = [];
  state.isStreamingTurn = true;
  state.lastUserText = userText;
  state.lastUserInterim = false;
  state.currentSentences = [];
  state.renderedSubtitleKey = "";
  state.lastScrolledLyricsIdx = null;
  state.followupChips = [];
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
      // Update Ambient Team Tint & Active Game Card Highlight whenever a turn resolves a team
      const resolvedTeams = resp.trace.resolved_entities?.teams;
      if (Array.isArray(resolvedTeams) && resolvedTeams.length) {
        setAmbientTeamTint(resolvedTeams[0]);
        const matchedGameKey = matchGameKeyFromTeams(resolvedTeams);
        if (matchedGameKey) {
          setActiveGameKey(matchedGameKey);
        }
      }
      state.followupChips = buildFollowupChipsFromTrace(resp.trace);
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
// Shimmer Skeleton Loaders (Zero Layout Shift)
// ============================================================================

function renderGamesSkeleton(count = 4) {
  const widths = [
    ["skel-w-60", "skel-w-52"],
    ["skel-w-56", "skel-w-64"],
    ["skel-w-52", "skel-w-58"],
    ["skel-w-64", "skel-w-56"],
  ];
  return Array.from({ length: count }, (_, idx) => {
    const [w1, w2] = widths[idx % widths.length];
    return `
      <div class="skeleton-game-card" aria-hidden="true">
        <div class="skel-row-between">
          <span class="skel-pill skel-w-44"></span>
          <span class="skel-pill skel-w-36"></span>
        </div>
        <div class="skel-team-row">
          <span class="skel-circle"></span>
          <span class="skel-line ${w1}"></span>
          <span class="skel-score"></span>
        </div>
        <div class="skel-team-row">
          <span class="skel-circle"></span>
          <span class="skel-line ${w2}"></span>
          <span class="skel-score"></span>
        </div>
      </div>
    `;
  }).join("");
}

function renderStandingsSkeleton(count = 8) {
  const widths = ["skel-w-64", "skel-w-56", "skel-w-60", "skel-w-52", "skel-w-58"];
  return Array.from({ length: count }, (_, idx) => `
    <div class="skeleton-standing-row" aria-hidden="true">
      <span class="skel-line skel-w-16"></span>
      <span class="skel-team-mini">
        <span class="skel-circle-sm"></span>
        <span class="skel-line ${widths[idx % widths.length]}"></span>
      </span>
      <span class="skel-line skel-w-32"></span>
      <span class="skel-line skel-w-24"></span>
    </div>
  `).join("");
}

function renderLeadersSkeleton(count = 7) {
  const widths = ["skel-w-64", "skel-w-56", "skel-w-60", "skel-w-52", "skel-w-58"];
  return Array.from({ length: count }, (_, idx) => `
    <div class="skeleton-leader-row" aria-hidden="true">
      <span class="skel-line skel-w-16"></span>
      <span class="skel-circle-lg"></span>
      <span class="skel-stack">
        <span class="skel-line ${widths[idx % widths.length]}"></span>
        <span class="skel-line skel-w-32"></span>
      </span>
      <span class="skel-score"></span>
    </div>
  `).join("");
}

function getGameKey(game) {
  const away = String(game.away_team || "").toUpperCase();
  const home = String(game.home_team || "").toUpperCase();
  return `${away}@${home}`;
}

function matchGameKeyFromTeams(rawTeams) {
  const codes = (Array.isArray(rawTeams) ? rawTeams : [])
    .map((x) => normalizeTeamCode(x))
    .filter(Boolean);
  if (!codes.length || !state.slateGames.length) return null;

  const codeSet = new Set(codes);
  // First try exact 2-team matchup match
  if (codeSet.size >= 2) {
    const exact = state.slateGames.find((g) => {
      const a = normalizeTeamCode(g.away_team);
      const h = normalizeTeamCode(g.home_team);
      return a && h && codeSet.has(a) && codeSet.has(h);
    });
    if (exact) return getGameKey(exact);
  }
  // Fall back to first game containing the primary mentioned team
  const primary = codes[0];
  const single = state.slateGames.find((g) => {
    const a = normalizeTeamCode(g.away_team);
    const h = normalizeTeamCode(g.home_team);
    return a === primary || h === primary;
  });
  return single ? getGameKey(single) : null;
}

function setActiveGameKey(gameKey) {
  state.activeGameKey = gameKey || null;
  renderScoreboard();
}

function syncActiveGameHighlight() {
  if (!el.scoreboardGrid) return;
  const speakingNow =
    state.isAudioPlaying || state.isStreamingTurn || state.orbState === "speaking";
  el.scoreboardGrid.querySelectorAll(".game-card").forEach((card) => {
    const key = card.getAttribute("data-game-key");
    const isPlaying = Boolean(state.activeGameKey && key === state.activeGameKey);
    card.classList.toggle("is-playing", isPlaying);
    card.classList.toggle("is-speaking", isPlaying && speakingNow);
  });
}

// ============================================================================
// Right Sidebar Multi-Tab Hub: Partidos | Clasificación | Líderes
// ============================================================================

function syncMobileNavUi() {
  if (el.studioMain) {
    el.studioMain.dataset.mobileView = state.mobileView;
  }
  el.mobileNavButtons.forEach((btn) => {
    const active = btn.dataset.mobileView === state.mobileView;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-pressed", String(active));
  });
}

function setMobileView(viewName) {
  if (!["voice", "games", "standings", "leaders"].includes(viewName)) return;
  state.mobileView = viewName;
  if (viewName !== "voice") {
    switchSidebarTab(viewName);
  }
  syncMobileNavUi();
  if (window.innerWidth <= 860) {
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
}

function returnToVoiceOnMobile() {
  if (window.innerWidth <= 860 && state.mobileView !== "voice") {
    setMobileView("voice");
  }
}

function switchSidebarTab(tabName) {
  if (!["games", "standings", "leaders"].includes(tabName)) return;
  state.activeSidebarTab = tabName;

  el.sidebarTabs.forEach((btn) => {
    const active = btn.dataset.sidebarTab === tabName;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", String(active));
  });

  Object.entries(el.sidebarPanels).forEach(([key, panel]) => {
    if (panel) panel.classList.toggle("active", key === tabName);
  });

  if (state.mobileView !== "voice" && state.mobileView !== tabName) {
    state.mobileView = tabName;
    syncMobileNavUi();
  }

  if (tabName === "standings" && !state.standingsData && !state.standingsLoading) {
    loadStandings();
  }
  if (tabName === "leaders" && !state.leadersCache[state.leadersCategory] && !state.leadersLoading) {
    loadLeaders(state.leadersCategory);
  }
}

function getScoreDiffId(game) {
  return String(game.game_id || getGameKey(game));
}

function snapshotScores(games) {
  const map = {};
  (games || []).forEach((g) => {
    map[getScoreDiffId(g)] = {
      away: Number(g.away_score ?? 0),
      home: Number(g.home_score ?? 0),
    };
  });
  return map;
}

function hasAnyLiveGame(games = state.slateGames) {
  return (games || []).some((g) =>
    String(g.status || "").trim().toUpperCase().startsWith("LIVE"),
  );
}

function renderLiveAutoRefreshPill() {
  if (!el.liveAutorefreshBtn || !el.liveAutorefreshLabel) return;
  const hasLive = hasAnyLiveGame();
  el.liveAutorefreshBtn.classList.toggle("hidden", !hasLive);
  if (!hasLive) return;

  const paused = !state.liveAutoRefreshEnabled;
  el.liveAutorefreshBtn.classList.toggle("is-paused", paused);
  el.liveAutorefreshBtn.setAttribute("aria-pressed", String(!paused));
  el.liveAutorefreshBtn.title = paused ? t("autoRefreshPausedTitle") : t("autoRefreshTitle");

  if (state.liveAutoRefreshBusy) {
    el.liveAutorefreshLabel.textContent = "Auto · …";
  } else if (paused) {
    el.liveAutorefreshLabel.textContent = t("autoRefreshPaused");
  } else {
    el.liveAutorefreshLabel.textContent = `Auto · ${state.liveAutoRefreshCountdown}s`;
  }
}

function stopLiveAutoRefreshTimer() {
  if (state.liveAutoRefreshTimer) {
    clearInterval(state.liveAutoRefreshTimer);
    state.liveAutoRefreshTimer = null;
  }
}

function syncLiveAutoRefreshState() {
  const hasLive = hasAnyLiveGame();
  if (!hasLive) {
    stopLiveAutoRefreshTimer();
    state.liveAutoRefreshCountdown = 60;
    renderLiveAutoRefreshPill();
    return;
  }

  renderLiveAutoRefreshPill();
  if (state.liveAutoRefreshEnabled && !state.liveAutoRefreshTimer) {
    state.liveAutoRefreshTimer = window.setInterval(() => {
      if (!hasAnyLiveGame() || !state.liveAutoRefreshEnabled) {
        stopLiveAutoRefreshTimer();
        renderLiveAutoRefreshPill();
        return;
      }
      if (state.liveAutoRefreshBusy) return;
      state.liveAutoRefreshCountdown -= 1;
      if (state.liveAutoRefreshCountdown <= 0) {
        state.liveAutoRefreshCountdown = 60;
        silentLiveRefresh();
      } else {
        renderLiveAutoRefreshPill();
      }
    }, 1000);
  } else if (!state.liveAutoRefreshEnabled) {
    stopLiveAutoRefreshTimer();
  }
}

function toggleLiveAutoRefresh() {
  state.liveAutoRefreshEnabled = !state.liveAutoRefreshEnabled;
  if (state.liveAutoRefreshEnabled && state.liveAutoRefreshCountdown <= 0) {
    state.liveAutoRefreshCountdown = 60;
  }
  syncLiveAutoRefreshState();
}

async function silentLiveRefresh() {
  if (state.liveAutoRefreshBusy) return;
  state.liveAutoRefreshBusy = true;
  renderLiveAutoRefreshPill();

  try {
    // 1. Trigger silent live sync on backend (non-blocking if unavailable)
    await fetch("/api/sync/live", { method: "POST" }).catch(() => {});

    // 2. Re-fetch current slate without wiping cards to skeletons
    const query = state.selectedSlateDate
      ? `?date=${encodeURIComponent(state.selectedSlateDate)}`
      : "";
    const res = await fetch(`/api/slate${query}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();

    const nextGames = Array.isArray(data.games) ? data.games : [];
    const prevMap = state.prevScoresByGameId || {};
    const changed = new Set();

    nextGames.forEach((g) => {
      const id = getScoreDiffId(g);
      const prev = prevMap[id];
      const nextAway = Number(g.away_score ?? 0);
      const nextHome = Number(g.home_score ?? 0);
      if (prev) {
        if (nextAway > prev.away) changed.add(`${id}:away`);
        if (nextHome > prev.home) changed.add(`${id}:home`);
      }
    });

    state.slateGames = nextGames;
    state.slateStorylines = Array.isArray(data.storylines) ? data.storylines : state.slateStorylines;
    state.slateUpcoming = Array.isArray(data.upcoming) ? data.upcoming : state.slateUpcoming;
    state.prevScoresByGameId = snapshotScores(nextGames);
    state.flashingScoreKeys = changed;

    renderScoreboard();
    renderUpcomingGames();

    if (changed.size > 0) {
      if (state.scoreFlashClearTimer) clearTimeout(state.scoreFlashClearTimer);
      state.scoreFlashClearTimer = window.setTimeout(() => {
        state.flashingScoreKeys = new Set();
        state.scoreFlashClearTimer = null;
      }, 1550);
    }
  } catch {
    // Silent retry on next 60s tick
  } finally {
    state.liveAutoRefreshBusy = false;
    state.liveAutoRefreshCountdown = 60;
    syncLiveAutoRefreshState();
  }
}

async function loadSlate(targetDate = null) {
  if (el.scoreboardGrid) {
    el.scoreboardGrid.innerHTML = renderGamesSkeleton(4);
  }
  try {
    const query = targetDate ? `?date=${encodeURIComponent(targetDate)}` : "";
    const res = await fetch(`/api/slate${query}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();

    state.slateGames = Array.isArray(data.games) ? data.games : [];
    state.slateStorylines = Array.isArray(data.storylines) ? data.storylines : [];
    state.slateUpcoming = Array.isArray(data.upcoming) ? data.upcoming : [];
    state.flashingScoreKeys = new Set();
    state.prevScoresByGameId = snapshotScores(state.slateGames);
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
      updateGreeting();
    }

    renderDatePills();
    renderScoreboard();
    renderUpcomingGames();
    syncLiveAutoRefreshState();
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

function renderTeamRow({ code, name, score, logo, rowClass, isScheduled, scoreFlash = false }) {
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
      <span class="team-score mono ${scoreFlash ? "score-flash" : ""}">${escapeHtml(displayScore)}</span>
    </div>
  `;
}

function renderScoreboard() {
  const favSet = new Set(state.favoriteTeams.map((f) => String(f).toUpperCase()));
  const allGames = state.slateGames || [];
  const filteredGames =
    state.gamesFilter === "favorites"
      ? allGames.filter((g) => {
          const away = String(g.away_team || "").toUpperCase();
          const home = String(g.home_team || "").toUpperCase();
          return favSet.has(away) || favSet.has(home);
        })
      : allGames;

  el.gamesCountPill.textContent =
    state.gamesFilter === "favorites" && allGames.length
      ? `${filteredGames.length}/${allGames.length}`
      : String(filteredGames.length);

  if (!filteredGames.length) {
    const emptyMsg =
      state.gamesFilter === "favorites" && allGames.length > 0
        ? t("noFavGames")
        : t("noGames");
    el.scoreboardGrid.innerHTML = `<div class="scoreboard-empty">${escapeHtml(emptyMsg)}</div>`;
    return;
  }

  const storylineByGameId = new Map();
  state.slateStorylines.forEach((s) => {
    if (s.game_id) storylineByGameId.set(s.game_id, s);
  });

  const speakingNow =
    state.isAudioPlaying || state.isStreamingTurn || state.orbState === "speaking";

  el.scoreboardGrid.innerHTML = filteredGames
    .map((g) => {
      const away = String(g.away_team || "").toUpperCase();
      const home = String(g.home_team || "").toUpperCase();
      const gameKey = getGameKey(g);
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
      const isPlaying = Boolean(state.activeGameKey && state.activeGameKey === gameKey);

      // Broadcast 3px left accent bar: winning team color for final games, home team color for live/upcoming
      const accentTeamCode = normalizeTeamCode(
        isFinal && awayWon ? away : isFinal && homeWon ? home : home || away,
      );
      const accentColor = (accentTeamCode && NBA_TEAMS[accentTeamCode]?.color) || "#ea580c";
      const accentRgb = hexToRgbTriplet(accentColor);

      const badges = [];
      if (isPlaying) {
        badges.push(
          '<span class="mini-audio-eq" aria-hidden="true"><span></span><span></span><span></span></span>',
        );
      }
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
          class="game-card ${isFav ? "is-fav" : ""} ${isLive ? "is-live" : ""} ${isPlaying ? "is-playing" : ""} ${isPlaying && speakingNow ? "is-speaking" : ""}"
          style="--card-accent:${escapeHtml(accentColor)};--card-accent-rgb:${escapeHtml(accentRgb)}"
          data-game-key="${escapeHtml(gameKey)}"
          data-away="${escapeHtml(g.away_team_name || away)}"
          data-home="${escapeHtml(g.home_team_name || home)}"
          data-away-code="${escapeHtml(away)}"
          data-home-code="${escapeHtml(home)}"
          data-winner-code="${escapeHtml(awayWon ? away : homeWon ? home : home)}"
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
              scoreFlash: state.flashingScoreKeys.has(`${getScoreDiffId(g)}:away`),
            })}
            ${renderTeamRow({
              code: home,
              name: g.home_team_name,
              score: homeScore,
              logo: g.home_logo,
              rowClass: homeCls,
              isScheduled,
              scoreFlash: state.flashingScoreKeys.has(`${getScoreDiffId(g)}:home`),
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

function renderUpcomingGames() {
  if (!el.upcomingSection || !el.upcomingList) return;
  const list = state.slateUpcoming || [];
  if (!list.length) {
    el.upcomingSection.classList.add("hidden");
    el.upcomingList.innerHTML = "";
    return;
  }

  el.upcomingSection.classList.remove("hidden");
  el.upcomingCountPill.textContent = String(list.length);
  el.upcomingHeading.textContent = t("upcomingHeading");

  el.upcomingList.innerHTML = list
    .map((u) => {
      const away = String(u.away_team || "").toUpperCase();
      const home = String(u.home_team || "").toUpperCase();
      const awayName = u.away_team_name || away;
      const homeName = u.home_team_name || home;
      const tipoff = u.tipoff_label || formatDatePillLabel(u.game_date) || "—";
      const dateSuffix = u.game_date && !String(tipoff).includes(u.game_date)
        ? `${formatDatePillLabel(u.game_date)} · ${tipoff}`
        : tipoff;
      const broadcast = u.broadcast ? String(u.broadcast).trim() : "";

      return `
        <button
          type="button"
          class="upcoming-card"
          data-away="${escapeHtml(awayName)}"
          data-home="${escapeHtml(homeName)}"
          data-away-code="${escapeHtml(away)}"
          data-home-code="${escapeHtml(home)}"
          data-matchup="${escapeHtml(away)} @ ${escapeHtml(home)}"
        >
          <div class="upcoming-matchup">
            <span class="upcoming-team-mini">
              ${u.away_logo ? `<img class="upcoming-logo" src="${escapeHtml(u.away_logo)}" alt="${escapeHtml(away)}" loading="lazy" />` : ""}
              <span>${escapeHtml(away)}</span>
            </span>
            <span class="upcoming-at">@</span>
            <span class="upcoming-team-mini">
              ${u.home_logo ? `<img class="upcoming-logo" src="${escapeHtml(u.home_logo)}" alt="${escapeHtml(home)}" loading="lazy" />` : ""}
              <span>${escapeHtml(home)}</span>
            </span>
          </div>
          <div class="upcoming-meta">
            <span class="upcoming-tipoff mono">${escapeHtml(dateSuffix)}</span>
            ${broadcast ? `<span class="upcoming-broadcast">${escapeHtml(broadcast)}</span>` : ""}
          </div>
        </button>
      `;
    })
    .join("");
}

// --- Tab 2: Clasificación (GET /api/standings) ---

async function loadStandings(force = false) {
  if (state.standingsLoading) return;
  if (state.standingsData && !force) {
    renderStandings();
    return;
  }

  state.standingsLoading = true;
  if (el.standingsList) {
    el.standingsList.innerHTML = renderStandingsSkeleton(9);
  }

  try {
    const res = await fetch("/api/standings");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    state.standingsData = {
      east: Array.isArray(data.east) ? data.east : [],
      west: Array.isArray(data.west) ? data.west : [],
    };
    renderStandings();
  } catch (err) {
    if (el.standingsList) {
      el.standingsList.innerHTML = `<div class="scoreboard-empty">${escapeHtml(err.message)}</div>`;
    }
  } finally {
    state.standingsLoading = false;
  }
}

function resolveRecentForm(row) {
  if (Array.isArray(row.recent_form) && row.recent_form.length) {
    return row.recent_form
      .slice(-5)
      .map((item) => {
        const up = String(item || "").trim().toUpperCase();
        return up.startsWith("W") ? "W" : up.startsWith("L") ? "L" : "";
      });
  }
  // Graceful fallback from streak (e.g. "W3" -> [..., "L", "W", "W", "W"])
  const streak = String(row.streak || "").trim().toUpperCase();
  const match = /^([WL])(\d+)$/.exec(streak);
  if (!match) return [];
  const letter = match[1];
  const opp = letter === "W" ? "L" : "W";
  const count = Math.min(5, Math.max(1, parseInt(match[2], 10)));
  const dots = new Array(5).fill("");
  for (let i = 5 - count; i < 5; i += 1) {
    dots[i] = letter;
  }
  if (5 - count - 1 >= 0) {
    dots[5 - count - 1] = opp;
  }
  return dots;
}

function renderFormDotsHtml(row) {
  const form = resolveRecentForm(row);
  if (!form.length) return "";
  const labelSeq = form.map((x) => x || "·").join("-");
  const dotsHtml = form
    .map((res) => {
      const cls = res === "W" ? "win" : res === "L" ? "loss" : "";
      return `<span class="form-dot ${cls}"></span>`;
    })
    .join("");
  return `<span class="form-dots" title="${escapeHtml(t("last5Label"))}: ${escapeHtml(labelSeq)}" aria-label="${escapeHtml(t("last5Label"))} ${escapeHtml(labelSeq)}">${dotsHtml}</span>`;
}

function renderStandings() {
  if (!el.standingsList) return;
  const rows = state.standingsData?.[state.standingsConf] || [];
  if (!rows.length) {
    el.standingsList.innerHTML = `<div class="scoreboard-empty">${escapeHtml(t("noStandings"))}</div>`;
    return;
  }

  const favSet = new Set(state.favoriteTeams.map((f) => String(f).toUpperCase()));

  const headerHtml = `
    <div class="standings-head-row" aria-hidden="true">
      <span>#</span>
      <span>${escapeHtml(t("colTeam"))}</span>
      <span class="col-r">${escapeHtml(t("colWL"))}</span>
      <span class="col-r">${escapeHtml(t("colGB"))}</span>
      <span class="col-r">${escapeHtml(t("colNet"))}</span>
      <span class="col-r">${escapeHtml(t("colStreak"))}</span>
    </div>
  `;

  const bodyHtml = rows
    .map((row, index) => {
      const rank = Number(row.conf_rank ?? index + 1);
      const code = String(row.team || "").toUpperCase();
      const name = String(row.team_name || code);
      const shortName = name.split(" ").slice(-1)[0] || name;
      const wins = Number(row.wins ?? 0);
      const losses = Number(row.losses ?? 0);
      const gbVal = Number(row.games_behind ?? 0);
      const gbText = gbVal <= 0 ? "—" : gbVal.toFixed(1).replace(/\.0$/, "");
      const netVal = Number(row.net_rtg);
      const netText = Number.isFinite(netVal)
        ? `${netVal > 0 ? "+" : ""}${netVal.toFixed(1)}`
        : "—";
      const netCls = Number.isFinite(netVal)
        ? netVal > 0.05
          ? "pos"
          : netVal < -0.05
            ? "neg"
            : ""
        : "";

      const streak = String(row.streak || "—").trim();
      const streakCls = streak.toUpperCase().startsWith("W")
        ? "streak-w"
        : streak.toUpperCase().startsWith("L")
          ? "streak-l"
          : "";
      const isFav = favSet.has(code);

      let dividerHtml = "";
      if (rank === 6 && index < rows.length - 1) {
        dividerHtml = `<div class="standing-divider divider-playoffs">${escapeHtml(t("playoffsDivider"))}</div>`;
      } else if (rank === 10 && index < rows.length - 1) {
        dividerHtml = `<div class="standing-divider divider-playin">${escapeHtml(t("playInDivider"))}</div>`;
      }

      return `
        <button
          type="button"
          class="standing-row ${isFav ? "is-fav" : ""}"
          data-team-code="${escapeHtml(code)}"
          data-team-name="${escapeHtml(name)}"
          title="${escapeHtml(name)} (${wins}-${losses})"
        >
          <span class="standing-rank mono">${rank}</span>
          <span class="standing-team">
            <span class="standing-logo-wrap">
              ${
                row.logo
                  ? `<img class="standing-logo" src="${escapeHtml(row.logo)}" alt="${escapeHtml(code)}" loading="lazy" />`
                  : ""
              }
              <span class="standing-monogram ${row.logo ? "" : "visible"}">${escapeHtml(code)}</span>
            </span>
            <span class="standing-team-stack">
              <span class="standing-team-text">
                <span class="standing-code">${escapeHtml(code)}</span>
                <span class="standing-name">${escapeHtml(shortName)}</span>
                ${isFav ? '<span class="standing-fav-star" title="Favorito">★</span>' : ""}
              </span>
              ${renderFormDotsHtml(row)}
            </span>
          </span>
          <span class="standing-wl mono">${wins}-${losses}</span>
          <span class="standing-gb mono">${escapeHtml(gbText)}</span>
          <span class="standing-net mono ${netCls}">${escapeHtml(netText)}</span>
          <span class="standing-streak mono ${streakCls}">${escapeHtml(streak)}</span>
        </button>
        ${dividerHtml}
      `;
    })
    .join("");

  el.standingsList.innerHTML = headerHtml + bodyHtml;
}

// --- Tab 3: Líderes (GET /api/leaders?category=...&top_k=10) ---

async function loadLeaders(category = state.leadersCategory, force = false) {
  state.leadersCategory = category;
  syncLeadersCatPills();

  if (!force && state.leadersCache[category]) {
    renderLeaders(state.leadersCache[category]);
    return;
  }

  state.leadersLoading = true;
  if (el.leadersList) {
    el.leadersList.innerHTML = renderLeadersSkeleton(7);
  }

  try {
    const params = new URLSearchParams({ category, top_k: "10" });
    const res = await fetch(`/api/leaders?${params.toString()}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    const list = Array.isArray(data.leaders) ? data.leaders : [];
    state.leadersCache[category] = list;
    if (state.leadersCategory === category) {
      renderLeaders(list);
    }
  } catch (err) {
    if (state.leadersCategory === category && el.leadersList) {
      el.leadersList.innerHTML = `<div class="scoreboard-empty">${escapeHtml(err.message)}</div>`;
    }
  } finally {
    state.leadersLoading = false;
  }
}

function syncLeadersCatPills() {
  if (!el.leadersCatsBar) return;
  el.leadersCatsBar.querySelectorAll(".leader-cat-pill").forEach((btn) => {
    const active = btn.getAttribute("data-category") === state.leadersCategory;
    btn.classList.toggle("active", active);
    btn.setAttribute("aria-selected", String(active));
  });
}

function renderLeaders(list = state.leadersCache[state.leadersCategory] || []) {
  if (!el.leadersList) return;
  if (!list.length) {
    el.leadersList.innerHTML = `<div class="scoreboard-empty">${escapeHtml(t("noLeaders"))}</div>`;
    return;
  }

  const watchLower = new Set(
    state.watchlistPlayers.map((p) => String(p || "").trim().toLowerCase()).filter(Boolean),
  );

  el.leadersList.innerHTML = list
    .map((item, idx) => {
      const rank = Number(item.rank ?? idx + 1);
      const name = String(item.player_name || "—");
      const team = String(item.team || "").toUpperCase();
      const teamLogo = item.team_logo || "";
      const headshot = item.headshot_url || teamLogo || "";
      const isHeadshot = Boolean(item.headshot_url);
      const displayVal = item.display_value ?? (item.stat_value !== undefined ? String(item.stat_value) : "—");
      const initials = name
        .split(/\s+/)
        .slice(0, 2)
        .map((w) => w[0] || "")
        .join("")
        .toUpperCase();
      const isWatched = watchLower.has(name.toLowerCase());

      return `
        <button
          type="button"
          class="leader-row ${isWatched ? "is-watchlist" : ""}"
          data-player-name="${escapeHtml(name)}"
          data-team-code="${escapeHtml(team)}"
          title="${escapeHtml(name)} (${escapeHtml(team)}) · ${escapeHtml(displayVal)}"
        >
          <span class="leader-rank mono">${rank}</span>
          <span class="leader-avatar-wrap">
            ${
              headshot
                ? `<img
                    class="leader-avatar ${isHeadshot ? "" : "is-logo-fallback"}"
                    src="${escapeHtml(headshot)}"
                    data-fallback-logo="${escapeHtml(teamLogo)}"
                    alt="${escapeHtml(name)}"
                    loading="lazy"
                  />`
                : ""
            }
            <span class="leader-monogram ${headshot ? "" : "visible"}">${escapeHtml(initials || team)}</span>
          </span>
          <span class="leader-info">
            <span class="leader-name-row">
              <span class="leader-name">${escapeHtml(name)}</span>
              ${isWatched ? '<span class="leader-watch-badge">★</span>' : ""}
            </span>
            <span class="leader-team-row">
              ${
                teamLogo
                  ? `<img class="leader-team-mini-logo" src="${escapeHtml(teamLogo)}" alt="${escapeHtml(team)}" loading="lazy" />`
                  : ""
              }
              <span class="leader-team-code mono">${escapeHtml(team)}</span>
            </span>
          </span>
          <span class="leader-stat-val mono">${escapeHtml(displayVal)}</span>
        </button>
      `;
    })
    .join("");
}

// ============================================================================
// Health, Profile, Voices, Language, Sync ESPN, Enhanced Connect AI Modal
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
        tts_voice: data.providers.tts_voice || state.providers.tts_voice || "",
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
    if (Array.isArray(data.watchlist_players)) {
      state.watchlistPlayers = data.watchlist_players;
      if (el.watchlistInput) el.watchlistInput.value = data.watchlist_players.join(", ");
    }
    if (data.briefing_tone && ["express", "radio", "analytic"].includes(data.briefing_tone)) {
      state.briefingTone = data.briefing_tone;
    }
    syncLanguageUi();
  } catch {
    el.activeModelText.textContent = "offline";
  }
}

async function loadProfile() {
  try {
    const res = await fetch("/api/profile");
    if (!res.ok) return;
    const data = await res.json();
    if (Array.isArray(data.favorite_teams)) {
      state.favoriteTeams = data.favorite_teams;
      if (el.favoritesInput) el.favoritesInput.value = data.favorite_teams.join(", ");
    }
    if (Array.isArray(data.watchlist_players)) {
      state.watchlistPlayers = data.watchlist_players;
      if (el.watchlistInput) el.watchlistInput.value = data.watchlist_players.join(", ");
    }
    if (data.briefing_tone && ["express", "radio", "analytic"].includes(data.briefing_tone)) {
      state.briefingTone = data.briefing_tone;
    }
    if (data.language === "es" || data.language === "en") {
      state.language = data.language;
    }
    syncLanguageUi();
  } catch {
    // Profile endpoint may be optional in older servers
  }
}

async function loadVoices() {
  try {
    const res = await fetch("/api/config/voices");
    if (res.ok) {
      const data = await res.json();
      if (Array.isArray(data.voices) && data.voices.length) {
        state.availableVoices = data.voices;
      }
    }
  } catch {
    // Keep curated fallback list
  }
  populateVoiceSelect();
}

function populateVoiceSelect() {
  if (!el.voiceSelect) return;
  const voices = state.availableVoices.length ? state.availableVoices : FALLBACK_VOICES;

  const groupLabels = {
    gemini: "Gemini TTS",
    edge: "Microsoft Neural ($0)",
    local: "Local",
    mock: "Demo / Mock",
  };

  const grouped = new Map();
  voices.forEach((v) => {
    const prov = String(v.provider || "edge").toLowerCase();
    if (!grouped.has(prov)) grouped.set(prov, []);
    grouped.get(prov).push(v);
  });

  const htmlParts = [];
  for (const [prov, items] of grouped.entries()) {
    const groupTitle = groupLabels[prov] || prov.toUpperCase();
    const opts = items
      .map((v) => {
        const val = `${v.provider}::${v.id}`;
        const badge = v.badge ? ` · ${v.badge}` : "";
        return `<option value="${escapeHtml(val)}">${escapeHtml(`${v.label || v.id}${badge}`)}</option>`;
      })
      .join("");
    htmlParts.push(`<optgroup label="${escapeHtml(groupTitle)}">${opts}</optgroup>`);
  }

  el.voiceSelect.innerHTML = htmlParts.join("");
  selectActiveVoiceOption();
}

function selectActiveVoiceOption() {
  if (!el.voiceSelect) return;
  const tts = String(state.providers.tts || "edge").toLowerCase();
  const voiceId = String(state.providers.tts_voice || "").trim();
  const exact = `${tts}::${voiceId}`;

  const options = Array.from(el.voiceSelect.options);
  if (voiceId && options.some((o) => o.value === exact)) {
    el.voiceSelect.value = exact;
    return;
  }
  const byProvider = options.find((o) => o.value.startsWith(`${tts}::`));
  if (byProvider) {
    el.voiceSelect.value = byProvider.value;
  } else if (options.length) {
    el.voiceSelect.value = options[0].value;
  }
}

function getShortVoiceLabel() {
  const tts = String(state.providers.tts || "edge").toLowerCase();
  const rawVoice = String(state.providers.tts_voice || "").trim();

  if (tts === "mock") return "Mock";
  if (tts === "local") return "Local";

  const matched = state.availableVoices.find(
    (v) => v.provider === tts && v.id === rawVoice,
  );
  if (matched && matched.label) {
    return matched.label
      .replace(/^Gemini\s*·\s*/i, "")
      .replace(/\s+Multilingual$/i, "")
      .replace(/\s+ES$/i, "")
      .trim();
  }

  if (rawVoice) {
    const neuralMatch = /^[a-z]{2}-[A-Z]{2}-([A-Za-z]+?)(?:Multilingual)?Neural$/i.exec(rawVoice);
    if (neuralMatch) return neuralMatch[1];
    return rawVoice;
  }

  return tts === "gemini" ? "Charon" : tts;
}

function updateActiveModelPill() {
  const llm = state.providers.llm || "mock";
  const model = state.providers.model || "";
  el.activeModelText.textContent = llm === "mock" ? "mock" : model || llm;
  if (el.activeVoiceText) {
    el.activeVoiceText.textContent = getShortVoiceLabel();
  }
}

function syncLanguageUi() {
  document.documentElement.lang = state.language;
  el.langEsBtn.classList.toggle("active", state.language === "es");
  el.langEnBtn.classList.toggle("active", state.language === "en");

  el.syncNbaLabel.textContent = t("syncBtn");
  el.openConnectLabel.textContent = t("connectBtn");
  el.openInspectorLabel.textContent = t("inspectorBtn");
  if (el.installPwaLabel) el.installPwaLabel.textContent = t("installAppBtn");
  if (el.programLabel) el.programLabel.textContent = t("programLabel");
  if (el.replayAudioLabel) el.replayAudioLabel.textContent = t("replayBtn");
  if (el.playbackSpeedBtn) {
    el.playbackSpeedBtn.title = `${t("speedTitle")}: ${formatPlaybackRateLabel(state.playbackRate)}`;
  }

  // Sidebar tabs & headers
  if (el.tabBtnGames) el.tabBtnGames.textContent = t("tabGames");
  if (el.tabBtnStandings) el.tabBtnStandings.textContent = t("tabStandings");
  if (el.tabBtnLeaders) el.tabBtnLeaders.textContent = t("tabLeaders");
  if (el.mobileNavVoiceLabel) el.mobileNavVoiceLabel.textContent = t("mobileNavVoice");
  if (el.mobileNavGamesLabel) el.mobileNavGamesLabel.textContent = t("tabGames");
  if (el.mobileNavStandingsLabel) el.mobileNavStandingsLabel.textContent = t("tabStandings");
  if (el.mobileNavLeadersLabel) el.mobileNavLeadersLabel.textContent = t("tabLeaders");
  el.scoreboardHeading.textContent = t("scoreboardHeading");
  el.scoreboardHint.textContent = t("scoreboardHint");
  if (el.filterAllBtn) el.filterAllBtn.textContent = t("filterAll");
  if (el.filterFavBtn) el.filterFavBtn.textContent = t("filterFavs");
  if (el.upcomingHeading) el.upcomingHeading.textContent = t("upcomingHeading");
  if (el.confEastBtn) el.confEastBtn.textContent = t("confEast");
  if (el.confWestBtn) el.confWestBtn.textContent = t("confWest");
  if (el.standingsHint) el.standingsHint.textContent = t("standingsHint");
  if (el.leadersHint) el.leadersHint.textContent = t("leadersHint");

  // Modal labels
  if (el.lblVoice) el.lblVoice.textContent = t("lblVoice");
  if (el.lblTone) el.lblTone.textContent = t("lblTone");
  if (el.lblFavorites) el.lblFavorites.textContent = t("lblFavorites");
  if (el.lblWatchlist) el.lblWatchlist.textContent = t("lblWatchlist");

  el.fetchModelsLabel.textContent = t("fetchModelsBtn");
  el.fetchOllamaLabel.textContent = t("detectOllamaBtn");

  updateGreeting();
  updateActiveModelPill();
  syncFocusModeUi();
  setOrbState(state.orbState);
  syncToneUi();
  renderChapterPills();
  if (state.currentTrace) {
    state.followupChips = buildFollowupChipsFromTrace(state.currentTrace);
  }
  renderSubtitles();
  renderTopicPills();
  renderDatePills();
  renderScoreboard();
  renderLiveAutoRefreshPill();
  renderUpcomingGames();
  if (state.standingsData) renderStandings();
  if (state.leadersCache[state.leadersCategory]) renderLeaders();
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
  const saved = await persistUserProfile({ language: nextLang });
  if (!saved) {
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

    // Invalidate standings & leaders caches so fresh ESPN data renders cleanly
    state.standingsData = null;
    state.leadersCache = {};

    const tasks = [
      loadSlate(null),
      fetch(
        `/api/briefing?language=${encodeURIComponent(state.language)}&tone=${encodeURIComponent(state.briefingTone)}&with_audio=false&refresh=true`,
      ),
    ];
    if (state.activeSidebarTab === "standings") tasks.push(loadStandings(true));
    if (state.activeSidebarTab === "leaders") tasks.push(loadLeaders(state.leadersCategory, true));

    await Promise.allSettled(tasks);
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

// --- Enhanced Connect AI & Personalization Modal ---

function openConnectModal() {
  const initialProvider =
    state.providers.llm && PROVIDER_META[state.providers.llm] ? state.providers.llm : "gemini";
  el.providerSelect.value = initialProvider;
  el.providerApiKey.value = "";
  el.customModelInput.value = "";
  el.favoritesInput.value = state.favoriteTeams.join(", ");
  if (el.watchlistInput) {
    el.watchlistInput.value = state.watchlistPlayers.join(", ");
  }
  syncToneUi();
  populateVoiceSelect();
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
  const ollamaUrl = el.ollamaUrlInput.value.trim();

  // Extract selected voice provider + voice id ("provider::id")
  const rawVoiceVal = (el.voiceSelect?.value || "edge::en-US-AndrewMultilingualNeural").trim();
  let ttsProvider = state.providers.tts || "edge";
  let ttsVoice = state.providers.tts_voice || "";
  if (rawVoiceVal.includes("::")) {
    const sep = rawVoiceVal.indexOf("::");
    ttsProvider = rawVoiceVal.slice(0, sep) || "edge";
    ttsVoice = rawVoiceVal.slice(sep + 2) || "";
  } else if (rawVoiceVal) {
    ttsProvider = rawVoiceVal;
  }

  const nextTone = el.toneSelect?.value && ["express", "radio", "analytic"].includes(el.toneSelect.value)
    ? el.toneSelect.value
    : state.briefingTone;

  const parsedFavs = el.favoritesInput.value
    .split(/[\s,;]+/)
    .map((x) => x.trim().toUpperCase())
    .filter((x) => /^[A-Z]{2,4}$/.test(x));
  const favs = parsedFavs.length ? Array.from(new Set(parsedFavs)) : state.favoriteTeams;

  const parsedWatchlist = (el.watchlistInput?.value || "")
    .split(/[,;\n]+/)
    .map((x) => x.trim())
    .filter(Boolean);
  const watchlist = Array.from(new Set(parsedWatchlist));

  el.saveConnectBtn.disabled = true;

  try {
    const providerPayload = {
      llm_provider: provider,
      tts_provider: ttsProvider,
      persist_env: true,
    };
    if (ttsVoice && ttsProvider !== "mock" && ttsProvider !== "local") {
      providerPayload.tts_voice = ttsVoice;
    }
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

    const [provRes, profRes] = await Promise.all([
      fetch("/api/config/provider", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(providerPayload),
      }),
      fetch("/api/profile", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          favorite_teams: favs,
          watchlist_players: watchlist,
          briefing_tone: nextTone,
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
      state.providers = {
        ...state.providers,
        ...provData.providers,
      };
      if (!state.providers.tts_voice && ttsVoice) {
        state.providers.tts_voice = ttsVoice;
      }
      updateActiveModelPill();
    }

    if (profRes.ok) {
      const profData = await profRes.json();
      if (Array.isArray(profData.favorite_teams)) state.favoriteTeams = profData.favorite_teams;
      if (Array.isArray(profData.watchlist_players)) state.watchlistPlayers = profData.watchlist_players;
      if (profData.briefing_tone) state.briefingTone = profData.briefing_tone;
    } else {
      state.favoriteTeams = favs;
      state.watchlistPlayers = watchlist;
      state.briefingTone = nextTone;
    }

    closeConnectModal();
    syncToneUi();
    renderScoreboard();
    if (state.standingsData) renderStandings();
    if (state.leadersCache[state.leadersCategory]) renderLeaders();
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

  // Focus Mode Toggle
  if (el.focusModeBtn) {
    el.focusModeBtn.addEventListener("click", () => toggleFocusMode());
  }

  // Live Auto-Refresh Pill (pause / resume 60s countdown)
  if (el.liveAutorefreshBtn) {
    el.liveAutorefreshBtn.addEventListener("click", toggleLiveAutoRefresh);
  }

  // Dynamic Follow-Up Entity Chips -> trigger follow-up voice turn immediately
  if (el.followupChipsRow) {
    el.followupChipsRow.addEventListener("click", (e) => {
      const chip = e.target.closest(".followup-chip");
      if (!chip) return;
      const prompt = chip.getAttribute("data-prompt");
      if (prompt) {
        unlockAudioPlayback();
        sendSpokenTextTurn(prompt);
      }
    });
  }

  // Installable PWA Button
  if (el.installPwaBtn) {
    el.installPwaBtn.addEventListener("click", async () => {
      const deferred = state.deferredInstallPrompt;
      if (!deferred) return;
      try {
        deferred.prompt();
        const choice = await deferred.userChoice;
        if (choice && choice.outcome === "accepted") {
          el.installPwaBtn.classList.add("hidden");
        }
      } catch {
        // ignore prompt cancellation
      } finally {
        state.deferredInstallPrompt = null;
      }
    });
  }

  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    state.deferredInstallPrompt = e;
    if (el.installPwaBtn) {
      el.installPwaBtn.classList.remove("hidden");
    }
  });

  window.addEventListener("appinstalled", () => {
    state.deferredInstallPrompt = null;
    if (el.installPwaBtn) {
      el.installPwaBtn.classList.add("hidden");
    }
    showToast(t("installAppSuccess"), "success");
  });

  // Interactive 4-Chapter Morning Program + Tone Switcher + Playback Speed
  if (el.toneSegmented) {
    el.toneSegmented.addEventListener("click", (e) => {
      const btn = e.target.closest(".tone-pill");
      if (!btn) return;
      const nextTone = btn.getAttribute("data-tone");
      if (nextTone) handleToneChange(nextTone);
    });
  }

  if (el.playbackSpeedBtn) {
    el.playbackSpeedBtn.addEventListener("click", cyclePlaybackRate);
  }

  if (el.replayAudioBtn) {
    el.replayAudioBtn.addEventListener("click", handleReplayLastAudio);
  }

  if (el.chapterPills) {
    el.chapterPills.addEventListener("click", (e) => {
      const btn = e.target.closest(".chapter-pill");
      if (!btn) return;
      const cid = btn.getAttribute("data-chapter");
      if (cid) handleChapterClick(cid);
    });
  }

  // Games Favorites Micro-Filter (Todos | ★ Favoritos)
  if (el.favFilterToggle) {
    el.favFilterToggle.addEventListener("click", (e) => {
      const btn = e.target.closest(".fav-filter-btn");
      if (!btn) return;
      const nextFilter = btn.getAttribute("data-filter");
      if (nextFilter !== "all" && nextFilter !== "favorites") return;
      state.gamesFilter = nextFilter;
      if (el.filterAllBtn) el.filterAllBtn.classList.toggle("active", nextFilter === "all");
      if (el.filterFavBtn) el.filterFavBtn.classList.toggle("active", nextFilter === "favorites");
      renderScoreboard();
    });
  }

  // Clicking the active team tint pill gently resets it
  if (el.teamTintPill) {
    el.teamTintPill.addEventListener("click", clearAmbientTeamTint);
  }

  // Right Sidebar 3-Tab Segmented Control (Partidos | Clasificación | Líderes)
  el.sidebarTabs.forEach((btn) => {
    btn.addEventListener("click", () => {
      const tab = btn.dataset.sidebarTab;
      if (tab) switchSidebarTab(tab);
    });
  });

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

  // Right Sidebar Game Card -> highlight card, set Ambient Team Tint & ask voice agent aloud
  el.scoreboardGrid.addEventListener("click", (e) => {
    const card = e.target.closest(".game-card");
    if (!card) return;
    const gameKey = card.getAttribute("data-game-key") || "";
    const away = card.getAttribute("data-away") || "";
    const home = card.getAttribute("data-home") || "";
    const awayCode = card.getAttribute("data-away-code") || "";
    const homeCode = card.getAttribute("data-home-code") || "";
    const winnerCode = card.getAttribute("data-winner-code") || "";
    const matchup = card.getAttribute("data-matchup") || `${away} vs ${home}`;
    const statusKind = card.getAttribute("data-status-kind") || "final";
    unlockAudioPlayback();

    if (gameKey) setActiveGameKey(gameKey);

    const preferredTeam = pickPreferredTeamForMatchup(awayCode, homeCode);
    setAmbientTeamTint(
      state.favoriteTeams.includes(preferredTeam) ? preferredTeam : winnerCode || preferredTeam,
    );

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
    returnToVoiceOnMobile();
  });

  // Upcoming Games Subsection -> set Ambient Team Tint & ask for matchup preview
  if (el.upcomingList) {
    el.upcomingList.addEventListener(
      "error",
      (e) => {
        const target = e.target;
        if (target && target.tagName === "IMG") target.style.display = "none";
      },
      true,
    );

    el.upcomingList.addEventListener("click", (e) => {
      const card = e.target.closest(".upcoming-card");
      if (!card) return;
      const away = card.getAttribute("data-away") || "";
      const home = card.getAttribute("data-home") || "";
      const awayCode = card.getAttribute("data-away-code") || "";
      const homeCode = card.getAttribute("data-home-code") || "";
      const matchup = card.getAttribute("data-matchup") || `${away} @ ${home}`;
      unlockAudioPlayback();
      setAmbientTeamTint(pickPreferredTeamForMatchup(awayCode, homeCode));

      const q =
        state.language === "es"
          ? `Hazme una previa rápida del próximo partido ${matchup} entre ${away} y ${home}.`
          : `Give me a quick matchup preview for the upcoming ${matchup} game between ${away} and ${home}.`;
      sendSpokenTextTurn(q);
      returnToVoiceOnMobile();
    });
  }

  // Standings Tab: Este | Oeste conference toggle
  if (el.standingsConfToggle) {
    el.standingsConfToggle.addEventListener("click", (e) => {
      const btn = e.target.closest(".conf-btn");
      if (!btn) return;
      const conf = btn.getAttribute("data-conf");
      if (conf !== "east" && conf !== "west") return;
      state.standingsConf = conf;
      el.confEastBtn.classList.toggle("active", conf === "east");
      el.confWestBtn.classList.toggle("active", conf === "west");
      renderStandings();
    });
  }

  // Standings Tab: logo error fallback + click team for spoken analytics breakdown
  if (el.standingsList) {
    el.standingsList.addEventListener(
      "error",
      (e) => {
        const target = e.target;
        if (!target || target.tagName !== "IMG" || !target.classList.contains("standing-logo")) return;
        target.style.display = "none";
        const monogram = target.nextElementSibling;
        if (monogram && monogram.classList.contains("standing-monogram")) {
          monogram.classList.add("visible");
        }
      },
      true,
    );

    el.standingsList.addEventListener("click", (e) => {
      const row = e.target.closest(".standing-row");
      if (!row) return;
      const code = row.getAttribute("data-team-code") || "";
      const name = row.getAttribute("data-team-name") || code;
      unlockAudioPlayback();
      setAmbientTeamTint(code);

      const q =
        state.language === "es"
          ? `Dame un análisis rápido de la temporada de ${name} (${code}): balance, Net Rating, racha y perfil ofensivo y defensivo.`
          : `Give me a quick season analytics breakdown for ${name} (${code}): record, Net Rating, streak, and offensive/defensive profile.`;
      sendSpokenTextTurn(q);
      returnToVoiceOnMobile();
    });
  }

  // Leaders Tab: Category pills (PTS | REB | AST | 3PM | BLK)
  if (el.leadersCatsBar) {
    el.leadersCatsBar.addEventListener("click", (e) => {
      const pill = e.target.closest(".leader-cat-pill");
      if (!pill) return;
      const cat = pill.getAttribute("data-category");
      if (cat) loadLeaders(cat);
    });
  }

  // Leaders Tab: Headshot -> Team Logo -> Monogram fallback + click player for spoken form breakdown
  if (el.leadersList) {
    el.leadersList.addEventListener(
      "error",
      (e) => {
        const target = e.target;
        if (!target || target.tagName !== "IMG") return;

        if (target.classList.contains("leader-avatar")) {
          const fallbackLogo = target.getAttribute("data-fallback-logo") || "";
          if (fallbackLogo && !target.dataset.triedFallback && target.src !== fallbackLogo) {
            target.dataset.triedFallback = "1";
            target.classList.add("is-logo-fallback");
            target.src = fallbackLogo;
            return;
          }
          target.style.display = "none";
          const monogram = target.nextElementSibling;
          if (monogram && monogram.classList.contains("leader-monogram")) {
            monogram.classList.add("visible");
          }
        } else if (target.classList.contains("leader-team-mini-logo")) {
          target.style.display = "none";
        }
      },
      true,
    );

    el.leadersList.addEventListener("click", (e) => {
      const row = e.target.closest(".leader-row");
      if (!row) return;
      const playerName = row.getAttribute("data-player-name") || "";
      const teamCode = row.getAttribute("data-team-code") || "";
      if (!playerName) return;
      unlockAudioPlayback();
      if (teamCode) setAmbientTeamTint(teamCode);

      const catLabel = LEADER_CATEGORY_NAMES[state.leadersCategory]?.[state.language] || state.leadersCategory;
      const q =
        state.language === "es"
          ? `¿Cómo está jugando ${playerName} esta temporada y cuál ha sido su estado de forma reciente, especialmente en ${catLabel}?`
          : `How is ${playerName} playing this season and what is their recent form, especially in ${catLabel}?`;
      sendSpokenTextTurn(q);
      returnToVoiceOnMobile();
    });
  }

  // Mobile PWA Bottom Dock (<= 860px)
  if (el.mobileBottomNav) {
    el.mobileBottomNav.addEventListener("click", (e) => {
      const btn = e.target.closest(".mobile-nav-btn");
      if (!btn) return;
      const view = btn.dataset.mobileView;
      if (view) setMobileView(view);
    });
  }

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

  // Keyboard shortcuts: Space (toggle voice call / pause playback), F (Focus Mode) & Escape (exit overlays / Focus Mode / barge-in)
  window.addEventListener("keydown", (e) => {
    const modalOpen = !el.connectModal.classList.contains("hidden");
    const drawerOpen = el.inspectorDrawer.classList.contains("open");
    const target = e.target;
    const isInputFocused = Boolean(
      target &&
      typeof target.closest === "function" &&
      target.closest("input, textarea, select, [contenteditable='true']"),
    );

    if (e.key === "Escape") {
      if (modalOpen) {
        closeConnectModal();
      } else if (drawerOpen) {
        closeInspectorDrawer();
      } else if (state.focusMode) {
        toggleFocusMode(false);
      } else if (state.isAudioPlaying || state.briefingPlaying || state.isStreamingTurn) {
        triggerBargeIn({ notifyServer: true, resumeListening: false });
      } else if (state.callActive || state.isRecognizing || state.isRecordingAudio) {
        stopCallMode();
      }
      return;
    }

    if ((e.key === "f" || e.key === "F") && !e.ctrlKey && !e.metaKey && !e.altKey) {
      if (modalOpen || drawerOpen || isInputFocused) return;
      e.preventDefault();
      toggleFocusMode();
      return;
    }

    if (e.code === "Space" || e.key === " ") {
      if (modalOpen || drawerOpen || e.ctrlKey || e.metaKey || e.altKey) return;
      if (isInputFocused) {
        return;
      }

      e.preventDefault();

      // Toggle pause/resume on active briefing playback
      if (state.briefingPlaying) {
        if (state.player.paused) {
          state.briefingPaused = false;
          state.player.playbackRate = state.playbackRate;
          state.player.play().catch(() => {});
          setOrbState("briefing");
        } else {
          state.briefingPaused = true;
          state.player.pause();
          setOrbState("idle", t("paused"));
        }
        return;
      }

      // Toggle pause/resume on active agent speech
      if (state.isAudioPlaying) {
        if (state.player.paused) {
          state.speechPaused = false;
          state.player.playbackRate = state.playbackRate;
          state.player.play().catch(() => {});
          setOrbState("speaking");
        } else {
          state.speechPaused = true;
          state.player.pause();
          setOrbState("idle", t("paused"));
        }
        return;
      }

      // Otherwise toggle voice call / listening
      handleCallButtonClick();
    }
  });
}

// ============================================================================
// Bootstrap
// ============================================================================

async function init() {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
  loadSavedPlaybackRate();
  bindEvents();
  syncLanguageUi();
  await Promise.allSettled([loadHealth(), loadProfile(), loadVoices()]);
  updateActiveModelPill();
  updateGreeting();
  connectWebSocket();
  await Promise.allSettled([loadSlate(), loadTraces(), loadEvals()]);
}

init();
