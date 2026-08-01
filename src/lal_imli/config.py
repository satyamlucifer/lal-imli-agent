"""FROZEN — env -> typed Settings, plus `python -m lal_imli.config --preflight`.

Every owner reads config through `get_settings()`. Nobody re-parses `os.environ`
directly — if you need a new var, add it here AND to .env.example (append, don't
reorder), and announce it (same bar as a dependency addition).
"""

from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # ClickHouse connection
    clickhouse_host: str = Field(default="localhost", alias="CLICKHOUSE_HOST")
    clickhouse_port: int = Field(default=8443, alias="CLICKHOUSE_PORT")
    clickhouse_user: str = Field(default="default", alias="CLICKHOUSE_USER")
    clickhouse_password: str = Field(default="", alias="CLICKHOUSE_PASSWORD")
    clickhouse_secure: bool = Field(default=True, alias="CLICKHOUSE_SECURE")

    # Database names within that ClickHouse service
    ch_db_raw: str = Field(default="raw", alias="CH_DB_RAW")
    ch_db_staging: str = Field(default="staging", alias="CH_DB_STAGING")
    ch_db_prod: str = Field(default="prod", alias="CH_DB_PROD")
    ch_db_ctx: str = Field(default="ctx", alias="CH_DB_CTX")

    # The (read-only) problem package
    atlys_package_dir: Path = Field(default=Path("../click-a-thon-2026/Atlys"), alias="ATLYS_PACKAGE_DIR")

    # LLM
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    anthropic_model_reasoning: str = Field(default="claude-opus-5", alias="ANTHROPIC_MODEL_REASONING")
    anthropic_model_fast: str = Field(default="claude-sonnet-5", alias="ANTHROPIC_MODEL_FAST")

    # Langfuse
    langfuse_public_key: str = Field(default="", alias="LANGFUSE_PUBLIC_KEY")
    langfuse_secret_key: str = Field(default="", alias="LANGFUSE_SECRET_KEY")
    langfuse_host: str = Field(default="https://cloud.langfuse.com", alias="LANGFUSE_HOST")

    # Pipeline behavior
    auto_approve: bool = Field(default=False, alias="AUTO_APPROVE")
    ch_max_result_rows: int = Field(default=100_000, alias="CH_MAX_RESULT_ROWS")
    ch_max_result_bytes: int = Field(default=104_857_600, alias="CH_MAX_RESULT_BYTES")
    validation_max_attempts: int = Field(default=3, alias="VALIDATION_MAX_ATTEMPTS")

    # UI / MCP
    streamlit_server_port: int = Field(default=8501, alias="STREAMLIT_SERVER_PORT")
    mcp_server_port: int = Field(default=8765, alias="MCP_SERVER_PORT")


@lru_cache
def get_settings() -> Settings:
    return Settings()


def _preflight() -> int:
    """`make preflight` / `make setup` entrypoint. Returns a process exit code."""
    settings = get_settings()
    problems: list[str] = []
    warnings: list[str] = []

    if not settings.anthropic_api_key:
        problems.append("ANTHROPIC_API_KEY is not set (.env)")
    if not settings.langfuse_public_key or not settings.langfuse_secret_key:
        warnings.append("LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY not set — tracing will no-op")

    pkg_dir = settings.atlys_package_dir
    if not pkg_dir.exists():
        problems.append(f"ATLYS_PACKAGE_DIR does not exist: {pkg_dir}")
    else:
        data_dir = pkg_dir / "data"
        stub_files = []
        for p in sorted(data_dir.glob("*.parquet")):
            if p.stat().st_size < 1024:
                stub_files.append(p.name)
        if stub_files:
            warnings.append(
                "Parquet files look like Git LFS pointer stubs (<1KB): "
                + ", ".join(stub_files)
                + " — run `git lfs pull` inside the problem repo."
            )

    try:
        import clickhouse_connect

        clickhouse_connect.get_client(
            host=settings.clickhouse_host,
            port=settings.clickhouse_port,
            username=settings.clickhouse_user,
            password=settings.clickhouse_password,
            secure=settings.clickhouse_secure,
            connect_timeout=5,
        ).ping()
    except Exception as exc:  # noqa: BLE001 — preflight reports, doesn't crash
        warnings.append(f"ClickHouse not reachable ({settings.clickhouse_host}:{settings.clickhouse_port}): {exc}")

    try:
        import httpx

        httpx.get(settings.langfuse_host, timeout=5)
    except Exception as exc:  # noqa: BLE001
        warnings.append(f"Langfuse host not reachable ({settings.langfuse_host}): {exc}")

    for w in warnings:
        print(f"[preflight] WARNING: {w}", file=sys.stderr)
    for p in problems:
        print(f"[preflight] ERROR: {p}", file=sys.stderr)

    if problems:
        print(f"[preflight] {len(problems)} error(s), {len(warnings)} warning(s) — fix errors before `make run`.")
        return 1
    print(f"[preflight] OK ({len(warnings)} warning(s))")
    return 0


if __name__ == "__main__":
    if "--preflight" in sys.argv:
        raise SystemExit(_preflight())
    print(get_settings().model_dump_json(indent=2))
