from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "CV Management API"
    app_debug: bool = False
    data_dir: Path = BACKEND_ROOT / "data"
    ocr_dpi: int = 150

    model_config = SettingsConfigDict(
        env_file=BACKEND_ROOT / ".env",
        extra="ignore",
    )
    
    layout_enabled: bool = True
    layout_model_path: Path = BACKEND_ROOT.parent / "models" / "smartresume-yolov10.onnx"
    layout_confidence: float = 0.50
    layout_target_size: int = 640
    layout_min_text_density: float = 0.075

    extraction_task_mode: Literal["document"] = "document"
    extraction_task_max_characters: int = 5000
    extraction_task_overlap_lines: int = 2

    database_url: str
    migration_database_url: str | None = None
    extraction_model_provider: Literal["vllm", "gemini", "groq", "openrouter", "cloudflare"] = "vllm"
    gemini_api_key: SecretStr | None = None
    gemini_model_name: str = "gemini-3.5-flash-lite"
    gemini_pdf_input_mode: Literal["auto", "pdf", "image"] = "auto"
    groq_api_key: SecretStr | None = None
    groq_model_name: str = "openai/gpt-oss-20b"
    groq_vision_model_name: str = "qwen/qwen3.8-27b"
    openrouter_api_key: SecretStr | None = None
    openrouter_model_name: str = "nvidia/nemotron-3.5-super-vl:free"
    cloudflare_api_token: SecretStr | None = None
    cloudflare_account_id: str = ""
    cloudflare_model_name: str = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
    cloudflare_vision_model_name: str = "@cf/meta/llama-4-scout-17b-16e-instruct"
    vllm_base_url: str = "http://127.0.0.1:8100/v1"
    vllm_model_name: str = "cv-qwen25"
    vllm_model_profile: Literal["qwen25", "qwen3"] = "qwen25"
    vllm_api_key: str = "local-vllm-key"
    vllm_timeout_seconds: int = 600
    vllm_max_concurrency: int = 4
    minio_endpoint: str = "127.0.0.1:9000"
    minio_access_key: str
    minio_secret_key: str
    minio_bucket: str = "cv-files"
    minio_secure: bool = False

    auth_allowed_origins: tuple[str, ...] = (
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    )

    @field_validator("auth_allowed_origins")
    @classmethod
    def validate_auth_origins(cls, origins: tuple[str, ...]) -> tuple[str, ...]:
        if not origins:
            raise ValueError("Set at least one login origin.")
        for origin in origins:
            parsed = urlsplit(origin)
            if (
                not parsed.hostname or parsed.username or parsed.password
                or origin != f"{parsed.scheme}://{parsed.netloc}"
                or not (
                    parsed.scheme == "https"
                    or (parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"})
                )
            ):
                raise ValueError("Login origins must be exact HTTPS origins or loopback HTTP origins.")
        return origins


settings = Settings()
