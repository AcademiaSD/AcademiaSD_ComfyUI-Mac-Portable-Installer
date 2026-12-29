#!/bin/bash
# Tests for GitHub Actions: test.sh install|convert|generate
set -eu
trap 'echo "::error::test.sh $1, line $LINENO"' ERR
SRC="$(cd "$(dirname "$0")/.." && pwd)"; LOGS="$RUNNER_TEMP/logs"; DIR="$RUNNER_TEMP/AI test/Comfy portable"; PORT=8199
mkdir -p "$LOGS" "$DIR"
copy() { cp -R "$SRC"/*.sh "$SRC/_tools" "$1/"; }
title() { printf '\n######## %s\n' "$*"; }
start() { # name, options...
    local name="$1" i; shift
    ./run_comfyui.sh --port $PORT --disable-auto-launch "$@" > "$LOGS/$name.log" 2>&1 & SERVER=$!
    for i in $(seq 120); do curl -sf http://127.0.0.1:$PORT/system_stats > "$LOGS/$name.json" && return 0; kill -0 $SERVER 2>/dev/null || break; sleep 1; done
    tail -40 "$LOGS/$name.log"; return 1
}
stop() { kill $SERVER; wait $SERVER 2>/dev/null || true; }
client() { python_embeded/bin/python3 -s "$SRC/.github/client.py" $PORT "$@"; }

sw_vers; sysctl -n machdep.cpu.brand_string hw.memsize; df -h "$RUNNER_TEMP" | tail -1

if [ "$1" = install ]; then
    copy "$DIR"; cd "$DIR"
    title install; bash 1_install.sh --yes
    title "extra tools: a custom node, twice, a wrong URL and the menu"
    bash 5_extra_tools.sh --yes --node-url https://github.com/AcademiaSD/comfyui_AcademiaSD
    bash 5_extra_tools.sh --yes --lang es --node-url https://github.com/AcademiaSD/comfyui_AcademiaSD.git | tee "$LOGS/node.log"; grep -q "ya esta instalado" "$LOGS/node.log"
    test -f ComfyUI/custom_nodes/comfyui_AcademiaSD/__init__.py
    if bash 5_extra_tools.sh --yes --node-url https://github.com/a; then echo "IT SHOULD FAIL"; exit 1; fi
    printf '3\n1\nx\n3\n0\n' | bash 5_extra_tools.sh --lang en | tee "$LOGS/menu.log"; grep -q "Eso no es la URL" "$LOGS/menu.log"
    title "start, buttons and a small workflow"; start start; client check; client image
    title "the conversion refuses while ComfyUI runs"
    if bash 4_convert_old_comfyui.sh --yes > "$LOGS/busy.log"; then echo "NOT DETECTED"; exit 1; fi; tail -1 "$LOGS/busy.log"; stop
    title "models folder replaced by a link, then update"
    mkdir -p "$RUNNER_TEMP/drive"; mv ComfyUI/models "$RUNNER_TEMP/drive/models"; ln -s "$RUNNER_TEMP/drive/models" ComfyUI/models; echo M > ComfyUI/models/loras/m.safetensors
    git -C ComfyUI reset -q --hard HEAD~3 2>/dev/null || true
    rm -rf ComfyUI/models; ln -s "$RUNNER_TEMP/drive/models" ComfyUI/models
    bash update_comfyui.sh --yes --lang es
    test -L ComfyUI/models; test "$(git -C ComfyUI rev-parse HEAD)" = "$(git -C ComfyUI rev-parse origin/master)"
    title editors; bash 3_launch_options.sh --no-browser > "$LOGS/editor.log" 2>&1 & sleep 4
    python_embeded/bin/python3 -s "$SRC/.github/client.py" editor "$LOGS/editor.log" "$RUNNER_TEMP/drive"
    cat _tools/launch_args.txt ComfyUI/extra_model_paths.yaml
    title "start with the saved options, from the double click launcher"
    printf -- '--port\n%s\n' $PORT >> _tools/launch_args.txt; sed -i '' '/^--auto-launch$/d' _tools/launch_args.txt
    "$PWD/ComfyUI.command" > "$LOGS/command.log" 2>&1 & SERVER=$!
    for i in $(seq 60); do curl -sf http://127.0.0.1:$PORT/system_stats >/dev/null && break; sleep 1; done
    client check
    title "MCP for AI agents, by command and by URL"; bash 5_extra_tools.sh --yes --install-mcp; client mcp; stop
elif [ "$1" = convert ]; then
    mkdir -p "$RUNNER_TEMP/tmp"; copy "$RUNNER_TEMP/tmp"; cp -R "$RUNNER_TEMP/tmp/." "$DIR/"; cd "$DIR"
    title "old installation: ZIP, venv with numpy 1.x, linked models"
    curl -sfL https://github.com/Comfy-Org/ComfyUI/archive/refs/heads/master.tar.gz | tar -xz; mv ComfyUI-master ComfyUI
    mkdir -p _tools/uv; curl -sfL https://github.com/astral-sh/uv/releases/latest/download/uv-aarch64-apple-darwin.tar.gz | tar -xz -C _tools/uv --strip-components=1
    _tools/uv/uv venv -q --managed-python --python 3.12 ComfyUI/venv
    _tools/uv/uv pip install -q --python ComfyUI/venv/bin/python numpy==1.26.4 colour-science==0.4.4 simpleeval==0.9.13
    mv ComfyUI/models "$RUNNER_TEMP/old_models"; ln -s "$RUNNER_TEMP/old_models" ComfyUI/models; echo M > ComfyUI/models/checkpoints/m.safetensors
    mkdir -p ComfyUI/user/default/workflows ComfyUI/custom_nodes/good; echo '{"a":1}' > "ComfyUI/user/default/workflows/mi flujo ñ.json"; echo O > ComfyUI/output/a.png
    printf 'NODE_CLASS_MAPPINGS={}\nimport colour, simpleeval, piexif\n' > ComfyUI/custom_nodes/good/__init__.py; echo piexif > ComfyUI/custom_nodes/good/requirements.txt
    printf 'cd ComfyUI; ./venv/bin/python main.py --force-fp16\n' > ComfyUI.command
    title convert; bash 4_convert_old_comfyui.sh --yes --lang es | tee "$LOGS/convert.log"
    grep -q "Cargan todos los nodos" "$LOGS/convert.log"; test -L ComfyUI/models; test -f ComfyUI/models/checkpoints/m.safetensors
    test -f "ComfyUI/user/default/workflows/mi flujo ñ.json"; test -f ComfyUI/output/a.png; test -d _old/venv; grep -q force-fp16 ComfyUI.command.old
    python_embeded/bin/python3 -s -c "import sys,numpy; print(sys.version, numpy.__version__); assert numpy.__version__ == '1.26.4'"
    start converted; client check; client image; stop
    title "forced failure: the old Python goes back"
    echo MARK > python_embeded/MARK; printf 'import sys; sys.exit(1)\n' > main_tmp; cat ComfyUI/main.py >> main_tmp; mv main_tmp ComfyUI/main.py
    if bash 4_convert_old_comfyui.sh --yes --no-update > "$LOGS/failure.log" 2>&1; then echo "IT SHOULD FAIL"; exit 1; fi
    tail -5 "$LOGS/failure.log"; grep MARK python_embeded/MARK
else
    copy "$DIR"; cd "$DIR"; bash 1_install.sh --yes | tail -12
    curl -sfL --retry 3 -o ComfyUI/models/checkpoints/sd15.safetensors "$(cat "$SRC/.github/model_url.txt")"; ls -la ComfyUI/models/checkpoints
    title "real image on the CPU"; start cpu --cpu; client generate "$LOGS/cpu.png"; stop
    title "real image with Metal (information only: GitHub's virtual Macs may not support it)"
    if start mps && client generate "$LOGS/mps.png"; then echo "METAL WORKS"; else echo "::warning::Metal could not generate on this virtual Mac"; fi
    grep -iE "device|vram|attention|error" "$LOGS/mps.log" | head -20 || true; stop || true
fi
title "ALL OK"
