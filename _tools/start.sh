#!/bin/bash
# Downloads uv (inside _tools) and starts the installer with a Python that uv manages.
# Nothing is installed in the system. Works with the bash 3.2 of macOS.
TOOLS="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)" || exit 1
fail() { printf '    [ERROR] %s\n' "$1" >&2; exit 1; }

export UV_CACHE_DIR="$TOOLS/uv-cache" UV_PYTHON_INSTALL_DIR="$TOOLS/uv-python" UV_NO_CONFIG=1 UV_PYTHON_INSTALL_BIN=0
unset PYTHONHOME PYTHONPATH VIRTUAL_ENV CONDA_PREFIX

[ "$(uname -s)" = Darwin ] || fail "macOS only / Solo para macOS"
# not "uname -m": it says x86_64 in a terminal opened with Rosetta
[ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = 1 ] ||
    fail "An Apple silicon Mac (M1 or newer) is needed: PyTorch no longer supports Intel Macs / Hace falta un Mac con chip Apple (M1 o posterior): PyTorch ya no es compatible con los Mac Intel"
version="$(sw_vers -productVersion)"
[ "${version%%.*}" -ge 14 ] || fail "macOS 14 or newer is needed (this is $version) / Hace falta macOS 14 o superior (este es $version)"

# exFAT drives do not support links or programs
probe="$TOOLS/.probe.$$"
ln -s start.sh "$probe" 2>/dev/null && [ -L "$probe" ] ||
    fail "Cannot create links in this folder. Use an APFS drive, not exFAT / No se pueden crear enlaces en esta carpeta. Usa un disco APFS, no exFAT"
rm -f "$probe"

download_uv() {
    local url="https://github.com/astral-sh/uv/releases/latest/download/uv-aarch64-apple-darwin.tar.gz" tmp code=1
    echo "    uv: $url"
    tmp="$(mktemp -d "$TOOLS/uv_tmp.XXXXXX")" || fail "Cannot write in / No se puede escribir en $TOOLS"
    curl -fL --retry 3 --progress-bar -o "$tmp/uv.tar.gz" "$url" &&
        tar -xzf "$tmp/uv.tar.gz" -C "$tmp" --strip-components=1 && "$tmp/uv" --version &&
        mkdir -p "$TOOLS/uv" && mv -f "$tmp/uv" "$TOOLS/uv/uv" && code=0
    rm -rf "$tmp"
    return $code
}

if ! "$TOOLS/uv/uv" --version >/dev/null 2>&1; then
    download_uv || fail "uv could not be installed / No se pudo instalar uv"
elif [ "$1" = update ]; then
    download_uv || echo "    [!] uv was not updated / uv no se actualizo"
fi

if [ "$1" = edit ]; then
    py="$TOOLS/../python_embeded/bin/python3"
    [ -x "$py" ] && [ -f "$TOOLS/../ComfyUI/main.py" ] || fail "Run 1_install.sh first / Ejecuta antes 1_install.sh"
    shift
    exec "$py" -s "$TOOLS/editor.py" "$@"
fi
script=installer.py
if [ "$1" = extra ]; then script=extra.py; shift; fi
exec "$TOOLS/uv/uv" run --no-project --managed-python --python 3.13 python -s "$TOOLS/$script" "$@"
