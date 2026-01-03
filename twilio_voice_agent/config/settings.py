"""
Central configuration management for Twilio Voice Agent.
Follows the pattern from voice_engine_MVP config.py with Twilio extensions.
"""

import os
from dataclasses import dataclass, field
from typing import Optional, List
from functools import lru_cache

from dotenv import load_dotenv


@dataclass
class TwilioConfig:
    """Twilio-specific configuration."""
    account_sid: str
    auth_token: str
    phone_numbers: List[str]
    webhook_base_url: str
    
    def __post_init__(self):
        if not self.account_sid.startswith("AC"):
            raise ValueError("Invalid Twilio Account SID format")
        if not self.phone_numbers:
            raise ValueError("At least one Twilio phone number is required")


@dataclass
class LLMConfig:
    """LLM configuration with multi-provider fallback support."""
    openai_api_key: Optional[str] = None
    openai_model: str = "gpt-4o-mini"
    gemini_api_key: Optional[str] = None
    gemini_model: str = "gemini-1.5-flash"
    groq_api_key: Optional[str] = None
    groq_model: str = "llama-3.1-70b-versatile"
    ollama_enabled: bool = False
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.1"
    max_tokens: int = 500
    temperature: float = 0.7
    max_retries: int = 3
    
    def get_available_providers(self) -> List[str]:
        """Returns list of available LLM providers in priority order."""
        providers = []
        if self.openai_api_key:
            providers.append("openai")
        if self.gemini_api_key:
            providers.append("gemini")
        if self.groq_api_key:
            providers.append("groq")
        if self.ollama_enabled:
            providers.append("ollama")
        return providers


@dataclass
class TTSConfig:
    """Text-to-Speech configuration for Cartesia."""
    cartesia_api_key: str
    cartesia_voice_id: str = "a0e99841-438c-4a64-b679-ae501e7d6091"  # Default voice
    sample_rate: int = 8000  # 8kHz for Twilio
    output_format: str = "raw_mulaw"


@dataclass
class STTConfig:
    """Speech-to-Text configuration for Deepgram."""
    deepgram_api_key: str
    model: str = "nova-2"
    language: str = "en-US"
    sample_rate: int = 8000  # Twilio audio
    encoding: str = "mulaw"
    channels: int = 1


@dataclass 
class MemoryConfig:
    """Memory and context configuration."""
    database_path: str = "./data/contacts.db"
    max_history_calls: int = 10
    context_retrieval_timeout: float = 0.1  # 100ms target


@dataclass
class DialerConfig:
    """Dialer configuration for campaigns."""
    max_concurrent_calls: int = 5
    callable_hours_start: int = 9
    callable_hours_end: int = 18
    retry_delays: List[int] = field(default_factory=lambda: [3600, 86400, 172800])  # 1h, 1d, 2d


@dataclass
class AppConfig:
    """Main application configuration."""
    twilio: TwilioConfig
    llm: LLMConfig
    tts: TTSConfig
    stt: STTConfig
    memory: MemoryConfig
    dialer: DialerConfig
    debug_mode: bool = False
    log_level: str = "INFO"
    
    def validate(self) -> bool:
        """Validates the configuration."""
        if not self.llm.get_available_providers():
            raise ValueError("At least one LLM provider must be configured")
        return True


# Global config instance
_config: Optional[AppConfig] = None


def load_config(env_file: Optional[str] = None) -> AppConfig:
    """
    Loads and validates all configuration from environment.
    
    Parameters:
        env_file: Optional path to .env file
        
    Returns:
        AppConfig instance with all settings
    """
    if env_file:
        load_dotenv(env_file)
    else:
        load_dotenv()
    
    # Parse phone numbers (comma-separated)
    phone_numbers_str = os.getenv("TWILIO_PHONE_NUMBER", "")
    phone_numbers = [p.strip() for p in phone_numbers_str.split(",") if p.strip()]
    
    twilio_config = TwilioConfig(
        account_sid=os.getenv("TWILIO_ACCOUNT_SID", ""),
        auth_token=os.getenv("TWILIO_AUTH_TOKEN", ""),
        phone_numbers=phone_numbers,
        webhook_base_url=os.getenv("WEBHOOK_BASE_URL", ""),
    )
    
    llm_config = LLMConfig(
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        gemini_api_key=os.getenv("GEMINI_API_KEY"),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-1.5-flash"),
        groq_api_key=os.getenv("GROQ_API_KEY"),
        groq_model=os.getenv("GROQ_MODEL", "llama-3.1-70b-versatile"),
        ollama_enabled=os.getenv("OLLAMA_ENABLED", "false").lower() == "true",
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        ollama_model=os.getenv("OLLAMA_MODEL", "llama3.1"),
        max_tokens=int(os.getenv("LLM_MAX_TOKENS", "500")),
        temperature=float(os.getenv("LLM_TEMPERATURE", "0.7")),
    )
    
    tts_config = TTSConfig(
        cartesia_api_key=os.getenv("CARTESIA_API_KEY", ""),
        cartesia_voice_id=os.getenv("CARTESIA_VOICE_ID", "a0e99841-438c-4a64-b679-ae501e7d6091"),
        sample_rate=8000,
    )
    
    stt_config = STTConfig(
        deepgram_api_key=os.getenv("DEEPGRAM_API_KEY", ""),
        model=os.getenv("DEEPGRAM_MODEL", "nova-2"),
        language=os.getenv("DEEPGRAM_LANGUAGE", "en-US"),
    )
    
    memory_config = MemoryConfig(
        database_path=os.getenv("DATABASE_PATH", "./data/contacts.db"),
    )
    
    dialer_config = DialerConfig(
        max_concurrent_calls=int(os.getenv("MAX_CONCURRENT_CALLS", "5")),
        callable_hours_start=int(os.getenv("CALLABLE_HOURS_START", "9")),
        callable_hours_end=int(os.getenv("CALLABLE_HOURS_END", "18")),
    )
    
    config = AppConfig(
        twilio=twilio_config,
        llm=llm_config,
        tts=tts_config,
        stt=stt_config,
        memory=memory_config,
        dialer=dialer_config,
        debug_mode=os.getenv("DEBUG", "false").lower() == "true",
        log_level=os.getenv("LOG_LEVEL", "INFO"),
    )
    
    global _config
    _config = config
    
    return config


@lru_cache(maxsize=1)
def get_config() -> AppConfig:
    """
    Returns current configuration instance (singleton pattern).
    
    Returns:
        AppConfig singleton
    """
    global _config
    if _config is None:
        _config = load_config()
    return _config


def reset_config():
    """Resets the configuration (useful for testing)."""
    global _config
    _config = None
    get_config.cache_clear()
