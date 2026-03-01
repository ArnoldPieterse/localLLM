# Local LLM API Host — Research Notes (2026-02-28)

## Scope
- Build a Python app that is fully controllable by API.
- Host an LLM locally.
- Load configuration from file.
- Auto-discover and auto-download a suitable/latest model.
- Auto-configure runtime.
- Offer rolling-window context controls.
- List other available LLMs for download.

## Sources reviewed
- llama-cpp-python repository and docs (`Llama`, chat completion API, HF integration, context controls).
- `huggingface_hub` docs (`HfApi.list_models`, `model_info`, `snapshot_download`, filtering/sorting metadata).
- Hugging Face Hub API overview and package reference (sorting fields, model metadata, repo file listing).

## Key findings

### 1) Local inference backend
- `llama-cpp-python` provides:
  - native local inference via `Llama(model_path=..., n_ctx=...)`
  - chat completion methods in OpenAI-like schema
  - GGUF model support
  - Hugging Face pull support and local loading
- Good fit for a standalone local host because it does not require a separate model server process.

### 2) Model discovery + download strategy
- `huggingface_hub.HfApi.list_models(...)` supports filtering and sorting.
  - Useful sort keys include `last_modified`, `downloads`, `likes`, etc.
  - `expand` can include `siblings`, `lastModified`, tags, and other metadata.
- `snapshot_download(...)` can download only selected patterns (`allow_patterns`) and supports cache/local dirs.
- For GGUF selection, best practical approach:
  1. Discover recent non-gated text-generation model repos with GGUF files.
  2. Inspect `siblings` for preferred quantized filenames (`Q4_K_M`, `Q5_K_M`, etc.).
  3. Pick best candidate by suitability score + recency.

### 3) Suitability heuristic (realistic)
- True “best model” selection is hardware dependent and benchmark-dependent.
- A robust MVP heuristic should combine:
  - available RAM,
  - preferred quantization tiers,
  - max model file size cap,
  - recency and popularity metadata.
- This gives deterministic, explainable auto-selection without external benchmarking dependencies.

### 4) Context window handling
- Runtime context size in `llama-cpp-python` is controlled by `n_ctx`.
- Application-level rolling window should be implemented independently from model runtime using message trimming policies:
  - by message count
  - by estimated token budget
- Keep system messages pinned when configured.

### 5) API architecture recommendation
- FastAPI is a strong fit:
  - native OpenAPI docs
  - typed request/response models
  - simple deployment and local dev
- Keep stateful session history in-memory for MVP with optional persistence extension later.

## Technical risks and mitigations
- **Risk:** Model discovery may return gated or incompatible repos.
  - **Mitigation:** enforce non-gated filter; validate `*.gguf` presence before selection.
- **Risk:** Downloaded model too large for host.
  - **Mitigation:** pre-filter by configured max size and RAM-derived ceiling.
- **Risk:** Windows users missing C/C++ build tools for `llama-cpp-python` source builds.
  - **Mitigation:** document wheel options and fallback install guidance.
- **Risk:** Token counting without exact tokenizer when model not yet loaded.
  - **Mitigation:** use deterministic token estimation for pre-load contexts; use exact tokenizer path when available.

## Decision summary
- Core stack:
  - FastAPI + Uvicorn
  - `llama-cpp-python`
  - `huggingface_hub`
  - YAML config (`pydantic-settings` + `PyYAML`)
- Implement an app-owned model registry + selection service instead of shelling out to external model managers.
- Provide explicit endpoints for:
  - config load/reload,
  - discover/list models,
  - auto-select+download,
  - load model,
  - chat completion,
  - session/context operations.
