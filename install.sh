#!/usr/bin/env bash
# amalloagent installer — builds a custom llama.cpp locally, then puts the agent on PATH.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PREFIX="${PREFIX:-$HOME/.amalloagent}"
BIN="${BIN:-$HOME/.local/bin}"
mkdir -p "$PREFIX" "$BIN"

echo "==> deps"
need() { command -v "$1" >/dev/null || MISSING+=" $1"; }
MISSING=""
for c in git cmake python3 tmux curl; do need "$c"; done
if [ -n "$MISSING" ]; then
  echo "install these first:$MISSING  (e.g. sudo apt install$MISSING build-essential)"; exit 1
fi

echo "==> build custom llama.cpp (the local cpp brain)"
if [ ! -d "$PREFIX/llama.cpp" ]; then
  git clone --depth 1 https://github.com/ggerganov/llama.cpp "$PREFIX/llama.cpp"
fi
CUDA_FLAG="-DGGML_CUDA=OFF"
command -v nvcc >/dev/null && CUDA_FLAG="-DGGML_CUDA=ON" && echo "   (CUDA detected -> GPU build)"
cmake -S "$PREFIX/llama.cpp" -B "$PREFIX/llama.cpp/build" $CUDA_FLAG -DLLAMA_CURL=OFF >/dev/null
cmake --build "$PREFIX/llama.cpp/build" --config Release -j --target llama-server llama-quantize
ln -sf "$PREFIX/llama.cpp/build/bin/llama-server"   "$BIN/llama-server"
ln -sf "$PREFIX/llama.cpp/build/bin/llama-quantize" "$BIN/llama-quantize"

echo "==> install agent + hub"
ln -sf "$HERE/bin/amalloagent" "$BIN/amalloagent"
ln -sf "$HERE/hub.py"          "$PREFIX/hub.py"
cat > "$BIN/amalloagent-hub" <<EOF
#!/usr/bin/env bash
exec python3 "$PREFIX/hub.py"
EOF
chmod +x "$BIN/amalloagent-hub"

echo
echo "done. put your GGUFs in ~/models, then:"
echo "  amalloagent-hub &                       # sovereign model hub on :11435 (llama.cpp)"
echo "  amalloagent \"build a flask app and run it\"   # agent codes in a real tmux terminal"
echo "  tmux attach -t amalloagent              # watch it work"
echo "(ensure $BIN is on your PATH)"
