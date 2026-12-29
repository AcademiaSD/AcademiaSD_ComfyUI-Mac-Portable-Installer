"""Extra tools for the portable ComfyUI by AcademiaSD (same file for Linux and Mac)
https://www.youtube.com/@Academia_SD

Started by start.sh:  extra.py [--node-url URL | --install-mcp] [--yes] [--lang en|es]
    1. installs (or updates) a custom node from the URL of its repository
    2. installs (or updates) comfy-mcp, the official MCP server of ComfyUI, for AI agents
"""
import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

import installer
from installer import BASE, COMFY, PY, TOOLS, UV, Stop, T, ask, banner, build, err, info, ok, output, read, run, say, step, uv_pip, warn, write

LANG_FILE = os.path.join(TOOLS, "editor_lang.txt")   # language chosen in the editors or in this menu
MCP = os.path.join(TOOLS, "mcp")
MCP_ENV = os.path.join(MCP, "env")
MCP_PY = os.path.join(MCP_ENV, "bin", "python")
MCP_START = os.path.join(TOOLS, "mcp_start.py")
URL = "http://127.0.0.1:8765/mcp"


def prompt(text):
    """None when there is nobody to answer"""
    try:
        return input("    %s: " % text).strip()
    except EOFError:
        return None


# ---------------------------------------------------------------- custom nodes
def parse_url(text):
    """https://github.com/owner/repo | .../repo.git | .../repo/tree/branch | github.com/owner/repo -> (url, name, branch)"""
    text = re.sub(r"[?#].*$", "", re.sub(r"^git\s+clone\s+", "", text.strip().strip("\"'<>").strip()))
    m = re.fullmatch(r"(?:https?://)?(?:www\.)?([A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z]{2,})/([A-Za-z0-9_][A-Za-z0-9_.-]*)/([A-Za-z0-9_.-]+?)(?:\.git)?"
                     r"(?:/tree/([A-Za-z0-9_][A-Za-z0-9_./-]*?))?/*", text)
    if not m or not m[3].strip("."):
        return None
    return "https://%s/%s/%s.git" % m.group(1, 2, 3), m[3], m[4]


def wait_closed():
    while installer.running_comfyui():
        warn(T("ComfyUI is open. Close it to install the packages of the node.", "ComfyUI esta abierto. Cierralo para instalar los paquetes del nodo."))
        answer = None if installer.OPT.yes else prompt(T("Press Enter when it is closed (S = skip the packages)", "Pulsa Enter cuando este cerrado (S = saltar los paquetes)"))
        if answer is None or answer.lower().startswith("s"):
            return False
    return True


def node_requirements(folder):
    requirements, setup = os.path.join(folder, "requirements.txt"), os.path.join(folder, "install.py")
    if not os.path.isfile(requirements) and not os.path.isfile(setup):
        ok(T("This node needs no extra packages", "Este nodo no necesita paquetes extra"))
        return True
    if not wait_closed():
        warn(T("Packages not installed: run this option again with ComfyUI closed.", "Paquetes sin instalar: repite esta opcion con ComfyUI cerrado."))
        return False
    good = True
    if os.path.isfile(requirements):
        step(T("Installing the packages of the node", "Instalando los paquetes del nodo"))
        with tempfile.TemporaryDirectory() as tmp:
            # nodes must not replace the PyTorch chosen by the installer
            overrides = os.path.join(tmp, "torch_versions.txt")
            code = "import importlib.metadata as m\nfor n in ('torch','torchvision','torchaudio'):\n    try: print(n+'=='+m.version(n))\n    except m.PackageNotFoundError: pass"
            write(overrides, (output([PY, "-s", "-c", code]) or "") + "\n")
            if not uv_pip("install", "-r", requirements, "--overrides", overrides, must=False):
                warn(T("They could not be installed together. Trying one by one...", "No se pudieron instalar juntos. Probando uno a uno..."))
                for line in read(requirements).lstrip("\ufeff").splitlines():
                    line = re.sub(r"(^|\s)#.*$", "", line).strip()
                    if not line or line.startswith("-"):
                        continue
                    if uv_pip("install", "--overrides", overrides, "--only-binary", ":all:", line, quiet=True, must=False) or build(line, overrides, tmp):
                        ok(line)
                    else:
                        err(line)
                        good = False
    if os.path.isfile(setup):
        step(T("Running install.py of the node", "Ejecutando install.py del nodo"))
        if not run([PY, "-s", "install.py"], cwd=folder):
            err("install.py")
            good = False
    return good


def install_node(text):
    parsed = parse_url(text)
    if not parsed:
        err(T("That is not the URL of a repository. Example: ", "Eso no es la URL de un repositorio. Ejemplo: ") + "https://github.com/AcademiaSD/comfyui_AcademiaSD")
        return False
    url, name, branch = parsed
    if name.lower() == "comfyui-manager":
        ok(T("ComfyUI-Manager is already built into this ComfyUI.", "ComfyUI-Manager ya viene integrado en este ComfyUI."))
        return True
    nodes = os.path.join(COMFY, "custom_nodes")
    # on Linux "Node" and "node" are different folders, but it is the same custom node
    name = next((n for n in sorted(os.listdir(nodes)) if n.lower() == name.lower()), name)
    folder = os.path.join(nodes, name)
    for disabled in (folder + ".disabled", os.path.join(nodes, ".disabled", name)):
        if os.path.exists(disabled):
            warn("%s: %s" % (T("This node is installed but disabled. Enable it from the Manager", "Este nodo esta instalado pero desactivado. Activalo desde el Manager"), disabled))
            return False
    if os.path.lexists(folder):
        if not os.path.exists(os.path.join(folder, ".git")):
            warn("%s: %s" % (T("The folder already exists and was not installed with git, it is not touched", "La carpeta ya existe y no se instalo con git, no se toca"), folder))
            return False
        warn(T("%s is already installed.", "%s ya esta instalado.") % name)
        if not ask(T("Update it?", "Actualizarlo?")):
            return True
        if not run(["git", "-C", folder, "pull", "--ff-only"]):
            err(T("It could not be updated (it may have local changes). Nothing was lost.", "No se pudo actualizar (quiza tiene cambios locales). No se ha perdido nada."))
            return False
    else:
        step("%s %s" % (T("Downloading", "Descargando"), url))
        if not run(["git", "clone", "--recursive", *(["--branch", branch] if branch else []), url, folder]):
            err(T("Download failed: check the URL (private repositories are not supported).", "Fallo la descarga: revisa la URL (no admite repositorios privados)."))
            return False
        if not os.path.exists(os.path.join(folder, "__init__.py")):
            warn(T("This repository has no __init__.py: it may not be a ComfyUI node.", "Este repositorio no tiene __init__.py: puede que no sea un nodo de ComfyUI."))
    good = node_requirements(folder)
    say("")
    if good:
        ok(T("%s is ready. Restart ComfyUI to use it.", "%s esta listo. Reinicia ComfyUI para usarlo.") % name)
    else:
        warn(T("%s was downloaded, but some of its packages are missing.", "%s se ha descargado, pero le faltan paquetes.") % name)
    return good


# ---------------------------------------------------------------- MCP
RUN_MCP = """#!/bin/bash
# MCP server of ComfyUI for AI agents that ask for a URL - AcademiaSD
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
echo "ComfyUI MCP   URL: %s   (Streamable HTTP, no user, no password, only this computer)"
echo "Start ComfyUI too with ./run_comfyui.sh / Inicia tambien ComfyUI con ./run_comfyui.sh"
echo "Ctrl+C: stop / parar"
exec _tools/mcp/env/bin/python _tools/mcp_start.py --http
""" % URL


def install_mcp():
    step(T("Installing the official ComfyUI MCP (comfy-mcp)", "Instalando el MCP oficial de ComfyUI (comfy-mcp)"))
    if any("mcp_start.py" in line and TOOLS in line or "_tools/mcp_start.py --http" in line for line in (output(["ps", "-axww", "-o", "command="]) or "").splitlines()):
        warn(T("The MCP is being used. Close your AI agent (and the MCP server) and try again.", "El MCP se esta usando. Cierra tu agente de IA (y el servidor MCP) y vuelve a intentarlo."))
        return False
    os.makedirs(MCP, exist_ok=True)
    # its own environment: it needs other versions of some packages of ComfyUI.
    # It has absolute paths, so it is created again if the folder was moved or copied
    place = os.path.join(MCP, "folder.txt")
    if read(place).strip() != BASE or output([MCP_PY, "-c", "print(1)"]) != "1":
        if not run([UV, "venv", "--clear", "--python", PY, MCP_ENV]):
            err("uv venv")
            return False
    if not run([UV, "pip", "install", "-U", "--python", MCP_PY, "comfy-mcp", "comfy-cli>=1.14.0"]):
        err(T("The MCP could not be installed.", "No se pudo instalar el MCP."))
        return False
    write(place, BASE + "\n")
    info(T("Testing the MCP...", "Probando el MCP..."))
    answer = output([MCP_PY, MCP_START, "--check"])
    if not answer:
        err(T("The MCP does not answer.", "El MCP no responde."))
        return False
    ok(answer)
    write(os.path.join(BASE, "run_mcp_server.sh"), RUN_MCP, executable=True)
    show_data()
    return True


def show_data():
    command = "%s %s" % (shlex.quote(MCP_PY), shlex.quote(MCP_START))
    config = json.dumps({"mcpServers": {"comfyui": {"command": MCP_PY, "args": [MCP_START]}}}, indent=2, ensure_ascii=False)
    text = "\n".join([
        T("CONNECT YOUR AI AGENT TO COMFYUI (MCP)", "CONECTA TU AGENTE DE IA CON COMFYUI (MCP)"),
        "=" * 69,
        T("ComfyUI must be open (./run_comfyui.sh). Choose ONE of these ways, restart the agent and ask it:",
          "ComfyUI tiene que estar abierto (./run_comfyui.sh). Elige UNA de estas formas, reinicia el agente y pidele:"),
        T('"Check that my ComfyUI is running and list my models"', '"Comprueba que mi ComfyUI funciona y dime que modelos tengo"'),
        "", "A) Claude Code", "claude mcp add --scope user comfyui -- " + command,
        "", "B) Codex", "codex mcp add comfyui -- " + command,
        "", "C) Claude Desktop, Cursor, Windsurf, Cline, LM Studio... " + T("(add it to its MCP JSON file)", "(anadelo a su archivo JSON de MCP)"), config,
        "", "D) " + T("Agents that ask for a URL: start ./run_mcp_server.sh first", "Agentes que piden una URL: inicia antes ./run_mcp_server.sh"),
        T("Type      ", "Tipo      ") + ": Streamable HTTP",
        "URL       : " + URL,
        "IP        : 127.0.0.1",
        T("Port      ", "Puerto    ") + ": 8765",
        T("User      : (none)", "Usuario   : (ninguno)"),
        T("Password  : (none)", "Contrasena: (ninguna)"),
        "", T("The MCP has no password, so it only accepts connections from this computer.", "El MCP no tiene contrasena, por eso solo acepta conexiones de este equipo."),
        T("If you move or rename this folder, run this option again.", "Si mueves o renombras esta carpeta, repite esta opcion."), ""])
    path = os.path.join(MCP, "MCP_connection.txt")
    write(path, text)
    say("\n" + text)
    ok("%s %s" % (T("Saved in", "Guardado en"), path))


# ---------------------------------------------------------------- menu
def menu():
    while True:
        say("\n    1. " + T("Install a custom node from its URL", "Instalar un custom node con su URL"))
        say("    2. " + T("Install / update the ComfyUI MCP (control ComfyUI from an AI agent)", "Instalar / actualizar el MCP de ComfyUI (controlar ComfyUI desde un agente de IA)"))
        say("    3. " + T("Cambiar a español", "Switch to English"))
        say("    0. " + T("Exit", "Salir") + "\n")
        option = prompt(T("Option", "Opcion"))
        if option in (None, "0"):
            return
        if option == "1":
            info(T("Custom nodes run code on your computer: install only those you trust.", "Los custom nodes ejecutan codigo en tu equipo: instala solo los que sean de confianza."))
            url = prompt(T("URL of the node (Enter = back)", "URL del nodo (Enter = volver)"))
            if url:
                install_node(url)
        elif option == "2":
            install_mcp()
        elif option == "3":
            installer.ES = not installer.ES
            write(LANG_FILE, T("en", "es") + "\n")


def main():
    parser = argparse.ArgumentParser(prog="extra")
    parser.add_argument("--node-url", default="", help="install this custom node, without the menu")
    parser.add_argument("--install-mcp", action="store_true", help="install the MCP, without the menu")
    parser.add_argument("--yes", action="store_true", help="answer yes to every question")
    parser.add_argument("--lang", default="auto", choices=("auto", "en", "es"))
    a = parser.parse_args()
    installer.OPT.yes = a.yes
    system = next((os.environ[k] for k in ("LC_ALL", "LC_MESSAGES", "LANG") if os.environ.get(k)), "")
    lang = a.lang if a.lang != "auto" else read(LANG_FILE).strip() or system
    installer.ES = lang.startswith("es")
    try:
        banner(T("Extra tools", "Herramientas extra"))
        if not os.path.exists(PY) or not os.path.exists(os.path.join(COMFY, "main.py")):
            raise Stop(T("ComfyUI is not installed here. Run 1_install.sh first.", "ComfyUI no esta instalado aqui. Ejecuta antes 1_install.sh."))
        installer.set_environment()
        os.environ["GCM_INTERACTIVE"] = "never"
        installer.check_git()
        if a.node_url:
            return 0 if install_node(a.node_url) else 1
        if a.install_mcp:
            return 0 if install_mcp() else 1
        menu()
        return 0
    except Stop as e:
        err(str(e))
    except KeyboardInterrupt:
        print()
        err(T("Cancelled", "Cancelado"))
    return 1


if __name__ == "__main__":
    sys.exit(main())
