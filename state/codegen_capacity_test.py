import json
import re
import time
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8000"
OUT_PATH = Path("state/codegen_capacity_results.json")


def post_json(url: str, payload: dict, timeout: int = 900) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def count_functions(text: str) -> int:
    return len(re.findall(r"(?m)^\s*def\s+[a-zA-Z_][a-zA-Z0-9_]*\s*\(", text))


def looks_truncated(text: str) -> bool:
    stripped = text.rstrip()
    if stripped.endswith("..."):
        return True
    if stripped.count("```") % 2 == 1:
        return True
    if stripped.endswith(":"):
        return True
    return False


def make_cases() -> list[dict]:
    return [
        {
            "id": "f2_mt512",
            "max_tokens": 512,
            "prompt": "Generate a complete Python module with exactly 2 small utility functions and one short usage example. Output only code.",
        },
        {
            "id": "f5_mt512",
            "max_tokens": 512,
            "prompt": "Generate a complete Python module with exactly 5 utility functions for text processing (split_words, word_count, top_words, normalize_whitespace, slugify) and one short main() demo. Output only code.",
        },
        {
            "id": "f8_mt512",
            "max_tokens": 512,
            "prompt": "Generate a complete Python script with exactly 8 functions implementing a tiny todo CLI using JSON file persistence. Include a main() entrypoint. Output only code.",
        },
        {
            "id": "f12_mt512",
            "max_tokens": 512,
            "prompt": "Generate a complete Python script with exactly 12 functions for a mini notes app (CRUD, search, persistence, CLI). Include if __name__ == '__main__'. Output only code.",
        },
        {
            "id": "f8_mt1024",
            "max_tokens": 1024,
            "prompt": "Generate a complete Python script with exactly 8 functions implementing a tiny todo CLI using JSON file persistence. Include type hints and docstrings. Output only code.",
        },
        {
            "id": "app_mt1536",
            "max_tokens": 1536,
            "prompt": "Generate a complete, runnable FastAPI app in one file with multiple functions: health endpoint, in-memory todo CRUD endpoints, Pydantic models, and uvicorn main block. Keep it compact but complete. Output only code.",
        },
    ]


def run() -> None:
    cases = make_cases()
    results = {"base": BASE, "timestamp": int(time.time()), "cases": []}

    for i, case in enumerate(cases, start=1):
        payload = {
            "session_id": f"codegen-capacity-{results['timestamp']}-{i}",
            "include_history": False,
            "reset_session": True,
            "temperature": 0.2,
            "max_tokens": case["max_tokens"],
            "messages": [{"role": "user", "content": case["prompt"]}],
        }

        t0 = time.perf_counter()
        try:
            response = post_json(f"{BASE}/chat/completions", payload, timeout=900)
            latency_ms = int((time.perf_counter() - t0) * 1000)
            reply = str(response.get("reply", ""))
            function_count = count_functions(reply)
            truncated = looks_truncated(reply)

            results["cases"].append(
                {
                    "id": case["id"],
                    "ok": True,
                    "max_tokens": case["max_tokens"],
                    "latency_ms": latency_ms,
                    "requested": case["prompt"],
                    "generated_characters": len(reply),
                    "generated_functions": function_count,
                    "looks_truncated": truncated,
                    "reply_preview": reply[:900],
                }
            )
        except Exception as exc:
            latency_ms = int((time.perf_counter() - t0) * 1000)
            results["cases"].append(
                {
                    "id": case["id"],
                    "ok": False,
                    "max_tokens": case["max_tokens"],
                    "latency_ms": latency_ms,
                    "requested": case["prompt"],
                    "generated_characters": 0,
                    "generated_functions": 0,
                    "looks_truncated": False,
                    "error": str(exc),
                }
            )

    OUT_PATH.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    run()
