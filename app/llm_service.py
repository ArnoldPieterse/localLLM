from __future__ import annotations

from pathlib import Path
import re
from threading import RLock
from typing import Any

from huggingface_hub import snapshot_download

from .config import ConfigManager
from .model_registry import ModelCandidate, ModelRegistry
from .schemas import ChatMessage


class LLMService:
    _SHARD_RE = re.compile(r"^(?P<prefix>.+)-(?P<index>\d{5})-of-(?P<total>\d{5})\.gguf$", re.IGNORECASE)

    def __init__(self, config_manager: ConfigManager, model_registry: ModelRegistry) -> None:
        self._config_manager = config_manager
        self._model_registry = model_registry
        self._lock = RLock()
        self._llm = None
        self._current_model: dict[str, Any] | None = None

    def available_models(self, limit: int = 20) -> list[ModelCandidate]:
        return self._model_registry.discover(limit=limit)

    def auto_select_and_download(self, load_after: bool | None = None) -> dict[str, Any]:
        config = self._config_manager.get()
        should_load = config.model.auto_load_after_download if load_after is None else load_after

        candidate = self._model_registry.pick_best()
        local_path = self.download(candidate.repo_id, candidate.filename)

        loaded = False
        if should_load:
            self.load_model(candidate.repo_id, candidate.filename, local_path)
            loaded = True

        return {
            "repo_id": candidate.repo_id,
            "filename": candidate.filename,
            "local_path": str(local_path),
            "loaded": loaded,
        }

    def download(self, repo_id: str, filename: str) -> Path:
        config = self._config_manager.get()
        models_dir = Path(config.model.models_dir)
        models_dir.mkdir(parents=True, exist_ok=True)

        local_repo_dir = models_dir / repo_id.replace("/", "--")
        local_repo_dir.mkdir(parents=True, exist_ok=True)

        allow_patterns = self._build_allow_patterns(filename)
        snapshot_path = snapshot_download(
            repo_id=repo_id,
            allow_patterns=allow_patterns,
            local_dir=str(local_repo_dir),
        )
        final_path = Path(snapshot_path) / filename
        if not final_path.exists():
            matches = list(Path(snapshot_path).rglob(filename.split("/")[-1]))
            if not matches:
                raise RuntimeError(f"Download completed but model file not found: {filename}")
            final_path = matches[0]
        return final_path

    @classmethod
    def _build_allow_patterns(cls, filename: str) -> list[str]:
        shard_candidate = filename.split("/")[-1]
        shard_match = cls._SHARD_RE.match(shard_candidate)
        if not shard_match:
            return [filename]

        prefix = shard_match.group("prefix")
        parent = filename.rsplit("/", 1)[0] if "/" in filename else ""
        shard_glob = f"{prefix}-*-of-{shard_match.group('total')}.gguf"
        if parent:
            shard_glob = f"{parent}/{shard_glob}"
        return [shard_glob]

    def load_model(self, repo_id: str, filename: str, local_path: str | Path | None = None) -> dict[str, Any]:
        with self._lock:
            config = self._config_manager.get()
            if local_path is None:
                local_path = self.download(repo_id, filename)
            model_path = Path(local_path)

            try:
                from llama_cpp import Llama
            except Exception as exc:
                raise RuntimeError(
                    "Failed to import llama_cpp. Ensure llama-cpp-python is installed and built correctly."
                ) from exc

            self._llm = Llama(
                model_path=str(model_path),
                n_ctx=config.runtime.n_ctx,
                n_threads=config.runtime.n_threads,
                n_gpu_layers=config.runtime.n_gpu_layers,
                verbose=False,
            )
            self._current_model = {
                "repo_id": repo_id,
                "filename": filename,
                "local_path": str(model_path),
                "n_ctx": config.runtime.n_ctx,
                "n_threads": config.runtime.n_threads,
                "n_gpu_layers": config.runtime.n_gpu_layers,
            }
            return self._current_model

    def current_model(self) -> dict[str, Any] | None:
        with self._lock:
            return self._current_model

    def chat(self, messages: list[ChatMessage], temperature: float | None, top_p: float | None, max_tokens: int | None) -> str:
        with self._lock:
            if self._llm is None:
                raise RuntimeError("No model loaded. Call /models/auto-select-download or /models/load first.")

            config = self._config_manager.get()
            resolved_temperature = config.runtime.temperature if temperature is None else temperature
            resolved_top_p = config.runtime.top_p if top_p is None else top_p
            resolved_max_tokens = config.runtime.max_tokens if max_tokens is None else max_tokens

            payload = [{"role": m.role, "content": m.content} for m in messages]
            result = self._llm.create_chat_completion(
                messages=payload,
                temperature=resolved_temperature,
                top_p=resolved_top_p,
                max_tokens=resolved_max_tokens,
            )

            raw_reply = result["choices"][0]["message"]["content"]
            return self._sanitize_reply(raw_reply)

    @staticmethod
    def _sanitize_reply(text: str) -> str:
        if not text:
            return text
        if "</think>" in text:
            text = text.split("</think>")[-1]
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)
        return text.strip()
