"""All settings in one place. Secrets come from environment variables or .env, never from code."""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Short names for the two free models we use
GROQ_GPT_OSS = "groq:openai/gpt-oss-120b"
GEMINI_FLASH_LITE = "gemini:gemini-3.5-flash-lite"
GROQ_GPT_OSS_SMALL = "groq:openai/gpt-oss-20b"
GROQ_QWEN = "groq:qwen/qwen3.8-27b"


class Settings(BaseSettings):
    """Typed settings. A field called groq_api_key is filled from GROQ_API_KEY."""

    # extra="ignore": unknown variables in .env do not crash the app
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # SecretStr prints as ******, so a key cannot leak through a log or an error message
    groq_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    database_url: SecretStr | None = None
    langfuse_public_key: SecretStr | None = None
    langfuse_secret_key: SecretStr | None = None
    langfuse_host: str | None = None

    # Which model each agent uses, written as "provider:model".
    # Writer and Fact-Checker use different model families, so the checker
    # does not share the writer's blind spots.
    model_job_analyst: str = GEMINI_FLASH_LITE
    model_cv_parser: str = GEMINI_FLASH_LITE
    model_interviewer: str = GEMINI_FLASH_LITE
    model_writer: str = GROQ_GPT_OSS
    model_fact_checker: str = GEMINI_FLASH_LITE

    # Used only by the evaluation (evals/)
    model_single_agent: str = GROQ_GPT_OSS   # baseline: same model as the Writer, for a fair test
    model_candidate: str = GROQ_GPT_OSS_SMALL
    model_judge: str = GROQ_QWEN             # a third model family, independent of writer and checker

    # Used if the main model fails, e.g. its daily free quota is used up
    model_writer_fallback: str | None = GEMINI_FLASH_LITE

    # Reliability limits for every LLM call
    llm_timeout_seconds: float = 60.0
    llm_max_attempts: int = 4          # first try + 3 retries
    llm_retry_max_wait: float = 30.0   # free tiers limit per minute, so waiting helps
    llm_temperature: float = 0.2       # low = consistent and less inventive

    # Loop limits required by the brief
    max_interview_questions: int = 12
    max_fact_check_retries: int = 2

    # Input limits. A normal CV is well under 1 MB; the extra room covers design-heavy ones.
    max_file_bytes: int = 5 * 1024 * 1024
    max_docx_unzipped_bytes: int = 25 * 1024 * 1024   # a DOCX is a zip: blocks "zip bombs"
    max_cv_pages: int = 8              # long CVs are condensed, but not whole books
    min_cv_chars: int = 100            # less than this usually means a scanned image
    max_cv_chars: int = 30_000         # keeps token use inside the free quotas
    min_jd_chars: int = 100
    max_jd_chars: int = 15_000
    max_answer_chars: int = 2_000

    # API protection
    rate_limit_per_minute: int = 30    # write requests per client IP

    def model_for(self, agent: str) -> str:
        """Return the "provider:model" string configured for an agent."""
        return getattr(self, f"model_{agent}")

    def fallback_for(self, agent: str) -> str | None:
        return getattr(self, f"model_{agent}_fallback", None)


@lru_cache
def get_settings() -> Settings:
    """Read .env once, then reuse the same object everywhere."""
    return Settings()
