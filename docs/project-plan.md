# Project Plan — Local LLM API Host

## Goal
Deliver a Python API service that can run a local LLM end-to-end with config-driven behavior, automatic model discovery/download/configuration, and controllable rolling context windows.

## Architecture
- `app/config.py`: config schema + loader/reloader from YAML.
- `app/model_registry.py`: discover candidate GGUF models from Hugging Face and rank suitability.
- `app/llm_service.py`: model download/load lifecycle + generation calls.
- `app/context_manager.py`: session memory + rolling-window trimming policies.
- `app/schemas.py`: API payload/response models.
- `app/api.py`: FastAPI routes.
- `app/main.py`: app entrypoint.

## API surface (MVP)
- `GET /health`
- `GET /config`
- `POST /config/reload`
- `GET /models/available`
- `POST /models/auto-select-download`
- `POST /models/load`
- `GET /models/current`
- `POST /chat/completions`
- `GET /sessions`
- `POST /sessions/{session_id}/reset`
- `DELETE /sessions/{session_id}`

## Selection algorithm (MVP)
1. Gather host capability (RAM, OS, CPU count).
2. Discover model repos matching configurable search terms and GGUF availability.
3. Prefer non-gated models with instruct/chat orientation.
4. Select best GGUF file by quant preference list and size limit.
5. Rank by suitability, then recency/download signals.
6. Download selected artifact and auto-load with config defaults.

## Rolling context policy
- Configurable strategy:
  - `messages`: keep last N messages (+ optional pinned system message).
  - `tokens`: keep messages within token budget (estimated when exact tokenizer unavailable).
- Exposed via config file and used on every chat request.

## Validation plan
- Static validation: syntax compile of `app` package.
- Runtime smoke:
  - start API,
  - call `/health`, `/models/available`, `/config`,
  - perform download/load workflow,
  - send simple `/chat/completions` request.

## Non-goals in this iteration
- Persistent DB-backed conversation history.
- Fine-grained benchmark-based model recommendation.
- Multi-model concurrent serving.
