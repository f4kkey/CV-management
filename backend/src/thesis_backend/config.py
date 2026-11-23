from pathlib import Path
from typing import Literal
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


settings = Settings()
