"""ComfyUI portable for macOS (Apple silicon) - installer / updater / converter by AcademiaSD
https://www.youtube.com/@Academia_SD

    <folder>/ComfyUI/          git clone of Comfy-Org/ComfyUI
    <folder>/python_embeded/   Python downloaded by uv, only for this ComfyUI
    <folder>/_tools/           this script, uv and its cache, saved options

Started by start.sh:  installer.py install|update|convert [options]
"""
import argparse
import datetime
import json
import os
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request

TOOLS = os.path.dirname(os.path.realpath(__file__))
BASE = os.path.dirname(TOOLS)
COMFY = os.path.join(BASE, "ComfyUI")
PYDIR = os.path.join(BASE, "python_embeded")
PY = os.path.join(PYDIR, "bin", "python3")
UV = os.path.join(TOOLS, "uv", "uv")
PROFILE = os.path.join(TOOLS, "profile.json")
ARGS_FILE = os.path.join(TOOLS, "launch_args.txt")
ENV_FILE = os.path.join(TOOLS, "launch_env.txt")
HELPER = os.path.join(TOOLS, "convert_env.py")
REPO = "https://github.com/Comfy-Org/ComfyUI.git"
USER_DIRS = ("models", "custom_nodes", "input", "output", "user")

OPT = argparse.Namespace(gpu="auto", yes=False, no_update=False, old_env="")
ES = False


# ---------------------------------------------------------------- output
def T(en, es):
    return es if ES else en


def color(code, text):
    return "\033[%sm%s\033[0m" % (code, text) if sys.stdout.isatty() else text


class Log:
    """copies the messages to a file (conversion)"""
    file = None


def say(text, code=None):
    print(color(code, text) if code else text, flush=True)
    if Log.file:
        Log.file.write(text + "\n")
        Log.file.flush()


def step(t): say("\n==> " + t, "36")
def info(t): say("    " + t)
def ok(t): say("    [OK] " + t, "32")
def warn(t): say("    [!] " + t, "33")
def err(t): say("    [ERROR] " + t, "31")


def banner(text, code="35"):
    line = "=" * 60
    say("\n%s\n  %s\n%s" % (line, text, line), code)


class Stop(Exception):
    """an error that ends the program (a conversion is undone)"""


def ask(question, default=True, timeout=0):
    """timeout 0 = waits for the answer"""
    text = "    %s [%s] " % (question, T("Y/n", "S/n") if default else T("y/N", "s/N"))
    if OPT.yes:
        info("%s -> %s" % (text.strip(), T("yes", "si")))
        return True
    if not sys.stdin.isatty():
        info("%s -> %s" % (text.strip(), T("yes", "si") if default else "no"))
        return default
    if timeout:
        text += "(%ds) " % timeout
    print(text, end="", flush=True)
    if timeout and not select.select([sys.stdin], [], [], timeout)[0]:
        print()
        return default
    answer = sys.stdin.readline().strip().lower()
    return answer[0] in "ys" if answer else default


# ---------------------------------------------------------------- commands
def run(cmd, quiet=False, **kw):
    if quiet:
        kw.update(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return subprocess.run(cmd, stdin=subprocess.DEVNULL, **kw).returncode == 0


def output(cmd, **kw):
    """text printed by a command, None if it fails or does not exist"""
    try:
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace", **kw)
    except OSError:
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def git(*args, quiet=False):
    return run(["git", "-C", COMFY, *args], quiet=quiet)


def git_out(*args):
    return output(["git", "-C", COMFY, *args])


def uv_pip(*args, what="", quiet=False, must=True):
    if not quiet:
        info("uv pip " + " ".join(args))
    good = run([UV, "pip", args[0], "--python", PY, *args[1:]], quiet=quiet)
    if not good and must:
        raise Stop("%s %s" % (T("Failed to install", "Fallo al instalar"), what or args[-1]))
    return good


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def write(path, text, executable=False):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    if executable:
        os.chmod(path, 0o755)


def site_packages(env):
    """site-packages folder of a Python or venv, and its version ("3.12")"""
    lib = os.path.join(env, "lib")
    try:
        names = sorted(n for n in os.listdir(lib) if re.fullmatch(r"python3\.\d+", n))
    except OSError:
        return None, ""
    for name in reversed(names):
        path = os.path.join(lib, name, "site-packages")
        if os.path.isdir(path):
            return path, name[6:]
    return None, ""


def set_environment():
    os.environ["PATH"] = os.pathsep.join([os.path.join(PYDIR, "bin"), os.path.dirname(UV), os.environ.get("PATH", "")])
    os.environ.update({
        "UV_CACHE_DIR": os.path.join(TOOLS, "uv-cache"),
        "GIT_TERMINAL_PROMPT": "0",
        # folders copied from another PC: avoid git's "dubious ownership" error
        "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "safe.directory", "GIT_CONFIG_VALUE_0": "*",
        "PYTHONIOENCODING": "utf-8",
    })


# ---------------------------------------------------------------- git (the only program needed from the system)
def check_git():
    step(T("Checking Git", "Comprobando Git"))
    # /usr/bin/git always exists, but without Apple's tools it only opens a window to install them
    path = shutil.which("git")
    if path and (path != "/usr/bin/git" or run(["xcode-select", "-p"], quiet=True)):
        version = output(["git", "--version"])
        if version:
            ok(version)
            return
    warn(T("Git is not installed. ComfyUI and its Manager need it.", "Git no esta instalado. ComfyUI y su Manager lo necesitan."))
    # opens a window of macOS: never without asking, not even with --yes
    if sys.stdin.isatty() and not OPT.yes and ask(T("Open Apple's window to install its command line tools (they include Git)?",
                                                    "Abrir la ventana de Apple para instalar sus herramientas de linea de comandos (incluyen Git)?")):
        run(["xcode-select", "--install"])
        raise Stop(T("When that installation finishes, run this script again.", "Cuando termine esa instalacion, vuelve a ejecutar este script."))
    raise Stop("%s:\n      xcode-select --install" % T("Install Git with this command and try again", "Instala Git con este comando y vuelve a intentarlo"))


# ---------------------------------------------------------------- GPU
def sysctl(name):
    return output(["sysctl", "-n", name]) or ""


def memory_gb():
    return int(sysctl("hw.memsize") or 0) / 2**30


def gpu_plan(gpu=None):
    """the GPU is part of the Apple chip and uses the memory of the system"""
    kind = gpu or OPT.gpu
    return {"vendor": "cpu" if kind == "cpu" else "mps", "name": "%s, %d GB" % (sysctl("machdep.cpu.brand_string") or "Apple", round(memory_gb())), "python": "3.13", "note": ""}


def torch_spec(plan):
    # the normal packages of PyPI include Metal (MPS)
    return {"args": ["torch", "torchvision", "torchaudio"], "build": "CPU" if plan["vendor"] == "cpu" else "Metal (MPS)", "label": "PyTorch"}


# ---------------------------------------------------------------- Python
def install_python(version):
    step(T("Installing portable Python %s (downloaded by uv)", "Instalando Python %s portable (descargado por uv)") % version)
    current = output([PY, "-s", "-c", "import sys;print('%d.%d' % sys.version_info[:2])"]) if os.path.exists(PY) else None
    if current != version:
        if os.path.lexists(PYDIR):
            backup = "%s_old_%s" % (PYDIR, datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
            os.rename(PYDIR, backup)   # never deleted
            warn("python_embeded -> " + os.path.basename(backup))
        tmp = tempfile.mkdtemp(prefix="python_tmp.", dir=TOOLS)
        try:
            if not run([UV, "python", "install", version, "--install-dir", tmp, "--no-bin"]):
                raise Stop(T("uv could not download Python.", "uv no pudo descargar Python."))
            source = next((p for p in (os.path.join(tmp, n) for n in sorted(os.listdir(tmp)) if re.match(r"cpython-\d+\.\d+\.\d+", n)) if not os.path.islink(p)), None)
            if not source:
                raise Stop("Python folder not found after uv install.")
            os.rename(source, PYDIR)
            # uv writes the install folder in these files; packages compiled later read it
            lib = os.path.join(PYDIR, "lib")
            for folder, _, files in os.walk(lib):
                for name in files:
                    if name.startswith("_sysconfigdata") and name.endswith(".py") or name.endswith(".pc"):
                        path = os.path.join(folder, name)
                        text = read(path)
                        if source in text and not os.path.islink(path):
                            write(path, text.replace(source, PYDIR))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    # it is our own Python, not the one of the system: pip may install here
    for folder, _, files in os.walk(os.path.join(PYDIR, "lib")):
        if "EXTERNALLY-MANAGED" in files:
            os.remove(os.path.join(folder, "EXTERNALLY-MANAGED"))
            break
    uv_pip("install", "-U", "pip", "setuptools", "wheel", "uv", what="pip", quiet=True)
    ok("python_embeded: Python %s" % output([PY, "-s", "-c", "import platform;print(platform.python_version())"]))


# ---------------------------------------------------------------- PyTorch
TORCH_TEST = """
import json, torch
r = {"version": torch.__version__, "gpu": False, "name": "", "error": ""}
try:
    if torch.backends.mps.is_available():
        r["name"] = "Metal (MPS)"
        r["gpu"] = float((torch.ones(8, 8, device="mps") @ torch.ones(8, 8, device="mps")).sum()) == 512.0
except Exception as e:
    r["error"] = str(e).strip().splitlines()[0] if str(e).strip() else repr(e)
print(json.dumps(r))
"""


def torch_info():
    text = output([PY, "-s", "-c", TORCH_TEST], env={**os.environ, **launch_env()})
    try:
        return json.loads(text.splitlines()[-1])
    except (AttributeError, IndexError, ValueError):
        return None


def launch_env():
    """variables that run_comfyui.sh sets (KEY=value lines)"""
    return dict(l.split("=", 1) for l in read(ENV_FILE).splitlines() if re.match(r"\w+=", l))


def install_torch(plan, spec, upgrade=False):
    step("%s %s" % (T("Installing", "Instalando"), spec["label"]))
    info(T("Please wait...", "Espera por favor..."))
    uv_pip("install", *(["-U"] if upgrade else []), *spec["args"], what="PyTorch")
    result = torch_info()
    if not result:
        raise Stop(T("PyTorch does not load.", "PyTorch no carga."))
    if plan["vendor"] != "cpu" and not result["gpu"]:
        warn(T("PyTorch %s is installed but it cannot use the GPU (Metal). %s",
               "PyTorch %s esta instalado pero no puede usar la GPU (Metal). %s") % (result["version"], result["error"]))
    else:
        ok("PyTorch %s %s" % (result["version"], result["name"] if plan["vendor"] != "cpu" else "CPU"))


def save_profile(plan, spec):
    write(PROFILE, json.dumps({**plan, "torch": spec["label"], "date": datetime.datetime.now().isoformat(timespec="seconds")}, indent=1) + "\n")


def read_profile():
    try:
        return json.loads(read(PROFILE))
    except ValueError:
        return None


# ---------------------------------------------------------------- ComfyUI
def install_requirements():
    step(T("Installing the requirements of ComfyUI", "Instalando los requisitos de ComfyUI"))
    uv_pip("install", "-r", os.path.join(COMFY, "requirements.txt"), what="requirements.txt")
    step(T("Installing ComfyUI-Manager (built-in, classic interface)", "Instalando ComfyUI-Manager (integrado, interfaz clasica)"))
    manager = os.path.join(COMFY, "manager_requirements.txt")
    if os.path.exists(manager):
        uv_pip("install", "-r", manager, what="manager_requirements.txt")
    else:
        warn("manager_requirements.txt?")


def install_manager_button():
    folder = os.path.join(COMFY, "custom_nodes", "AcademiaSD_ManagerButton")
    os.makedirs(os.path.join(folder, "js"), exist_ok=True)
    write(os.path.join(folder, "__init__.py"),
          "# AcademiaSD - adds to the top bar the classic ComfyUI-Manager buttons that the new frontend hides\n"
          'WEB_DIRECTORY = "./js"\nNODE_CLASS_MAPPINGS = {}\nNODE_DISPLAY_NAME_MAPPINGS = {}\n'
          '__all__ = ["WEB_DIRECTORY", "NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]\n')
    shutil.copyfile(os.path.join(TOOLS, "manager_button.js"), os.path.join(folder, "js", "manager_button.js"))
    ok(T("Manager, Unload and Clear cache buttons added to the top bar", "Botones Manager, Unload y Clear cache anadidos a la barra superior"))


def protect_links():
    """Folders of ComfyUI replaced by links (models -> /other/drive) must survive: git would turn them
    into normal folders again, so it is told not to manage them (sparse checkout)."""
    folders = (git_out("ls-tree", "-r", "-d", "--name-only", "-z", "HEAD") or "").split("\0")
    links = [f for f in folders if f and os.path.islink(os.path.join(COMFY, f))]
    if not links:
        return
    path = os.path.join(COMFY, ".git", "info", "sparse-checkout")
    if os.path.isdir(os.path.join(COMFY, ".git")):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        active = git_out("config", "core.sparseCheckout") == "true"
        lines = read(path).splitlines() if active else ["/*"]
        lines += [l for l in ("!/%s/" % f for f in links) if l not in lines]
        write(path, "\n".join(lines) + "\n")
        git("config", "core.sparseCheckout", "true")
        git("config", "core.sparseCheckoutCone", "false")
    tracked = [f for f in (git_out("ls-files", "-z") or "").split("\0") if any(f.startswith(l + "/") for l in links)]
    if tracked:
        subprocess.run(["git", "-C", COMFY, "update-index", "-z", "--skip-worktree", "--stdin"], input="\0".join(tracked) + "\0", text=True, stdout=subprocess.DEVNULL)


def update_comfyui():
    """fast-forward to the latest master; local changes are kept in a git stash"""
    step(T("Updating ComfyUI", "Actualizando ComfyUI"))
    before = git_out("rev-parse", "--short", "HEAD")
    if not git("fetch", "origin", "master:refs/remotes/origin/master"):
        warn(T("Could not connect to GitHub; ComfyUI stays at", "No se pudo conectar con GitHub; ComfyUI se queda en") + " %s" % before)
        return
    protect_links()
    # deleted files (put_checkpoints_here...) are not a change worth keeping
    status = output(["git", "-C", COMFY, "-c", "core.quotePath=false", "status", "--porcelain", "--untracked-files=no", "-z"]) or ""
    if any(entry and not re.match(r" ?D ", entry) for entry in status.split("\0")):
        name = "AcademiaSD " + datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if not git("-c", "user.name=comfyui", "-c", "user.email=comfy@ui", "stash", "push", "-m", name):
            warn(T("Your changes in the ComfyUI code could not be set aside: not updated", "No se pudieron apartar tus cambios en el codigo de ComfyUI: no se actualiza"))
            return
        warn(T("You had changes in the ComfyUI code. They are saved: git -C ComfyUI stash list",
               "Tenias cambios en el codigo de ComfyUI. Estan guardados: git -C ComfyUI stash list"))
    exists = git_out("rev-parse", "--verify", "refs/heads/master")
    switched = git("checkout", "master") if exists else git("checkout", "-b", "master", "origin/master")
    if not switched or not git("merge", "--ff-only", "origin/master"):
        warn(T("ComfyUI could not be updated (own commits in master?); it stays at", "No se pudo actualizar ComfyUI (commits propios en master?); se queda en")
             + " %s" % git_out("rev-parse", "--short", "HEAD"))
        return
    after = git_out("rev-parse", "--short", "HEAD")
    ok("%s (%s)" % (T("Already up to date", "Ya estaba actualizado"), after) if before == after else "ComfyUI %s -> %s" % (before, after))


RUN_SH = r"""#!/bin/bash
# ComfyUI - AcademiaSD portable for macOS
# More options for one run:  ./run_comfyui.sh --listen --port 8190
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
unset PYTHONHOME PYTHONPATH VIRTUAL_ENV CONDA_PREFIX
export PATH="$PWD/python_embeded/bin:$PWD/_tools/uv:$PATH" UV_CACHE_DIR="$PWD/_tools/uv-cache"
# functions that Metal does not have yet run on the CPU instead of failing
export PYTORCH_ENABLE_MPS_FALLBACK=1

# Variables of _tools/launch_env.txt (KEY=value)
if [ -f _tools/launch_env.txt ]; then
    while IFS= read -r line; do
        case "$line" in [A-Za-z_]*=*) export "${line?}" ;; esac
    done < _tools/launch_env.txt
fi

args=(--auto-launch --enable-manager-legacy-ui@CPU@)
# Options saved with 3_launch_options.sh, one per line (they replace the ones above)
if [ -f _tools/launch_args.txt ]; then
    args=()
    while IFS= read -r line; do args+=("$line"); done < _tools/launch_args.txt
fi

final=()
for a in "${args[@]}"; do
    # connected from another computer: the browser would open in the Mac
    [ "$a" = --auto-launch ] && [ -n "$SSH_CONNECTION" ] && continue
    final+=("$a")
done
echo "ComfyUI ${final[*]} $*"
exec python_embeded/bin/python3 -s ComfyUI/main.py "${final[@]}" "$@"
"""

# created here, so macOS does not block it: it opens with a double click
RUN_COMMAND = r"""#!/bin/bash
# ComfyUI - AcademiaSD: double click to start it
exec /bin/bash "$(dirname "${BASH_SOURCE[0]}")/run_comfyui.sh"
"""


def write_launcher(plan):
    # a launcher of the user with the same name is kept
    for name in ("run_comfyui.sh", "ComfyUI.command"):
        path = os.path.join(BASE, name)
        if os.path.exists(path) and "AcademiaSD" not in read(path):
            os.rename(path, path + ".old")
            warn("%s -> %s.old" % (name, name))
    write(os.path.join(BASE, "run_comfyui.sh"), RUN_SH.replace("@CPU@", " --cpu" if plan["vendor"] == "cpu" else ""), executable=True)
    write(os.path.join(BASE, "ComfyUI.command"), RUN_COMMAND, executable=True)
    ok("run_comfyui.sh, ComfyUI.command")


def check_saved_options():
    """options that the updated ComfyUI no longer has would stop it from starting"""
    known = read(os.path.join(COMFY, "comfy", "cli_args.py"))
    gone = [a for a in read(ARGS_FILE).splitlines() if re.match(r"--[\w-]+$", a) and '"%s"' % a not in known]
    if known and gone:
        warn("%s: %s" % (T("This ComfyUI version no longer has these saved options; open 3_launch_options.sh and save again",
                           "Esta version de ComfyUI ya no tiene estas opciones guardadas; abre 3_launch_options.sh y guarda de nuevo"), " ".join(gone)))


# ---------------------------------------------------------------- modes: install / update
def show_plan(plan, spec):
    info("GPU      : " + plan["name"])
    info("Python   : %s (portable)" % plan["python"])
    info("PyTorch  : " + spec["build"])
    if plan["note"]:
        warn(plan["note"])


def free_space(need):
    free = shutil.disk_usage(BASE).free / 1e9
    if free < need:
        raise Stop(T("At least %d GB free are needed (%d GB now).", "Hacen falta al menos %d GB libres (ahora %d GB).") % (need, free))


def mode_install():
    banner(T("ComfyUI Portable Installer for Mac (uv)", "Instalador ComfyUI Portable para Mac (uv)"))
    info("%s: %s" % (T("Folder", "Carpeta"), BASE))
    if os.path.exists(COMFY) and not os.path.exists(os.path.join(COMFY, ".git")):
        raise Stop(T("The ComfyUI folder exists but it is not a git clone. Use 4_convert_old_comfyui.sh.",
                     "La carpeta ComfyUI existe pero no es un clon de git. Usa 4_convert_old_comfyui.sh."))
    if os.path.exists(COMFY) and not os.path.exists(PYDIR):
        warn(T("There is already a ComfyUI here. To keep the packages of your nodes use 4_convert_old_comfyui.sh",
               "Aqui ya hay un ComfyUI. Para conservar los paquetes de tus nodos usa 4_convert_old_comfyui.sh"))
        if not ask(T("Continue anyway?", "Continuar igualmente?"), False):
            return
    if not os.path.exists(PYDIR):
        free_space(10)
    check_git()
    set_environment()
    existing = os.path.exists(COMFY)
    if not existing:
        step(T("Downloading ComfyUI", "Descargando ComfyUI"))
        tmp = tempfile.mkdtemp(prefix="repo_tmp.", dir=TOOLS)
        try:
            if not run(["git", "clone", REPO, os.path.join(tmp, "ComfyUI")]):
                raise Stop(T("git clone failed. Check your connection.", "Fallo git clone. Revisa tu conexion."))
            os.rename(os.path.join(tmp, "ComfyUI"), COMFY)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    step(T("Your hardware", "Tu equipo"))
    plan = gpu_plan()
    spec = torch_spec(plan)
    show_plan(plan, spec)
    install_python(plan["python"])
    install_torch(plan, spec)
    if existing and not OPT.no_update:
        update_comfyui()
    install_requirements()
    install_manager_button()
    write_launcher(plan)
    save_profile(plan, spec)
    banner("%s\n  ./run_comfyui.sh   (ComfyUI.command)" % T("ComfyUI installed. Start it with:", "ComfyUI instalado. Inicialo con:"), "32")


def mode_update():
    banner(T("ComfyUI Portable Updater", "Actualizador ComfyUI Portable"))
    if not os.path.exists(PY) or not os.path.exists(os.path.join(COMFY, ".git")):
        raise Stop(T("ComfyUI is not installed here. Run 1_install.sh first.", "ComfyUI no esta instalado aqui. Ejecuta antes 1_install.sh."))
    check_git()
    set_environment()
    update_comfyui()
    install_requirements()
    install_manager_button()
    plan = gpu_plan()
    saved = read_profile()
    if saved and OPT.gpu == "auto":
        plan.update({k: saved[k] for k in ("vendor", "python") if k in saved})
    spec = torch_spec(plan)
    step(T("Checking PyTorch", "Comprobando PyTorch"))
    now = torch_info()
    # the same command as the installer, without installing: what would change?
    r = subprocess.run([UV, "pip", "install", "--python", PY, "-U", "--dry-run", *spec["args"]], stdin=subprocess.DEVNULL, capture_output=True, text=True)
    m = re.search(r"\+ torch==(\S+)", r.stdout + r.stderr)
    if m and (not now or m.group(1) != now["version"]):
        warn("PyTorch %s -> %s" % (now["version"] if now else "?", m.group(1)))
        if ask(T("Update PyTorch?", "Actualizar PyTorch?"), True, 30):
            install_torch(plan, spec, True)
    elif now:
        ok("PyTorch " + now["version"])
    write_launcher(plan)
    save_profile(plan, spec)
    check_saved_options()
    banner(T("ComfyUI updated", "ComfyUI actualizado"), "32")


# ---------------------------------------------------------------- mode: convert
# Nothing of the user is deleted: models, custom_nodes, input, output and user stay where they are and
# the old Python is MOVED to _old. If ComfyUI does not start at the end, the old Python goes back.
class Undo:
    steps = []   # (new place, original place); an empty new place = folder created by this program


def undo():
    steps, Undo.steps = Undo.steps[::-1], []
    if steps:
        warn(T("Undoing the changes: your old Python goes back to its place...", "Deshaciendo los cambios: tu Python antiguo vuelve a su sitio..."))
    for new, original in steps:
        try:
            if os.path.isdir(original) and not os.path.islink(original):
                shutil.rmtree(original)   # only what this program created
            if new:
                os.rename(new, original)
                ok(original)
        except OSError as e:
            err("%s: %s -> %s (%s)" % (T("Move it back by hand", "Muevelo a mano"), new, original, e))


def user_files():
    """relative path -> size of every file of the user"""
    found = {}
    for name in USER_DIRS:
        # models is often a link to another drive
        for folder, dirs, files in os.walk(os.path.realpath(os.path.join(COMFY, name))):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git")]
            root = os.path.realpath(os.path.join(COMFY, name))
            for f in files:
                path = os.path.join(folder, f)
                try:
                    found[os.path.join(name, os.path.relpath(path, root))] = os.lstat(path).st_size
                except OSError:
                    pass
    return found


def old_environments():
    found = []
    places = [os.path.join(COMFY, "venv"), os.path.join(COMFY, ".venv"), os.path.join(BASE, "venv"), os.path.join(BASE, ".venv"), PYDIR]
    if OPT.old_env:
        places = [os.path.abspath(os.path.expanduser(OPT.old_env)), PYDIR]
    for path in places:
        site, version = site_packages(path)
        if not site:
            continue
        names = os.listdir(site)
        torch = "torch" in names
        # next to ComfyUI there may be a venv of another program
        if os.path.dirname(path) == BASE and path != PYDIR and not torch:
            continue
        found.append({"path": path, "site": site, "version": version, "torch": torch,
                      "numpy1": any(re.match(r"numpy-1\..*\.dist-info$", n) for n in names),
                      "packages": sum(n.endswith(".dist-info") for n in names)})
    return sorted(found, key=lambda e: (e["torch"], e["packages"]), reverse=True)


def running_comfyui():
    """pids of the Python programs that run this ComfyUI"""
    pids, comfy, base = [], os.path.realpath(COMFY), os.path.realpath(BASE)
    for line in (output(["ps", "-axww", "-o", "pid=,command="]) or "").splitlines():
        pid, _, command = line.strip().partition(" ")
        if "main.py" not in command or "python" not in command.lower():
            continue
        # -Fn prints "n<folder>"
        cwd = next((l[1:] for l in (output(["lsof", "-a", "-d", "cwd", "-p", pid, "-Fn"]) or "").splitlines() if l.startswith("n")), "")
        cwd = os.path.realpath(cwd) if cwd else ""
        if any(os.path.join(p, "main.py") in command for p in (COMFY, comfy)) or cwd == comfy or cwd == base and "ComfyUI/main.py" in command:
            pids.append(pid)
    return pids


def repair_repo(old_dir):
    """ComfyUI downloaded as ZIP or with damaged git data: connects it to the official repository"""
    dot_git = os.path.join(COMFY, ".git")
    if os.path.lexists(dot_git):
        if git("rev-parse", "HEAD", quiet=True):
            return
        warn(T("The git data of ComfyUI is damaged: it is rebuilt", "Los datos de git de ComfyUI estan danados: se reconstruyen"))
        os.rename(dot_git, os.path.join(old_dir, "ComfyUI_git"))
    else:
        info(T("ComfyUI was not installed with git: it is connected to the official repository", "ComfyUI no se instalo con git: se conecta al repositorio oficial"))
    skip = set(USER_DIRS) | {"temp", "venv", ".venv"}
    for name in os.listdir(COMFY):
        if name in skip:
            continue
        source, target = os.path.join(COMFY, name), os.path.join(old_dir, "ComfyUI_code", name)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        if os.path.isdir(source) and not os.path.islink(source):
            shutil.copytree(source, target, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(source, target, follow_symlinks=False)
    tmp = tempfile.mkdtemp(prefix="repo_tmp.", dir=TOOLS)
    try:
        if not run(["git", "clone", "--no-checkout", REPO, os.path.join(tmp, "r")]):
            raise Stop(T("git clone failed. Check your connection.", "Fallo git clone. Revisa tu conexion."))
        os.rename(os.path.join(tmp, "r", ".git"), dot_git)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    protect_links()
    # writes only the files of the repository; everything else is left alone
    if not git("reset", "--hard", "HEAD"):
        raise Stop("git reset")
    ok(T("ComfyUI connected to the official repository", "ComfyUI conectado al repositorio oficial"))


def install_old_packages(old, new_version, old_dir):
    step(T("Reinstalling the Python packages you had (for your custom nodes)", "Reinstalando los paquetes de Python que tenias (para tus nodos)"))
    listing = os.path.join(old_dir, "old_packages.json")
    if not run([PY, "-s", HELPER, "scan", old["site"], listing], quiet=True):
        warn(T("The old package list could not be read.", "No se pudo leer la lista de paquetes antigua."))
        return
    packages = [p for p in json.loads(read(listing)) if not p["own"]]
    same = old["version"] == new_version
    info("%d %s | Python %s -> %s" % (len(packages), T("packages", "paquetes"), old["version"], new_version))
    newer, failed = [], []
    quiet = lambda *a: uv_pip("install", "--no-deps", *a, quiet=True, must=False)
    index = [p for p in packages if p["kind"] == "index"]
    special = [p for p in packages if p["kind"] != "index"]
    listed = os.path.join(old_dir, "packages_tmp.txt")
    # in groups: only the group with a problematic package is repeated one by one. Only ready-made packages here
    for i in range(0, len(index), 40):
        group = index[i:i + 40]
        info("%d/%d..." % (min(i + 40, len(index)), len(index)))
        write(listed, "".join("%s==%s\n" % (p["name"], p["version"]) for p in group))
        if quiet("--only-binary", ":all:", "-r", listed):
            continue
        for p in group:
            exact = "%s==%s" % (p["name"], p["version"])
            if quiet("--only-binary", ":all:", exact):
                continue
            if same:
                special.append(p)
            elif quiet("--only-binary", ":all:", p["name"]):
                newer.append(p["name"])
            elif not build(exact, None, old_dir) and not build(p["name"], None, old_dir):
                failed.append(p["name"])
    if os.path.exists(listed):
        os.remove(listed)
    for p in special:
        done = p["kind"] == "url" and quiet(p["url"])
        if not done and same and p["kind"] != "editable":
            text = output([PY, "-s", HELPER, "copy", old["site"], p["name"]]) or ""
            done = bool(re.search(r" [1-9]\d*$", text))
        if not done and p["kind"] == "git":
            done = build("%s @ %s" % (p["name"], p["url"]), None, old_dir)
        if not done and p["kind"] != "editable" and quiet("--only-binary", ":all:", p["name"]):
            done = True
            newer.append(p["name"])
        if not done:
            failed.append(p["name"])
    ok("%d/%d %s" % (len(packages) - len(failed), len(packages), T("packages installed", "paquetes instalados")))
    if newer:
        info("%s: %s" % (T("Newer version (the old one does not exist for this Python)", "Version mas nueva (la antigua no existe para este Python)"), ", ".join(newer)))
    if failed:
        warn("%s: %s" % (T("Could not be installed", "No se pudieron instalar"), ", ".join(failed)))


def build(requirement, overrides, old_dir, seconds=180):
    """installs a package that has to be compiled, a few minutes at most"""
    info("%s: %s" % (T("No ready-made version, trying to build it (3 min at most)", "Sin version ya compilada, intentando compilarla (3 min como maximo)"), requirement))
    command = [UV, "pip", "install", "--python", PY, *(["--overrides", overrides] if overrides else ["--no-deps"]),
               *(["--no-build-isolation"] if " @ git+" in requirement else []), requirement]   # these usually need the installed PyTorch
    with open(os.path.join(old_dir, "build.log"), "ab") as log:
        p = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True, env={**os.environ, "SAM2_BUILD_CUDA": "0"})
        try:
            return p.wait(seconds) == 0
        except BaseException as e:
            # the compiler runs in other processes: stop the whole group
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
            if isinstance(e, subprocess.TimeoutExpired):
                return False
            raise


def install_missing(python_changed, old_dir):
    step(T("Checking the requirements of your custom nodes", "Comprobando los requisitos de tus nodos"))
    listing = os.path.join(old_dir, "old_packages.json")
    if not os.path.exists(listing):
        write(listing, "[]")
    # nodes must not replace the PyTorch that was just installed
    overrides = os.path.join(old_dir, "torch_versions.txt")
    code = "import importlib.metadata as m\nfor n in ('torch','torchvision','torchaudio'):\n    try: print(n+'=='+m.version(n))\n    except m.PackageNotFoundError: pass"
    write(overrides, (output([PY, "-s", "-c", code]) or "") + "\n")
    tried, bad = set(), []
    for _ in range(3):
        text = output([PY, "-s", HELPER, "missing", os.path.join(COMFY, "custom_nodes"), listing, "1" if python_changed else "0"]) or ""
        lines = [l.split("\t") for l in text.splitlines() if "\t" in l]
        lines = [l for l in lines if l[0] not in tried]
        if not lines:
            break
        for requirement, origin in lines:
            tried.add(requirement)
            if uv_pip("install", "--overrides", overrides, "--only-binary", ":all:", requirement, quiet=True, must=False) or build(requirement, overrides, old_dir):
                ok("%s  (%s)" % (requirement, origin))
            else:
                bad.append("%s  (%s)" % (requirement, origin))
    if bad:
        warn(T("Could not be installed:", "No se pudieron instalar:"))
        for b in bad:
            info("  " + b)
    elif not tried:
        ok(T("Nothing missing", "No falta nada"))


def failed_nodes(text):
    return sorted({os.path.basename(p.strip()) for p in re.findall(r"\(IMPORT FAILED\):\s*(.+)", text)})


def test_start(plan, old_dir, nodes=True):
    """loads ComfyUI with the custom nodes and closes it. Returns the failed nodes, None if it did not start"""
    step(T("Test: starting ComfyUI with all your custom nodes (it closes by itself)", "Prueba: arrancando ComfyUI con todos tus nodos (se cierra solo)") if nodes
         else T("Test: starting ComfyUI without custom nodes", "Prueba: arrancando ComfyUI sin nodos personalizados"))
    path = os.path.join(old_dir, "start_test.log" if nodes else "start_test_no_nodes.log")
    command = [PY, "-s", os.path.join(COMFY, "main.py"), "--quick-test-for-ci", "--disable-auto-launch", "--enable-manager-legacy-ui"]
    command += ["--cpu"] if plan["vendor"] == "cpu" else []
    command += [] if nodes else ["--disable-all-custom-nodes"]
    good = False
    with open(path, "wb") as log:
        try:
            good = subprocess.run(command, cwd=BASE, stdin=subprocess.DEVNULL, stdout=log, stderr=log, timeout=600,
                                  env={**os.environ, "PYTORCH_ENABLE_MPS_FALLBACK": "1", **launch_env()}).returncode == 0
        except subprocess.TimeoutExpired:
            pass
    text = read(path)
    if good:
        return failed_nodes(text)
    err(T("ComfyUI did not start. Last lines:", "ComfyUI no arranco. Ultimas lineas:"))
    for line in text.rstrip().splitlines()[-15:]:
        info(line)
    return None


def mode_convert():
    banner(T("Convert / repair an old ComfyUI", "Convertir / reparar un ComfyUI antiguo"))
    if not os.path.exists(os.path.join(COMFY, "main.py")):
        layout = "\n      folder/ComfyUI/\n      folder/_tools/\n      folder/4_convert_old_comfyui.sh"
        if os.path.exists(os.path.join(BASE, "main.py")):
            raise Stop(T("These files are INSIDE the ComfyUI folder. Put them one level up:", "Estos archivos estan DENTRO de la carpeta ComfyUI. Ponlos un nivel mas arriba:") + layout)
        raise Stop(T("There is no ComfyUI folder here. Put these files next to it:", "Aqui no hay ninguna carpeta ComfyUI. Pon estos archivos a su lado:") + layout)
    if running_comfyui():
        raise Stop(T("ComfyUI is running. Close it and try again.", "ComfyUI esta abierto. Cierralo y vuelve a intentarlo."))
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    old_dir = os.path.join(BASE, "_old")
    if os.path.isdir(old_dir) and os.listdir(old_dir):
        old_dir += "_" + stamp

    step(T("Your installation", "Tu instalacion"))
    before = user_files()
    for name in USER_DIRS:
        sizes = [s for p, s in before.items() if p.startswith(name + os.sep)]
        info("%-13s %7d %s  %8.1f GB" % (name, len(sizes), T("files", "archivos"), sum(sizes) / 1e9))
    environments = old_environments()
    old = environments[0] if environments else None
    if old:
        info("Python        %s  %d %s  %s" % (old["version"], old["packages"], T("packages", "paquetes"), old["path"]))
    else:
        warn(T("No venv found: only the requirements of ComfyUI and of your nodes will be installed.", "No hay venv: solo se instalaran los requisitos de ComfyUI y de tus nodos."))
        info(T("If you use conda: 4_convert_old_comfyui.sh --old-env ~/miniconda3/envs/NAME", "Si usas conda: 4_convert_old_comfyui.sh --old-env ~/miniconda3/envs/NOMBRE"))
    plan = gpu_plan()
    if old and old["numpy1"]:
        # numpy 1.x does not exist for Python 3.13 and old nodes may not work with numpy 2
        plan["python"] = "3.12"
    spec = torch_spec(plan)
    show_plan(plan, spec)
    free_space(10)
    external = bool(OPT.old_env)
    print()
    info(T("What will be done:", "Que se va a hacer:"))
    info(T("  - models, custom nodes, inputs, outputs and workflows are NOT touched", "  - modelos, nodos, inputs, outputs y workflows NO se tocan"))
    if old and not external:
        info(T("  - the old Python is moved to %s/ (nothing is deleted)", "  - el Python antiguo pasa a %s/ (no se borra nada)") % os.path.basename(old_dir))
    info(T("  - new portable Python with uv, PyTorch and the packages of your nodes", "  - Python portable nuevo con uv, PyTorch y los paquetes de tus nodos"))
    if not OPT.no_update:
        info(T("  - ComfyUI is updated", "  - ComfyUI se actualiza"))
    if not ask(T("Continue?", "Continuar?"), False):
        return
    check_git()
    set_environment()
    os.makedirs(old_dir, exist_ok=True)

    user = os.path.join(COMFY, "user")
    size = sum(s for p, s in before.items() if p.startswith("user" + os.sep))
    if os.path.isdir(user) and size < 2e9:
        step(T("Safety copy of your settings and workflows", "Copia de seguridad de tus ajustes y workflows"))
        shutil.copytree(user, os.path.join(old_dir, "user_backup"), symlinks=True)
        ok(os.path.join(os.path.basename(old_dir), "user_backup"))
    failed_before = failed_nodes(read(os.path.join(user, "comfyui.log")))

    # from here on any error puts the old Python back
    step(T("Moving the old Python", "Moviendo el Python antiguo"))
    for e in environments:
        if e["path"] != PYDIR and (e is not old or external):
            continue
        target = os.path.join(old_dir, os.path.basename(e["path"]))
        os.rename(e["path"], target)
        Undo.steps.append((target, e["path"]))
        e["site"] = os.path.join(target, os.path.relpath(e["site"], e["path"]))
        ok("%s -> %s" % (e["path"], target))
    if os.path.lexists(PYDIR):
        # a broken python_embeded without packages
        target = os.path.join(old_dir, "python_embeded")
        os.rename(PYDIR, target)
        Undo.steps.append((target, PYDIR))
    elif not any(original == PYDIR for _, original in Undo.steps):
        Undo.steps.append(("", PYDIR))

    install_python(plan["python"])
    repair_repo(old_dir)
    install_torch(plan, spec)
    if old:
        install_old_packages(old, plan["python"], old_dir)
    install_requirements()
    if not OPT.no_update:
        update_comfyui()
        newest = torch_spec(plan)
        if newest != spec:
            spec = newest
            install_torch(plan, spec, True)
        install_requirements()
    install_missing(not old or old["version"] != plan["python"], old_dir)
    install_manager_button()

    failed_after = test_start(plan, old_dir)
    blocked = False
    if failed_after is None and test_start(plan, old_dir, nodes=False) is not None:
        blocked, failed_after = True, []   # a custom node closes ComfyUI: going back would not help
    if failed_after is None:
        raise Stop("%s: %s/start_test.log" % (T("The conversion was cancelled. Details", "Conversion cancelada. Detalles"), old_dir))
    Undo.steps.clear()
    write_launcher(plan)
    save_profile(plan, spec)

    step(T("Final check", "Comprobacion final"))
    after = user_files()
    # logs, caches and lock files come and go when ComfyUI starts
    lost = [p for p in before if p not in after and not re.search(r"(\.(lock|log|tmp|db-wal|db-shm)|\.DS_Store)$", p)]
    if lost:
        warn(T("These files are no longer there:", "Estos archivos ya no estan:"))
        for p in lost[:20]:
            info("  " + p)
    else:
        ok(T("%d files checked: models, nodes, inputs, outputs and workflows are all there", "%d archivos comprobados: modelos, nodos, inputs, outputs y workflows estan todos") % len(before))
    if blocked:
        warn(T("ComfyUI works, but one of your custom nodes closes it when starting. Move the folders of custom_nodes away one by one to find it",
               "ComfyUI funciona, pero uno de tus nodos lo cierra al arrancar. Aparta las carpetas de custom_nodes una a una para encontrarlo"))
    elif failed_after:
        warn("%s: %s" % (T("Custom nodes that do not load", "Nodos que no cargan"), ", ".join(failed_after)))
        again = [n for n in failed_after if n in failed_before]
        if again:
            info("%s: %s" % (T("They already failed before", "Ya fallaban antes"), ", ".join(again)))
    else:
        ok(T("All the custom nodes load", "Cargan todos los nodos"))
    fixed = [n for n in failed_before if n not in failed_after] if not blocked else []
    if fixed:
        ok("%s: %s" % (T("Nodes that failed before and now work", "Nodos que antes fallaban y ahora funcionan"), ", ".join(fixed)))
    # the old launchers may be in a folder with other things (even the home folder): they are only listed
    launchers = []
    for folder in (BASE, COMFY):
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if name.endswith((".sh", ".command", ".old")) and os.path.isfile(path) and os.path.getsize(path) < 100000:
                text = read(path)
                if "AcademiaSD" not in text:
                    launchers += ["%s: %s" % (os.path.relpath(path, BASE), a.strip()) for a in re.findall(r"main\.py[\"']?[ \t]+(--[^\n]+)", text)]
    if launchers:
        info(T("Options of your old launchers (you can choose them in 3_launch_options.sh):", "Opciones de tus lanzadores antiguos (puedes marcarlas en 3_launch_options.sh):"))
        for l in launchers:
            info("  " + l)
    info(T("When you have checked that everything works you can delete %s/", "Cuando compruebes que todo va bien puedes borrar %s/") % os.path.basename(old_dir))
    banner("%s\n  ./run_comfyui.sh   (ComfyUI.command)" % T("ComfyUI converted. Start it with:", "ComfyUI convertido. Inicialo con:"), "32")


# ---------------------------------------------------------------- main
def main():
    global OPT, ES
    parser = argparse.ArgumentParser(prog="installer")
    parser.add_argument("mode", choices=("install", "update", "convert"))
    parser.add_argument("--gpu", default="auto", choices=("auto", "mps", "cpu"))
    parser.add_argument("--yes", action="store_true", help="answer yes to every question")
    parser.add_argument("--no-update", action="store_true", help="do not update an existing ComfyUI")
    parser.add_argument("--old-env", default="", help="convert: folder of the old venv or conda environment")
    parser.add_argument("--lang", default="auto", choices=("auto", "en", "es"))
    OPT = parser.parse_args()
    lang = next((os.environ[k] for k in ("LC_ALL", "LC_MESSAGES", "LANG") if os.environ.get(k)), "")
    ES = OPT.lang == "es" or OPT.lang == "auto" and lang.startswith("es")
    # closing the terminal or "kill" must also undo a conversion
    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: sys.exit(1))
    if OPT.mode == "convert":
        Log.file = open(os.path.join(BASE, "convert_log.txt"), "w", encoding="utf-8")
    code = 1
    try:
        {"install": mode_install, "update": mode_update, "convert": mode_convert}[OPT.mode]()
        code = 0
    except Stop as e:
        err(str(e))
    except KeyboardInterrupt:
        print()
        err(T("Cancelled", "Cancelado"))
    finally:
        undo()   # only has steps if a conversion did not finish
        if Log.file:
            Log.file.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
