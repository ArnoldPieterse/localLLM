import json
import time
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8000"


RESULTS_PATH = Path("state/api_test_results.json")
PROGRESS_PATH = Path("state/api_test_progress.log")


def get_json(url: str) -> dict:
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def post_json(url: str, payload: dict) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=600) as response:
        return json.loads(response.read().decode("utf-8"))


def log_progress(message: str) -> None:
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    PROGRESS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with PROGRESS_PATH.open("a", encoding="utf-8") as log_file:
        log_file.write(f"[{timestamp}] {message}\n")


def save_results(output: dict) -> None:
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    prompts = [
        "Say hello in one short sentence.",
        "Summarize the benefits of local LLMs in 3 bullet points.",
        "What is 27*14? Return just the number.",
        "Write a haiku about debugging.",
        "Give 5 Python standard library modules useful for scripting.",
        "Explain the difference between list and tuple in Python in 2 sentences.",
        "Create a regex to validate a simple email and explain one limitation.",
        "Code generation test: Write a Python function fizzbuzz(n) that returns a list of strings from 1..n with Fizz/Buzz rules, include type hints and docstring only.",
        "Given JSON {'a':1,'b':2}, show Python code to add key c=3 and print it.",
        "Provide a 4-step plan to troubleshoot a failing HTTP API endpoint.",
    ]

    output: dict = {
        "health": None,
        "current_model": None,
        "results": [],
    }

    PROGRESS_PATH.write_text("", encoding="utf-8")
    log_progress("Starting API test run")

    try:
        output["health"] = get_json(f"{BASE}/health")
        log_progress("Health endpoint responded")
    except Exception as exc:
        output["health"] = {"error": str(exc)}
        log_progress(f"Health endpoint error: {exc}")

    try:
        output["current_model"] = get_json(f"{BASE}/models/current")
        log_progress("Current model endpoint responded")
    except Exception as exc:
        output["current_model"] = {"error": str(exc)}
        log_progress(f"Current model endpoint error: {exc}")

    save_results(output)

    run_id = int(time.time())

    for index, prompt in enumerate(prompts, start=1):
        log_progress(f"Prompt {index}/10 started")
        payload = {
            "session_id": f"test-run-{run_id}-{index}",
            "include_history": False,
            "reset_session": True,
            "max_tokens": 96,
            "temperature": 0.2,
            "messages": [{"role": "user", "content": prompt}],
        }
        start = time.perf_counter()

        try:
            response = post_json(f"{BASE}/chat/completions", payload)
            latency_ms = int((time.perf_counter() - start) * 1000)
            reply = str(response.get("reply", ""))
            preview = reply if len(reply) <= 400 else reply[:400] + " ...[truncated]"
            output["results"].append(
                {
                    "idx": index,
                    "ok": True,
                    "latency_ms": latency_ms,
                    "used_messages": response.get("used_messages"),
                    "model": response.get("model"),
                    "prompt": prompt,
                    "reply_preview": preview,
                }
            )
            log_progress(f"Prompt {index}/10 completed in {latency_ms}ms")
            save_results(output)
        except Exception as exc:
            latency_ms = int((time.perf_counter() - start) * 1000)
            output["results"].append(
                {
                    "idx": index,
                    "ok": False,
                    "latency_ms": latency_ms,
                    "used_messages": None,
                    "model": None,
                    "prompt": prompt,
                    "reply_preview": f"ERROR: {exc}",
                }
            )
            log_progress(f"Prompt {index}/10 failed in {latency_ms}ms: {exc}")
            save_results(output)
            log_progress("Stopping run after first failed/incomplete response")
            break

    log_progress("API test run finished")
    save_results(output)
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
