#!/usr/bin/env python3
"""model-hub — an Ollama-API-compatible registry over ALL our GGUFs, served by llama.cpp.
Speaks the Ollama wire protocol on :11434 so amallo / any ollama client works unchanged.
NOT Ollama: every model is a local .gguf run through llama-server. One active model at a
time (weak box) — registry lists them all, backend lazy-swaps on request.
"""
import json, os, glob, time, subprocess, urllib.request, signal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOME = os.path.expanduser("~")
MODEL_DIRS = [f"{HOME}/models", f"{HOME}/marcus-shard"]
HUB_PORT = 11435          # 11434 is taken by Marcus's ollama; we are the sovereign llama.cpp hub
BACKEND = "http://127.0.0.1:8080"
BACKEND_PORT = 8080
LLAMA = "/usr/local/bin/llama-server"

_active = {"name": None, "proc": None}  # which gguf the backend is currently serving


def registry():
    """name -> absolute gguf path, scanned fresh each call."""
    reg = {}
    for d in MODEL_DIRS:
        for p in glob.glob(f"{d}/**/*.gguf", recursive=True):
            name = os.path.splitext(os.path.basename(p))[0].lower()
            reg[name] = p
    return reg


def _backend_up():
    try:
        urllib.request.urlopen(f"{BACKEND}/health", timeout=3)
        return True
    except Exception:
        return False


def _backend_model():
    """Basename (lower, no ext) of the gguf the running backend currently serves, or None."""
    try:
        r = json.load(urllib.request.urlopen(f"{BACKEND}/v1/models", timeout=3))
        mid = r["data"][0]["id"]
        return os.path.splitext(os.path.basename(mid))[0].lower()
    except Exception:
        return None


def ensure(name):
    """Make the backend serve `name`. Reuse if already active; else swap."""
    reg = registry()
    if name not in reg:
        # tolerate ollama-style ":tag" or partial
        cand = [k for k in reg if k.startswith(name.split(":")[0])]
        if not cand:
            raise KeyError(name)
        name = cand[0]
    if _active["name"] == name and _backend_up():
        return name
    # adopt a backend already serving this model (e.g. started by sov-app), don't rebind the port
    if _backend_up() and _backend_model() == name:
        _active.update(name=name)
        return name
    if _active["proc"]:
        try:
            os.killpg(os.getpgid(_active["proc"].pid), signal.SIGTERM)
        except Exception:
            pass
        time.sleep(2)
    elif _backend_up():
        # foreign backend on our port serving the wrong model — free the port
        subprocess.run(["pkill", "-f", f"llama-server.*--port {BACKEND_PORT}"])
        time.sleep(2)
    env = dict(os.environ, GGML_VK_VISIBLE_DEVICES="")  # force CPU; iGPU Vulkan crashes
    proc = subprocess.Popen(
        [LLAMA, "-m", reg[name], "--host", "127.0.0.1", "--port", str(BACKEND_PORT),
         "-c", "4096", "--jinja", "--no-mmap"],
        env=env, stdout=open("/tmp/hub-llama.log", "w"), stderr=subprocess.STDOUT,
        preexec_fn=os.setsid)
    _active.update(name=name, proc=proc)
    for _ in range(90):
        if _backend_up():
            break
        time.sleep(1)
    return name


def backend_chat(messages):
    body = json.dumps({"model": "hub", "messages": messages, "stream": False,
                       "max_tokens": 2048, "temperature": 0.7}).encode()
    req = urllib.request.Request(f"{BACKEND}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    r = json.load(urllib.request.urlopen(req, timeout=600))
    return r["choices"][0]["message"]["content"]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.rstrip("/") in ("/api/tags", "/v1/models", "/api/ps"):
            reg = registry()
            models = [{"name": n, "model": n, "modified_at": "2026-01-01T00:00:00Z",
                       "size": os.path.getsize(p),
                       "digest": "sha256:" + str(abs(hash(n)))[:12],
                       "details": {"family": "llama.cpp", "format": "gguf",
                                   "parameter_size": "", "quantization_level": n.split("-")[-1]}}
                      for n, p in sorted(reg.items())]
            return self._send(200, {"models": models})
        if self.path.rstrip("/") in ("", "/", "/api/version"):
            return self._send(200, {"version": "hub-0.1"})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        ln = int(self.headers.get("Content-Length", 0))
        req = json.loads(self.rfile.read(ln) or b"{}")
        path = self.path.rstrip("/")
        try:
            if path == "/api/chat":
                served = ensure(req.get("model", ""))
                content = backend_chat(req.get("messages", []))
                return self._send(200, {"model": served, "created_at": "2026-01-01T00:00:00Z",
                                        "message": {"role": "assistant", "content": content},
                                        "done": True, "done_reason": "stop"})
            if path == "/api/generate":
                served = ensure(req.get("model", ""))
                content = backend_chat([{"role": "user", "content": req.get("prompt", "")}])
                return self._send(200, {"model": served, "response": content, "done": True})
            if path in ("/api/show", "/api/pull"):
                return self._send(200, {"status": "ok"})
        except KeyError as e:
            return self._send(404, {"error": f"model '{e.args[0]}' not in hub"})
        except Exception as e:
            return self._send(500, {"error": str(e)})
        self._send(404, {"error": "not found"})


if __name__ == "__main__":
    print(f"model-hub on :{HUB_PORT} — models:", ", ".join(sorted(registry())))
    ThreadingHTTPServer(("127.0.0.1", HUB_PORT), H).serve_forever()
