from pydantic_settings import BaseSettings
from pydantic import ConfigDict


class Settings(BaseSettings):
    model_config = ConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///mocks/MySaaS.db"
    model_name: str = "gpt-4o-mini"
    model_provider: str | None = None
    datadog_agent_variant: str = "mock"
    dd_api_key: str | None = None
    dd_application_key: str | None = None
    dd_mcp_server_url: str | None = None
    dd_mcp_toolsets: str = "core,apm"

    max_tokens_per_call: int = 4000
    max_tokens_per_request: int = 30000
    max_recursion: int = 10
    max_input_length: int = 5000


settings = Settings()
