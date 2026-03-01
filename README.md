# Local LLM API Host

Python app to run a local LLM fully via API calls.

## Features
- Config-driven app (`config.yaml`)
- Auto-discover and rank GGUF LLMs from Hugging Face
- Auto-download selected model and auto-load runtime
- Local inference through `llama-cpp-python`
- Rolling context window options:
  - by message count
  - by token budget (estimated)
- Session APIs for history lifecycle
- Persistent runtime state (loaded model + sessions) for restart/outage recovery

## Project structure
- `app/config.py` — config schema + reload manager
- `app/model_registry.py` — model discovery + suitability ranking
- `app/llm_service.py` — download/load/inference lifecycle
- `app/context_manager.py` — rolling context + sessions
- `app/api.py` — FastAPI routes
- `app/main.py` — startup entrypoint

## Setup
1. Create your config from the example:

```powershell
Copy-Item config.example.yaml config.yaml
```

2. Install dependencies:

```powershell
.\.venv\Scripts\python.exe -m pip install -U pip
.\.venv\Scripts\python.exe -m pip install -e .
```

3. Run the app:

```powershell
.\.venv\Scripts\python.exe -m app.main
```

API docs: `http://127.0.0.1:8000/docs`

## Windows shortcuts
- First-time dev run (installs deps + starts app):

```bat
run-dev.bat
```

   Expected startup output includes:
   - `Using Python: .\\.venv\\Scripts\\python.exe` (or `python` if venv is missing)
   - `Port fallback slots: 20` (or your `LOCAL_LLM_PORT_FALLBACKS` value)
   - `Network (ipconfig summary): ...`
   - `Port 8000 busy, using fallback port 8001.` (when needed)
   - `Using server: http://127.0.0.1:8001` (example fallback URL)

   Uses `.venv\Scripts\python.exe` automatically when available (falls back to `python`).

- Normal run (starts app):

```bat
run.bat
```

   Expected startup output includes:
   - `Using Python: .\\.venv\\Scripts\\python.exe` (or `python` if venv is missing)
   - `Port fallback slots: 20` (or your `LOCAL_LLM_PORT_FALLBACKS` value)
   - `Network (ipconfig summary): ...`
   - `Port 8000 busy, using fallback port 8001.` (when needed)
   - `Using server: http://127.0.0.1:8001` (example fallback URL)

   Uses `.venv\Scripts\python.exe` automatically when available (falls back to `python`).

- Smoke test (checks core endpoints while app is running):

```bat
smoke-test.bat
```

   For fallback ports, pass the URL explicitly (example):
   - `smoke-test.bat http://127.0.0.1:8001`

## Typical API flow
1. Check health
   - `GET /health`
2. Discover model options
   - `GET /models/available`
3. Auto-select + download + load
   - `POST /models/auto-select-download`
4. Chat
   - `POST /chat/completions`

## Example chat request
```json
{
  "session_id": "demo",
  "include_history": true,
  "messages": [
    {"role": "system", "content": "You are concise."},
    {"role": "user", "content": "Give me 3 ideas for local AI automation."}
  ]
}
```

## Notes
- `llama-cpp-python` may require local build tooling on some systems.
- On Windows, ensure C/C++ build dependencies are available if wheels are not used.
- If Windows shows `Python was not found`, disable the `python.exe` / `python3.exe` App execution aliases in Settings > Apps > Advanced app settings > App execution aliases, or use the bundled `.venv\\Scripts\\python.exe` directly.
- Model auto-selection is heuristic-based (RAM + quant preference + recency + popularity).
- Runtime state persistence is controlled by `persistence.enabled` and `persistence.state_file` in `config.yaml`.

## Current limitations (as of 2026-03-01)
- Generation latency is variable and can be high for longer outputs (observed range in recent prompt runs: ~2.3s to ~71.4s per request).
- Large single-shot code requests may return incomplete output when asking for many functions at once.
- Function-count instructions are not always followed exactly (the model can under-generate or over-generate function count).
- Higher `max_tokens` can improve completeness, but also increases latency significantly.
- Practical reliability is higher when splitting large code tasks into smaller sequential requests.

## Code generation capacity achieved
Recent benchmark artifacts:
- `state/codegen_capacity_results.json`
- `state/codegen_probe_results.json`

Observed outcomes on current model/runtime:
- 2-function module request: generated 2 functions (complete).
- 5-function module request: generated 6 functions.
- 8-function script request (`max_tokens=512`): generated 9 functions.
- 12-function script request (`max_tokens=512`): generated 7 functions (partial/incomplete).
- 20-function script request (`max_tokens=1024`): returned many functions (counted 28) but response was incomplete.
- Full one-file FastAPI app prompts (`max_tokens=1536` and `2048`): completed successfully with ~6–7 functions.

Practical recommendation:
- For dependable single-response code generation, target about 6–10 functions.
- For larger scripts/apps, use chunked generation (e.g., models/schemas, then business logic, then routes/CLI, then tests/docs).

### Benchmark summary table

| Case | Prompt type | Max tokens | Requested functions | Generated functions | Approx latency | Status |
|---|---|---:|---:|---:|---:|---|
| `f2_mt512` | Small module | 512 | 2 | 2 | 51s | Complete |
| `f5_mt512` | Utility module | 512 | 5 | 6 | 133s | Complete |
| `f8_mt512` | Todo script | 512 | 8 | 9 | 174s | Complete |
| `f12_mt512` | Notes script | 512 | 12 | 7 | 195s | Incomplete |
| `f8_mt1024` | Todo script (typed) | 1024 | 8 | 11 | 377s | Complete |
| `f20_mt1024` | Large utility script | 1024 | 20 | 28 | 395s | Incomplete |
| `app_mt1536` | One-file FastAPI app | 1536 | N/A | 6 | 179s | Complete |
| `app_mt2048` | One-file FastAPI app | 2048 | N/A | 7 | 247s | Complete |

Safe defaults: max_tokens=768 for general code generation, target 6-10 functions per request, and use chunked generation in this order: data models/types -> core logic/services -> API/CLI wiring -> tests/docs.

