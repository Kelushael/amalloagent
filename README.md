# amalloagent

An autonomous coding agent that runs against **your own model** and writes code in a **real
terminal, in the background** — like Claude Code, but sovereign. No vendor cloud, no file-thread
fakery: a real `tmux` session is the agent's body.

```
you ── goal ──▶ amalloagent ──▶ hub (:11435) ──▶ llama.cpp ──▶ your GGUF
                     │
                     └─ types into a real tmux terminal, reads the real output, self-corrects
```

## How it works

1. **The hub** (`hub.py`) — a tiny Ollama-API-compatible server on `:11435` that lists every
   `.gguf` in `~/models` / `~/marcus-shard` and serves them through **llama.cpp**. It speaks the
   ollama wire protocol, so any ollama client works — but it is *not* ollama. Lazy-swaps the
   backend per model on a weak box; adopts an already-running `llama-server` instead of fighting
   for the port.
2. **The agent** (`bin/amalloagent`) — gives a goal to your model, parses one ` ```bash ` or
   ` ```write:<path> ` block per turn, **types it into a real tmux session** (`send-keys`),
   **reads the real pane output back** (`capture-pane`), feeds it to the model, and loops
   **autonomously** until the model says `DONE`. Runs detached — it codes invisibly in the
   background. Attach to watch: `tmux attach -t amalloagent`.

The terminal is real. The output is real. The agent never imagines results — it reads them and
fixes its own mistakes, the same loop a capable cloud agent runs, pointed at a model you own.

## Install

```bash
git clone https://github.com/Kelushael/amalloagent && cd amalloagent && ./install.sh
```

The installer **builds a custom llama.cpp locally** (GPU if `nvcc` is present, else CPU) — that
is your local cpp brain — and puts `amalloagent`, `amalloagent-hub`, and `llama-server` on PATH.

## Use

```bash
amalloagent-hub &                              # sovereign hub on :11435
amalloagent "build a flask hello-world and curl it"   # autonomous, real terminal
tmux attach -t amalloagent                     # watch it write code live
```

Point it anywhere:

```bash
AMALLO_HOST=http://127.0.0.1:11435 AMALLO_MODEL=shard-4b-q5_k_m amalloagent "<goal>"
# AMALLO_HOST can be a remote/GPU box over an SSH tunnel — same loop, faster brain.
```

## Requirements

- `git cmake python3 tmux curl` + a C++ toolchain (`build-essential`)
- one or more `.gguf` models in `~/models`

MIT.
