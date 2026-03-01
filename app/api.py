from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException

from .config import ConfigManager
from .context_manager import SessionContextManager
from .llm_service import LLMService
from .model_registry import ModelRegistry
from .schemas import AutoDownloadResponse, ChatMessage, ChatRequest, ChatResponse, LoadModelRequest


def create_app(config_path: str | Path = "config.yaml") -> FastAPI:
    config_manager = ConfigManager(config_path)
    model_registry = ModelRegistry(config_manager)
    llm_service = LLMService(config_manager, model_registry)
    context_manager = SessionContextManager(config_manager.get().context)

    app = FastAPI(title="Local LLM API Host", version="0.1.0")
    app.state.config_manager = config_manager
    app.state.model_registry = model_registry
    app.state.llm_service = llm_service
    app.state.context_manager = context_manager

    def _state_file_path() -> Path:
        cfg = config_manager.get()
        return Path(cfg.persistence.state_file)

    def _save_runtime_state() -> None:
        cfg = config_manager.get()
        if not cfg.persistence.enabled:
            return

        state_path = _state_file_path()
        state_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "current_model": llm_service.current_model(),
            "sessions": context_manager.dump_sessions(),
        }
        state_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _restore_runtime_state() -> None:
        cfg = config_manager.get()
        if not cfg.persistence.enabled:
            return

        state_path = _state_file_path()
        if not state_path.exists():
            return

        raw = json.loads(state_path.read_text(encoding="utf-8"))
        sessions = raw.get("sessions") or {}
        if isinstance(sessions, dict):
            context_manager.load_sessions(sessions)

        model = raw.get("current_model") or {}
        if isinstance(model, dict) and model.get("repo_id") and model.get("filename"):
            llm_service.load_model(
                repo_id=model["repo_id"],
                filename=model["filename"],
                local_path=model.get("local_path"),
            )

    @app.on_event("startup")
    def _startup() -> None:
        cfg = config_manager.get()
        context_manager.update_config(cfg.context)

        try:
            _restore_runtime_state()
        except Exception:
            pass

        if cfg.model.auto_download_on_startup:
            try:
                llm_service.auto_select_and_download(load_after=cfg.model.auto_load_after_download)
                _save_runtime_state()
            except Exception:
                pass

    @app.get("/health")
    def health() -> dict:
        loaded = llm_service.current_model() is not None
        return {
            "status": "ok",
            "model_loaded": loaded,
            "config_path": str(config_manager.config_path),
            "host_ram_gb": config_manager.host_ram_gb(),
        }

    @app.get("/config")
    def get_config() -> dict:
        return config_manager.get().model_dump()

    @app.post("/config/reload")
    def reload_config() -> dict:
        config = config_manager.reload()
        context_manager.update_config(config.context)
        return config.model_dump()

    @app.get("/models/available")
    def models_available(limit: int = 20) -> dict:
        try:
            models = llm_service.available_models(limit=limit)
            return {
                "count": len(models),
                "items": [
                    {
                        "repo_id": m.repo_id,
                        "filename": m.filename,
                        "approx_size_gb": m.approx_size_gb,
                        "downloads": m.downloads,
                        "last_modified": m.last_modified.isoformat() if m.last_modified else None,
                        "score": m.score,
                        "reason": m.reason,
                    }
                    for m in models
                ],
            }
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.post("/models/auto-select-download", response_model=AutoDownloadResponse)
    def auto_select_download(load_after: bool | None = None) -> AutoDownloadResponse:
        try:
            result = llm_service.auto_select_and_download(load_after=load_after)
            _save_runtime_state()
            return AutoDownloadResponse.model_validate(result)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.post("/models/load")
    def load_model(req: LoadModelRequest) -> dict:
        try:
            result = llm_service.load_model(req.repo_id, req.filename, req.local_path)
            _save_runtime_state()
            return result
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.get("/models/current")
    def model_current() -> dict:
        return {"model": llm_service.current_model()}

    @app.post("/chat/completions", response_model=ChatResponse)
    def chat_completions(req: ChatRequest) -> ChatResponse:
        try:
            if req.reset_session:
                context_manager.reset_session(req.session_id)

            input_messages = req.messages or []
            if not input_messages:
                raise HTTPException(status_code=400, detail="messages cannot be empty")

            context_messages = context_manager.build_context(
                session_id=req.session_id,
                request_messages=input_messages,
                include_history=req.include_history,
            )

            reply = llm_service.chat(
                messages=context_messages,
                temperature=req.temperature,
                top_p=req.top_p,
                max_tokens=req.max_tokens,
            )

            context_manager.append(req.session_id, input_messages + [ChatMessage(role="assistant", content=reply)])
            _save_runtime_state()

            current = llm_service.current_model() or {}
            return ChatResponse(
                session_id=req.session_id,
                reply=reply,
                used_messages=len(context_messages),
                model=str(current.get("repo_id", "unknown")),
            )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.get("/sessions")
    def sessions() -> dict:
        return {"items": context_manager.list_sessions()}

    @app.post("/sessions/{session_id}/reset")
    def reset_session(session_id: str) -> dict:
        context_manager.reset_session(session_id)
        _save_runtime_state()
        return {"session_id": session_id, "reset": True}

    @app.delete("/sessions/{session_id}")
    def delete_session(session_id: str) -> dict:
        deleted = context_manager.delete_session(session_id)
        _save_runtime_state()
        return {"session_id": session_id, "deleted": deleted}

    return app
