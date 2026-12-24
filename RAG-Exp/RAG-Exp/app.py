#!/usr/bin/env python3
import argparse
import os
from pathlib import Path
from guardlive.core import Workspace
from guardlive.llm import Ollama
from guardlive.server import make_server


def main():
    p=argparse.ArgumentParser(description='AgentGuard Live: RAG and SOC, with actual Ollama inference only.')
    p.add_argument('--port',type=int,default=8770)
    p.add_argument('--ollama-port',type=int,default=11434)
    p.add_argument('--model',default='qwen2.5:1.5b')
    p.add_argument('--data-dir',type=Path,default=Path(__file__).resolve().parent/'data')
    a=p.parse_args()
    if not 1<=a.port<=65535 or not 1<=a.ollama_port<=65535:p.error('Invalid port.')
    os.umask(0o077)
    a.data_dir.mkdir(parents=True,exist_ok=True)
    ws=Workspace(a.data_dir/'live.sqlite3',Ollama(a.model,a.ollama_port),Path(__file__).resolve().parent/'knowledge')
    server=make_server(ws,a.port)
    print(f'AgentGuard Live: http://127.0.0.1:{server.server_port}',flush=True)
    print(f'Ollama model: {a.model}. No scripted model responses. Ctrl+C stops the server.',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()


if __name__=='__main__':main()
