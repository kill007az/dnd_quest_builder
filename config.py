"""
Global configuration loaded from environment via pydantic-settings.

This project routes all LLM calls through the llm_gatewayV2 FastAPI service.
Provider API keys (GEMINI_API_KEY, GROQ_API_KEY, etc.) live in the gateway's
own .env, not here — we just need to know where the gateway is listening.
"""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # V2 gateway location
    llm_gateway_v2_url: str = Field(
        "http://localhost:8100",
        validation_alias="LLM_GATEWAY_V2_URL",
    )
    llm_gateway_v2_path: str | None = Field(
        None,
        validation_alias="LLM_GATEWAY_V2_PATH",
        description="Override the SDK path; default resolves to material/llm_gatewayV2",
    )

    # Defaults applied to every gateway call (None = let gateway pick / failover)
    default_provider: str | None = Field(None, validation_alias="DEFAULT_PROVIDER")
    default_model: str | None = Field(None, validation_alias="DEFAULT_MODEL")
    default_reasoning: str | None = Field("medium", validation_alias="DEFAULT_REASONING")

    # Token budget
    max_tokens: int = Field(8192, validation_alias="MAX_TOKENS")

    # Storage
    memory_dir: str = Field("./campaigns", validation_alias="MEMORY_DIR")

    # Observability
    log_level: str = Field("INFO", validation_alias="LOG_LEVEL")

    # ReACT loop
    react_max_steps: int = Field(15, validation_alias="REACT_MAX_STEPS")


settings = Settings()
