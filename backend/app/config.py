from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Settings read from the project-root .env file, then the environment."""

    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    # How long GPT-OSS models think before answering: low, medium or high.
    # Low keeps each question within the free tier's daily token budget.
    reasoning_effort: str = "low"

    # Folder holding one sub-folder per database: <db_id>/<db_id>.sqlite
    databases_dir: Path = PROJECT_ROOT / "data" / "bird" / "dev_databases"

    # Most rows a single query may return to the agent or the UI
    max_result_rows: int = 200
    # Seconds before a running query is cancelled
    query_timeout_s: float = 5.0

    frontend_url: str = "http://localhost:5173"
    # The built interface. When this folder exists the API serves it too, so one server runs the whole app
    frontend_dist: Path = PROJECT_ROOT / "frontend" / "dist"

    # New questions each visitor may ask per day on the live demo
    asks_per_visitor_per_day: int = 5

    # Visitors' own databases (app/uploads.py): where they are kept and the limits on them
    uploads_dir: Path = PROJECT_ROOT / "data" / "uploads"
    max_upload_mb: int = 25
    max_upload_tables: int = 30
    upload_ttl_minutes: int = 60
    max_active_uploads: int = 50
    uploads_per_visitor_per_day: int = 10


settings = Settings()
