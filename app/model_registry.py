from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from math import log10

from huggingface_hub import HfApi

from .config import AppConfig, ConfigManager


@dataclass
class ModelCandidate:
    repo_id: str
    filename: str
    approx_size_gb: float | None
    score: float
    downloads: int
    last_modified: datetime | None
    reason: str


class ModelRegistry:
    def __init__(self, config_manager: ConfigManager) -> None:
        self._config_manager = config_manager
        self._api = HfApi()

    def discover(self, limit: int = 20) -> list[ModelCandidate]:
        config = self._config_manager.get()
        max_size = self._max_size_threshold_gb(config)
        terms = config.model.search_terms or ["instruct gguf"]
        per_term_limit = max(10, limit * 2)

        seen: set[str] = set()
        candidates: list[ModelCandidate] = []

        for term in terms:
            models = self._api.list_models(
                search=term,
                sort="last_modified",
                limit=per_term_limit,
                full=True,
            )
            for model in models:
                repo_id = model.id
                if repo_id in seen:
                    continue
                seen.add(repo_id)

                if getattr(model, "gated", False):
                    continue

                selected = self._pick_file(model.siblings or [], config)
                if not selected:
                    continue

                filename, size_gb = selected
                if size_gb is not None and size_gb > max_size:
                    continue

                reason = self._build_reason(repo_id, filename, size_gb, max_size)
                score = self._score(model, repo_id, filename, size_gb, max_size, config)
                candidates.append(
                    ModelCandidate(
                        repo_id=repo_id,
                        filename=filename,
                        approx_size_gb=size_gb,
                        score=score,
                        downloads=int(getattr(model, "downloads", 0) or 0),
                        last_modified=getattr(model, "last_modified", None),
                        reason=reason,
                    )
                )

        ranked = sorted(candidates, key=lambda m: m.score, reverse=True)
        return ranked[:limit]

    def pick_best(self) -> ModelCandidate:
        candidates = self.discover(limit=25)
        if not candidates:
            raise RuntimeError("No suitable GGUF model candidates were found with current filters.")
        return candidates[0]

    def _max_size_threshold_gb(self, config: AppConfig) -> float:
        ram_gb = self._config_manager.host_ram_gb()
        by_ram = max(1.0, ram_gb * config.model.ram_fraction_for_model)
        return min(config.model.max_model_size_gb, by_ram)

    def _pick_file(self, siblings: list, config: AppConfig) -> tuple[str, float | None] | None:
        ggufs: list[tuple[str, float | None]] = []
        for s in siblings:
            name = (getattr(s, "rfilename", "") or "").strip()
            if not name.lower().endswith(".gguf"):
                continue
            raw_size = getattr(s, "size", None)
            size_gb = round(raw_size / (1024**3), 3) if isinstance(raw_size, int) else None
            ggufs.append((name, size_gb))

        if not ggufs:
            return None

        quant_order = [q.lower() for q in config.model.preferred_quants]

        def quant_rank(name: str) -> int:
            lower = name.lower()
            for idx, q in enumerate(quant_order):
                if q in lower:
                    return idx
            return len(quant_order) + 5

        return sorted(ggufs, key=lambda x: (quant_rank(x[0]), x[1] if x[1] is not None else 9999.0))[0]

    def _score(self, model, repo_id: str, filename: str, size_gb: float | None, max_size: float, config: AppConfig) -> float:
        score = 0.0
        downloads = int(getattr(model, "downloads", 0) or 0)
        score += min(2.0, log10(downloads + 1) / 3)

        last_modified = getattr(model, "last_modified", None)
        if isinstance(last_modified, datetime):
            age_days = (datetime.now(timezone.utc) - last_modified.replace(tzinfo=timezone.utc)).days
            score += max(0.0, 2.0 - (age_days / 365.0))

        lower_id = repo_id.lower()
        if config.model.prefer_instruct and ("instruct" in lower_id or "chat" in lower_id):
            score += 1.5

        lower_name = filename.lower()
        for idx, q in enumerate(config.model.preferred_quants):
            if q.lower() in lower_name:
                score += max(0.1, 1.0 - (idx * 0.15))
                break

        if size_gb is not None:
            ratio = size_gb / max_size if max_size > 0 else 1.0
            if ratio <= 1:
                score += max(0.1, 1.2 - ratio)

        return round(score, 4)

    @staticmethod
    def _build_reason(repo_id: str, filename: str, size_gb: float | None, max_size: float) -> str:
        size_text = f"{size_gb}GB" if size_gb is not None else "unknown-size"
        return f"Selected {repo_id}/{filename} ({size_text}), within threshold <= {round(max_size, 2)}GB"
