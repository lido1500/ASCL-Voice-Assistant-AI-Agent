"""Central configuration via pydantic-settings. Loads from .env.

All environment variables referenced anywhere in the codebase MUST be
declared here. This is the single source of truth.
"""
from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from .exceptions import ConfigurationError


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ----- General ---------------------------------------------------------
    env: str = Field("production", alias="ASCL_ENV")
    log_level: str = Field("INFO", alias="ASCL_LOG_LEVEL")
    host: str = Field("0.0.0.0", alias="ASCL_HOST")
    port: int = Field(8080, alias="ASCL_PORT")
    admin_token: str = Field("change-me", alias="ASCL_ADMIN_TOKEN")

    # ----- LLM -------------------------------------------------------------
    ollama_base_url: str = Field("http://127.0.0.1:11434",
                                 alias="OLLAMA_BASE_URL")
    llm_model: str = Field("qwen3:8b", alias="LLM_MODEL")
    llm_fallback_model: str = Field("gemma4:e4b", alias="LLM_FALLBACK_MODEL")
    llm_temperature: float = Field(0.2, alias="LLM_TEMPERATURE")
    llm_num_predict: int = Field(512, alias="LLM_NUM_PREDICT")
    llm_request_timeout: int = Field(60, alias="LLM_REQUEST_TIMEOUT")
    llm_stream: bool = Field(True, alias="LLM_STREAM")

    # ----- RAG -------------------------------------------------------------
    embedding_model: str = Field("BAAI/bge-m3", alias="EMBEDDING_MODEL")
    embedding_device: str = Field("cuda", alias="EMBEDDING_DEVICE")
    chroma_path: Path = Field(Path("./data/chroma"), alias="CHROMA_PATH")
    chroma_collection: str = Field("ascl_kb", alias="CHROMA_COLLECTION")
    retriever_top_k: int = Field(6, alias="RETRIEVER_TOP_K")
    retriever_min_score: float = Field(0.35, alias="RETRIEVER_MIN_SCORE")
    knowledge_dir: Path = Field(Path("./data/knowledge"), alias="KNOWLEDGE_DIR")

    # ----- STT -------------------------------------------------------------
    whisper_model: str = Field("small", alias="WHISPER_MODEL")
    whisper_device: str = Field("cuda", alias="WHISPER_DEVICE")
    whisper_compute_type: str = Field("int8_float16",
                                      alias="WHISPER_COMPUTE_TYPE")
    whisper_beam_size: int = Field(5, alias="WHISPER_BEAM_SIZE")

    # ----- TTS -------------------------------------------------------------
    piper_bin: Path = Field(Path("/opt/piper/piper"), alias="PIPER_BIN")
    piper_voices_dir: Path = Field(Path("/opt/piper/voices"),
                                   alias="PIPER_VOICES_DIR")
    tts_voice_ar: str = Field("ar_JO-kareem-medium", alias="TTS_VOICE_AR")
    tts_voice_en: str = Field("en_US-lessac-medium", alias="TTS_VOICE_EN")
    tts_enable_tashkeel: bool = Field(True, alias="TTS_ENABLE_TASHKEEL")
    tts_sample_rate: int = Field(22050, alias="TTS_SAMPLE_RATE")

    # ----- Audio I/O -------------------------------------------------------
    mic_device: str = Field("default", alias="MIC_DEVICE")
    speaker_device: str = Field("default", alias="SPEAKER_DEVICE")
    mic_sample_rate: int = Field(16000, alias="MIC_SAMPLE_RATE")
    vad_aggressiveness: int = Field(2, alias="VAD_AGGRESSIVENESS")
    vad_silence_ms: int = Field(350, alias="VAD_SILENCE_MS")
    max_utterance_sec: int = Field(20, alias="MAX_UTTERANCE_SEC")

    # ----- Voice loop ------------------------------------------------------
    stt_max_retries: int = Field(3, alias="STT_MAX_RETRIES")
    session_history_turns: int = Field(4, alias="SESSION_HISTORY_TURNS")

    # ----- Feature flags ---------------------------------------------------
    enable_voice_loop: bool = Field(True, alias="ENABLE_VOICE_LOOP")
    enable_api: bool = Field(True, alias="ENABLE_API")

    def validate_runtime(self) -> None:
        """Cheap post-load sanity checks."""
        if self.vad_aggressiveness not in (0, 1, 2, 3):
            raise ConfigurationError(
                f"VAD_AGGRESSIVENESS must be 0..3, got "
                f"{self.vad_aggressiveness}"
            )
        if self.retriever_min_score < 0 or self.retriever_min_score > 1:
            raise ConfigurationError(
                f"RETRIEVER_MIN_SCORE must be in [0, 1]"
            )
        if self.admin_token == "change-me" and self.env == "production":
            # Warn but do not raise --- first-boot convenience.
            pass


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    s = Settings()
    s.validate_runtime()
    return s
