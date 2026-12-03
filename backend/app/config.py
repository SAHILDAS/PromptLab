from dataclasses import dataclass, field
from os import getenv

from pydantic import TypeAdapter, ValidationError

from .pricing import TokenRates


@dataclass(frozen=True)
class Settings:
    database_url: str
    frontend_origin: str
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_models: tuple[str, ...] = ()
    openai_model: str = ""
    openai_api_key: str = field(default="", repr=False)
    openai_json_mode: bool = False
    structured_retry_limit: int = 2
    pricing: dict[str, TokenRates] = field(default_factory=dict)
    generation_timeout: float = 90
    max_concurrent_generations: int = 4
    allowed_hosts: tuple[str, ...] = ("localhost", "127.0.0.1")

    @classmethod
    def from_env(cls) -> "Settings":
        try:
            pricing = TypeAdapter(dict[str, TokenRates]).validate_json(
                getenv("PROMPTLAB_PRICING_JSON") or "{}"
            )
        except ValidationError:
            raise ValueError(
                "PROMPTLAB_PRICING_JSON must contain valid token rates."
            ) from None
        ollama_models = tuple(
            model.strip()
            for model in getenv("PROMPTLAB_OLLAMA_MODELS", "").split(",")
            if model.strip()
        )
        retry_limit = int(getenv("PROMPTLAB_STRUCTURED_RETRY_LIMIT", "2"))
        if not 0 <= retry_limit <= 3:
            raise ValueError(
                "PROMPTLAB_STRUCTURED_RETRY_LIMIT must be between 0 and 3."
            )
        return cls(
            database_url=getenv("PROMPTLAB_DATABASE_URL", "sqlite:///./promptlab.db"),
            frontend_origin=getenv(
                "PROMPTLAB_FRONTEND_ORIGIN", "http://localhost:5173"
            ),
            ollama_url=getenv("PROMPTLAB_OLLAMA_URL", "http://127.0.0.1:11434"),
            ollama_models=tuple(dict.fromkeys(ollama_models)),
            openai_model=getenv("PROMPTLAB_OPENAI_MODEL", "").strip(),
            openai_api_key=getenv("OPENAI_API_KEY", "").strip(),
            openai_json_mode=getenv("PROMPTLAB_OPENAI_JSON_MODE", "").lower()
            in {"true", "1"},
            structured_retry_limit=retry_limit,
            pricing=pricing,
        )
