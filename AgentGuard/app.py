#!/usr/bin/env python3
"""Run: python3 app.py. Python 3.10+; standard library only."""
import argparse
import os
from pathlib import Path

from agentguard.lab import Lab
from agentguard.model import Ollama
from agentguard.server import make_server


def main():
    parser = argparse.ArgumentParser(description="VIEH AgentGuard — local AI security lab")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--model", default="qwen2.5:1.5b")
    parser.add_argument("--ollama-port", type=int, default=11434)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parent / "data")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or not 1 <= args.ollama_port <= 65535:
        parser.error("Ports must be between 1 and 65535.")
    if not 1 <= args.timeout <= 180:
        parser.error("Timeout must be between 1 and 180 seconds.")
    os.umask(0o077)
    args.data_dir.mkdir(parents=True, exist_ok=True)
    lab = Lab(args.data_dir / "agentguard.sqlite3", Ollama(args.model, args.ollama_port, args.timeout))
    server = make_server(lab, args.port)
    print(f"VIEH AgentGuard: http://127.0.0.1:{server.server_port}", flush=True)
    print(f"Live model: {args.model} | Data: {args.data_dir.resolve()}", flush=True)
    print("Scripted fixtures are NOT live AI results. Use fictional documents only. Ctrl+C stops the app.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
