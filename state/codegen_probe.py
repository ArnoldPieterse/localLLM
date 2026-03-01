import json
import re
import time
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8000"
OUT_PATH = Path("state/codegen_probe_results.json")


def post_json(payload: dict, timeout: int = 1200) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE}/chat/completions",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def count_functions(text: str) -> int:
    return len(re.findall(r"(?m)^\s*def\s+[a-zA-Z_][a-zA-Z0-9_]*\s*\(", text))


def completeness_flags(text: str) -> dict:
    s = text.rstrip()
    return {
        "ends_with_newline": text.endswith("\n"),
        "code_fence_balanced": s.count("```") % 2 == 0,
        "ends_with_colon": s.endswith(":"),
        "tail": s[-220:],
    }


def run() -> None:
    cases = [
        {
            "id": "f12_mt512",
            "max_tokens": 512,
            "prompt": "Generate a complete Python script with exactly 12 functions for a mini notes app (CRUD, search, persistence, CLI). Include if __name__ == '__main__'. Output only code.",
        },
        {
            "id": "f20_mt1024",
            "max_tokens": 1024,
            "prompt": "Generate a complete Python script with exactly 20 small utility functions across strings, files, datetime, and validation, plus a main() demonstration. Output only code.",
        },
        {
            "id": "app_mt2048",
            "max_tokens": 2048,
            "prompt": "Generate a complete runnable FastAPI app in one file with multiple functions: health, config, in-memory todo CRUD, basic pagination, and uvicorn main block. Keep code clean and executable. Output only code.",
        },
    ]

    out = {"timestamp": int(time.time()), "cases": []}

    for i, case in enumerate(cases, start=1):
        payload = {
            "session_id": f"codegen-probe-{out['timestamp']}-{i}",
            "include_history": False,
            "reset_session": True,
            "temperature": 0.2,
            "max_tokens": case["max_tokens"],
            "messages": [{"role": "user", "content": case["prompt"]}],
        }
        t0 = time.perf_counter()
        try:
            resp = post_json(payload)
            dt = int((time.perf_counter() - t0) * 1000)
            reply = str(resp.get("reply", ""))
            out["cases"].append(
                {
                    "id": case["id"],
                    "ok": True,
                    "latency_ms": dt,
                    "max_tokens": case["max_tokens"],
                    "chars": len(reply),
                    "functions": count_functions(reply),
                    "completeness": completeness_flags(reply),
                    "head": reply[:280],
                }
            )
        except Exception as exc:
            dt = int((time.perf_counter() - t0) * 1000)
            out["cases"].append(
                {
                    "id": case["id"],
                    "ok": False,
                    "latency_ms": dt,
                    "max_tokens": case["max_tokens"],
                    "error": str(exc),
                }
            )

    OUT_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    run()
