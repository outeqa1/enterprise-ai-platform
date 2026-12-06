"""Measure a local Ollama model and exercise the real chat API without downloading models."""

import json
import subprocess
import threading
import time

import httpx
import psutil
from fastapi.testclient import TestClient

from app.main import app

MODEL = "qwen3:4b"
URL = "http://127.0.0.1:11434/api/chat"


def memory_sample() -> dict[str, int | None]:
    ram = psutil.virtual_memory()
    gpu = subprocess.run(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        capture_output=True, text=True, check=False,
    )
    vram = int(gpu.stdout.strip().splitlines()[0]) if gpu.returncode == 0 and gpu.stdout.strip() else None
    return {"system_ram_used_mib": round(ram.used / 1024**2), "gpu_vram_used_mib": vram}


def measure(prompt: str) -> dict:
    before = memory_sample()
    samples = [before]
    stop = threading.Event()

    def monitor() -> None:
        while not stop.wait(0.5):
            samples.append(memory_sample())

    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()
    start = time.perf_counter()
    first_token = None
    parts = []
    final = {}
    try:
        with httpx.Client(timeout=180) as client:
            with client.stream("POST", URL, json={"model": MODEL, "think": True, "stream": True,
                               "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 1024},
                               "messages": [{"role": "user", "content": prompt}]}) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    chunk = json.loads(line)
                    content = chunk.get("message", {}).get("content", "")
                    if content:
                        if first_token is None:
                            first_token = time.perf_counter() - start
                        parts.append(content)
                    if chunk.get("done"):
                        final = chunk
        elapsed = time.perf_counter() - start
    finally:
        stop.set()
        thread.join()
    samples.append(memory_sample())
    duration = final.get("eval_duration", 0) / 1e9
    return {
        "answer": "".join(parts), "ttft_seconds": first_token, "elapsed_seconds": elapsed,
        "generated_tokens": final.get("eval_count"),
        "tokens_per_second": final.get("eval_count", 0) / duration if duration else None,
        "load_seconds": final.get("load_duration", 0) / 1e9, "done_reason": final.get("done_reason"),
        "baseline": before,
        "peak_system_ram_mib": max(s["system_ram_used_mib"] for s in samples),
        "peak_gpu_vram_mib": max((s["gpu_vram_used_mib"] or 0) for s in samples),
    }


def main() -> None:
    results = {"english": measure("In one sentence, explain what an invoice is."),
               "russian": measure("Одним предложением объясни, что такое счёт на оплату.")}
    with TestClient(app) as client:
        cases = {
            "chat_en": ("/chat", {"message": "In one sentence, what is an invoice?"}),
            "chat_ru": ("/chat", {"message": "Одним предложением объясни, что такое счёт на оплату."}),
            "structured": ("/chat/structured", {"message": "Explain what an invoice is in one sentence."}),
            "tools": ("/chat/tools", {"message": "Use the count_words tool to count words in exactly this text: red blue green"}),
            "stream": ("/chat/stream", {"message": "Say hello briefly."}),
        }
        results["api"] = {}
        for name, (path, payload) in cases.items():
            response = client.post(path, json=payload, timeout=180)
            results["api"][name] = {"status": response.status_code, "body": response.text[:1200],
                                    "done_event": "event: done" in response.text if name == "stream" else None,
                                    "error_event": "event: error" in response.text if name == "stream" else None}
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
