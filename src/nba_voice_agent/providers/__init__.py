"""Voice & LLM provider abstractions (VAD, STT, TTS, LLM)."""

from nba_voice_agent.providers.llm import (
    GEMINI_OPENAI_BASE_URL,
    GROQ_OPENAI_BASE_URL,
    LLMPlanResult,
    LLMProvider,
    MockLLMProvider,
    OpenAICompatLLMProvider,
    PlannedToolCall,
    create_llm_provider,
)
from nba_voice_agent.providers.stt import (
    DEFAULT_ROSTER_NAMES,
    FasterWhisperSTTProvider,
    GroqWhisperSTTProvider,
    MockSTTProvider,
    STTProvider,
    STTResult,
    build_roster_biasing_prompt,
    create_stt_provider,
)
from nba_voice_agent.providers.tts import (
    EdgeTTSProvider,
    LocalTTSProvider,
    MockTTSProvider,
    TTSChunk,
    TTSProvider,
    build_minimal_wav,
    create_tts_provider,
)
from nba_voice_agent.providers.vad import (
    VADConfig,
    VADEvent,
    VoiceActivityDetector,
    generate_pcm_tone,
    pcm16_to_wav,
)

__all__ = [
    "DEFAULT_ROSTER_NAMES",
    "EdgeTTSProvider",
    "FasterWhisperSTTProvider",
    "GEMINI_OPENAI_BASE_URL",
    "GROQ_OPENAI_BASE_URL",
    "GroqWhisperSTTProvider",
    "LLMPlanResult",
    "LLMProvider",
    "LocalTTSProvider",
    "MockLLMProvider",
    "MockSTTProvider",
    "MockTTSProvider",
    "OpenAICompatLLMProvider",
    "PlannedToolCall",
    "STTProvider",
    "STTResult",
    "TTSChunk",
    "TTSProvider",
    "VADConfig",
    "VADEvent",
    "VoiceActivityDetector",
    "build_minimal_wav",
    "build_roster_biasing_prompt",
    "create_llm_provider",
    "create_stt_provider",
    "create_tts_provider",
    "generate_pcm_tone",
    "pcm16_to_wav",
]
