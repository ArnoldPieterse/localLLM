from __future__ import annotations

from pathlib import Path
from threading import RLock
from typing import Literal

import psutil
import yaml
from pydantic import BaseModel, Field


class ServerConfig(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8000


class ModelConfig(BaseModel):
    models_dir: str = "./models"
    auto_download_on_startup: bool = False
    auto_load_after_download: bool = True
    max_model_size_gb: float = 7.0
    ram_fraction_for_model: float = 0.45
    search_terms: list[str] = Field(default_factory=lambda: ["qwen2.5 instruct gguf", "llama 3.1 instruct gguf"])
    prefer_instruct: bool = True
    preferred_quants: list[str] = Field(default_factory=lambda: ["q4_k_m", "q5_k_m", "q4_0", "q8_0"])


class RuntimeConfig(BaseModel):
    n_ctx: int = 4096
    n_threads: int = 0
    n_gpu_layers: int = 0
    temperature: float = 0.7
    top_p: float = 0.95
    max_tokens: int = 512


class ContextConfig(BaseModel):
    strategy: Literal["messages", "tokens"] = "messages"
    max_messages: int = 16
    token_budget: int = 3072
    preserve_system_prompt: bool = True


class PersistenceConfig(BaseModel):
    enabled: bool = True
    state_file: str = "./state/runtime_state.json"


class AppConfig(BaseModel):
    server: ServerConfig = Field(default_factory=ServerConfig)
    model: ModelConfig = Field(default_factory=ModelConfig)
    runtime: RuntimeConfig = Field(default_factory=RuntimeConfig)
    context: ContextConfig = Field(default_factory=ContextConfig)
    persistence: PersistenceConfig = Field(default_factory=PersistenceConfig)


class ConfigManager:
    def __init__(self, config_path: str | Path) -> None:
        self._config_path = Path(config_path)
        self._lock = RLock()
        self._config = self._load(self._config_path)

    @property
    def config_path(self) -> Path:
        return self._config_path

    def get(self) -> AppConfig:
        with self._lock:
            return self._config

    def reload(self) -> AppConfig:
        with self._lock:
            self._config = self._load(self._config_path)
            return self._config

    @staticmethod
    def host_ram_gb() -> float:
        return round(psutil.virtual_memory().total / (1024**3), 2)

    @staticmethod
    def default_runtime_threads() -> int:
        return max(1, psutil.cpu_count(logical=False) or 1)

    def _load(self, path: Path) -> AppConfig:
        if not path.exists():
            return AppConfig()
        with path.open("r", encoding="utf-8") as fp:
            data = yaml.safe_load(fp) or {}
        config = AppConfig.model_validate(data)
        if config.runtime.n_threads <= 0:
            config.runtime.n_threads = self.default_runtime_threads()
        return config
