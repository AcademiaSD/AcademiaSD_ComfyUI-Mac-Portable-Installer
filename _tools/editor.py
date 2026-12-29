"""Editors of the launch options and of extra_model_paths.yaml, as a local web page - by AcademiaSD

    editor.py options|paths [--port N] [--no-browser]

Only this computer can open the page (127.0.0.1 and a random key in the address).
"""
import argparse
import datetime
import hmac
import http.server
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import threading
import webbrowser

import installer
from installer import ARGS_FILE, BASE, COMFY, PY, TOOLS, read, read_profile, write

LANG_FILE = os.path.join(TOOLS, "editor_lang.txt")
YAML_FILE = os.path.join(COMFY, "extra_model_paths.yaml")
MAX_BODY = 2_000_000


class UserError(Exception):
    pass


# ================================================================ launch options
HIDDEN = {"--quick-test-for-ci", "--list-feature-flags", "--help", "-h"}   # ComfyUI would close right after starting
# pairs that cancel each other but are not declared as exclusive in cli_args.py
EXTRA_GROUPS = [
    ["--async-offload", "--disable-async-offload"], ["--fast-disk", "--disable-fast-disk"], ["--enable-dynamic-vram", "--disable-dynamic-vram"],
    ["--enable-triton-backend", "--disable-triton-backend"], ["--enable-assets", "--disable-assets"], ["--auto-launch", "--disable-auto-launch"],
    ["--force-fp32", "--fp32-unet", "--fp64-unet", "--bf16-unet", "--fp16-unet", "--fp8_e4m3fn-unet", "--fp8_e5m2-unet", "--fp8_e8m0fnu-unet"],
]
MAIN = ["--use-pytorch-cross-attention", "--cache-none", "--force-fp16", "--cpu", "--auto-launch", "--enable-manager-legacy-ui"]
# options for other systems or graphics cards: not shown on a Mac
NOT_MAC = {"--use-sage-attention", "--use-flash-attention", "--disable-xformers", "--cuda-malloc", "--disable-cuda-malloc", "--disable-cuda-graphs", "--cuda-device",
           "--oneapi-device-selector", "--enable-triton-backend", "--disable-triton-backend", "--windows-standalone-build", "--disable-nvml-pressure", "--fast:cublas_ops",
           "--lowvram", "--novram", "--highvram", "--gpu-only", "--fast-disk", "--disable-fast-disk", "--enable-dynamic-vram", "--disable-dynamic-vram", "--directml"}
AUTO_TABS = {"speed", "memory", "cache", "attention", "precision"}

# ComfyUI's own parser: lists its options, or checks a list of arguments
PARSER = r"""
import sys, json
sys.path.insert(0, sys.argv[1])
request = json.loads(sys.argv[2])
sys.argv = [sys.argv[0]]
from comfy.cli_args import parser
if request is not None:
    def fail(message):
        print(json.dumps({"error": str(message)})); sys.exit(0)
    parser.error = fail
    parser.parse_args(request)
    print(json.dumps({"error": ""}))
else:
    options = []
    for a in parser._actions:
        if a.option_strings:
            choices = [str(getattr(c, "value", c)) for c in (a.choices or [])]
            options.append({"flag": a.option_strings[-1], "value": a.nargs != 0, "choices": choices, "help": (a.help or "").replace("%%", "%")})
    try:
        from comfy.cli_args import PerformanceFeature
        fast = [p.value for p in PerformanceFeature]
    except ImportError:
        fast = []
    groups = [[a.option_strings[-1] for a in g._group_actions] for g in parser._mutually_exclusive_groups]
    print(json.dumps({"options": options, "groups": groups, "fast": fast}))
"""


def ask_parser(request):
    r = subprocess.run([PY, "-s", "-c", PARSER, COMFY, json.dumps(request)], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8")
    line = next((l for l in reversed(r.stdout.splitlines()) if l.startswith("{")), None)
    if not line:
        raise UserError("comfy/cli_args.py: " + (r.stderr.strip().splitlines() or ["?"])[-1])
    return json.loads(line)


class Options:
    def __init__(self):
        cli = ask_parser(None)
        self.fast = cli["fast"]
        flags = {o["flag"]: o for o in cli["options"]}
        self.table = {}
        for line in read(os.path.join(TOOLS, "launch_options.txt")).splitlines():
            if not line.strip():
                continue
            name, tab, kind, default, en, es = line.split("|")
            if name in NOT_MAC:
                continue
            if name[7:] in self.fast if name.startswith("--fast:") else name in flags:
                self.table[name] = {"id": name, "tab": tab, "kind": kind, "default": default, "en": en, "es": es, "choices": flags.get(name, {}).get("choices", [])}
        # options of newer ComfyUI versions
        for value in self.fast:
            name = "--fast:" + value
            if name in NOT_MAC:
                continue
            self.table.setdefault(name, {"id": name, "tab": "speed", "kind": "-", "default": "", "en": "--fast " + value, "es": "--fast " + value, "choices": []})
        for flag, o in flags.items():
            if flag == "--fast" or flag in HIDDEN or flag in NOT_MAC or flag in self.table:
                continue
            kind = "-" if not o["value"] else "choice" if o["choices"] else "raw"
            text = " ".join(o["help"].split())
            self.table[flag] = {"id": flag, "tab": "other", "kind": kind, "default": o["choices"][0] if kind == "choice" else "", "en": text, "es": text, "choices": o["choices"]}
        self.auto_ids = [i for i, o in self.table.items() if o["tab"] in AUTO_TABS]
        for name in MAIN:
            if name in self.table:
                self.table[name]["tab"] = "main"
        self.groups = cli["groups"] + EXTRA_GROUPS

    # state = {"on": {id: value}, "extra": "free text"}
    def set(self, on, name, value=None):
        if name not in self.table:
            return False
        for group in self.groups:
            if name in group:
                for other in group:
                    if other != name:
                        on.pop(other, None)
        on[name] = self.table[name]["default"] if value is None else str(value)
        return True

    def default(self, hw):
        on = {}
        for name in ["--auto-launch", "--enable-manager-legacy-ui"] + (["--cpu"] if hw["vendor"] == "cpu" else []):
            self.set(on, name)
        return {"on": on, "extra": ""}

    def to_args(self, state):
        args, fast = [], []
        for name, o in self.table.items():
            if name not in state["on"]:
                continue
            value = str(state["on"][name]).strip()
            if name.startswith("--fast:"):
                fast.append(name[7:])
            elif o["kind"] == "-":
                args.append(name)
            elif o["kind"] in ("dir", "file"):
                args += [name, os.path.expanduser(value)]
            else:
                args += [name] + split(value)
        if fast:
            args += ["--fast"] + fast
        return args + split(state.get("extra", ""))

    def from_args(self, args):
        on, rest, i = {}, [], 0
        while i < len(args):
            flag, values = args[i], []
            i += 1
            while i < len(args) and not args[i].startswith("--"):
                values.append(args[i])
                i += 1
            option = self.table.get(flag)
            if flag == "--fast":
                for value in values or self.fast:
                    if not self.set(on, "--fast:" + value):
                        rest += ["--fast", value]
            elif option and flag not in on and not (option["kind"] == "-" and values):
                self.set(on, flag, (values or [""])[0] if option["kind"] in ("dir", "file") else shlex.join(values))
            else:
                rest += [flag] + values
        return {"on": on, "extra": shlex.join(rest)}

    def load(self, hw):
        if os.path.exists(ARGS_FILE):
            return self.from_args([l for l in read(ARGS_FILE).splitlines() if l])
        return self.default(hw)

    def check(self, state):
        """error text, empty if ComfyUI accepts the options"""
        for name in state["on"]:
            if self.table.get(name, {}).get("kind") in ("dir", "file") and not str(state["on"][name]).strip():
                return name + ": " + T("choose a path", "elige una ruta")
        args = self.to_args(state)
        bad = [a for a in args if a in HIDDEN]
        if bad:
            return bad[0] + " " + T("would close ComfyUI right after starting.", "cerraria ComfyUI nada mas arrancar.")
        if any(re.search(r"[\0\r\n]", a) for a in args):
            return T("Line breaks cannot be used.", "No se pueden usar saltos de linea.")
        return ask_parser(args)["error"]

    def save(self, state, hw):
        error = self.check(state)
        if error:
            raise UserError(T("ComfyUI would not start with these options: ", "ComfyUI no arrancaria con estas opciones: ") + error)
        args = self.to_args(state)
        # default options = no file, so run_comfyui.sh keeps deciding
        if args == self.to_args(self.default(hw)):
            if os.path.exists(ARGS_FILE):
                os.remove(ARGS_FILE)
        else:
            save_text(ARGS_FILE, "".join(a + "\n" for a in args))

    def auto(self, state, hw):
        """marks the best options for this computer and explains every decision"""
        on = {k: v for k, v in state["on"].items() if k not in self.auto_ids}
        yes, no = [], []

        def mark(name, reason, value=None):
            if self.set(on, name, value):
                yes.append(reason)

        ram = hw["ram"]
        if hw["vendor"] == "cpu":
            mark("--cpu", T("--cpu: everything runs on the CPU.", "--cpu: todo se ejecuta en la CPU."))
        else:
            no.append(T("Memory: the GPU of the Mac shares the memory of the system, ComfyUI manages it.", "Memoria: la GPU del Mac comparte la memoria del sistema, ComfyUI la gestiona."))
            no.append(T("Attention and precision: automatic, ComfyUI avoids the options that give black images on macOS.",
                        "Atención y precisión: en automático, ComfyUI evita las opciones que dan imágenes negras en macOS."))
        if 0 < ram <= 16.5:
            mark("--cache-none", T("--cache-none: only %d GB of memory. Each run repeats the whole workflow; unmark it if you prefer speed.", "--cache-none: solo %d GB de memoria. Cada ejecución repite todo el workflow; desmárcala si prefieres velocidad.") % round(ram))
        else:
            no.append(T("Cache: automatic, it adapts to your %d GB of memory.", "Caché: automática, se adapta a tus %d GB de memoria.") % round(ram))
        return {"state": {"on": on, "extra": state.get("extra", "")}, "yes": yes, "no": no}


def split(text):
    try:
        return shlex.split(text)
    except ValueError:
        raise UserError(T("There is an unclosed quote.", "Hay una comilla sin cerrar."))


def hardware():
    # what counts is the choice made when it was installed
    profile = read_profile() or installer.gpu_plan()
    ram = installer.memory_gb()
    return {"vendor": profile["vendor"], "gpu": installer.sysctl("machdep.cpu.brand_string"), "ram": ram}


# ================================================================ extra_model_paths.yaml
KEYS = {
    "checkpoints": ("Checkpoints (full models: SD1.5, SDXL...)", "Checkpoints (modelos completos: SD1.5, SDXL...)"),
    "diffusion_models": ('Diffusion models (Flux, Wan, Qwen... = old "unet")', 'Modelos de difusión (Flux, Wan, Qwen... = antiguo "unet")'),
    "vae": ("VAE", "VAE"),
    "loras": ("LoRAs / LyCORIS", "LoRAs / LyCORIS"),
    "text_encoders": ('Text encoders (CLIP, T5, Qwen... = old "clip")', 'Codificadores de texto (CLIP, T5, Qwen... = antiguo "clip")'),
    "clip_vision": ("CLIP Vision", "CLIP Vision"),
    "controlnet": ("ControlNet / T2I-Adapter", "ControlNet / T2I-Adapter"),
    "upscale_models": ("Upscalers (ESRGAN, 4x...)", "Escaladores (ESRGAN, 4x...)"),
    "embeddings": ("Embeddings (textual inversion)", "Embeddings (textual inversion)"),
    "latent_upscale_models": ("Latent upscalers", "Escaladores latentes"),
    "model_patches": ("Model patches", "Parches de modelo"),
    "style_models": ("Style models", "Modelos de estilo"),
    "audio_encoders": ("Audio encoders", "Codificadores de audio"),
    "frame_interpolation": ("Frame interpolation (RIFE, FILM...)", "Interpolación de fotogramas (RIFE, FILM...)"),
    "configs": ("Model configs (.yaml)", "Configuraciones de modelo (.yaml)"),
    "diffusers": ("Diffusers format models", "Modelos en formato diffusers"),
    "vae_approx": ("Preview decoders (TAESD)", "Decodificadores de vista previa (TAESD)"),
    "gligen": ("GLIGEN", "GLIGEN"),
    "hypernetworks": ("Hypernetworks", "Hypernetworks"),
    "photomaker": ("PhotoMaker", "PhotoMaker"),
    "classifiers": ("Classifiers", "Clasificadores"),
    "background_removal": ("Background removal", "Eliminar fondo"),
    "geometry_estimation": ("Depth / geometry estimation", "Estimación de profundidad / geometría"),
    "optical_flow": ("Optical flow", "Flujo óptico"),
    "detection": ("Detection models", "Modelos de detección"),
    "custom_nodes": ("Extra custom_nodes folder", "Carpeta extra de custom_nodes"),
    "datasets": ("Datasets", "Datasets"),
}
ALIAS = {"clip": "text_encoders", "unet": "diffusion_models"}
TEMPLATES = {
    # same as the "comfyui:" section of extra_model_paths.yaml.example
    "comfyui": {**{k: ["models/" + k] for k in ("checkpoints", "configs", "loras", "vae", "clip_vision", "style_models", "embeddings", "diffusers", "vae_approx", "gligen",
                                               "upscale_models", "latent_upscale_models", "hypernetworks", "photomaker", "model_patches", "audio_encoders")},
                "text_encoders": ["models/text_encoders", "models/clip"], "diffusion_models": ["models/unet", "models/diffusion_models"],
                "controlnet": ["models/controlnet", "models/t2i_adapter"]},
    "forge_neo": {"checkpoints": ["models/Stable-diffusion"], "diffusion_models": ["models/Stable-diffusion"], "configs": ["models/Stable-diffusion"], "vae": ["models/VAE"],
                  "loras": ["models/Lora"], "text_encoders": ["models/text_encoder"], "upscale_models": ["models/ESRGAN"], "controlnet": ["models/ControlNet"],
                  "embeddings": ["models/embeddings"], "diffusers": ["models/diffusers"]},
    "a1111": {"checkpoints": ["models/Stable-diffusion"], "configs": ["models/Stable-diffusion"], "vae": ["models/VAE"], "loras": ["models/Lora", "models/LyCORIS"],
              "upscale_models": ["models/ESRGAN", "models/RealESRGAN", "models/SwinIR"], "embeddings": ["embeddings"], "hypernetworks": ["models/hypernetworks"],
              "controlnet": ["models/ControlNet"]},
}


def model_keys():
    """every model type of the installed ComfyUI version"""
    found = re.findall(r'folder_names_and_paths\["(\w+)"\]', read(os.path.join(COMFY, "folder_paths.py")))
    return [{"key": k, "en": KEYS.get(k, ("", ""))[0], "es": KEYS.get(k, ("", ""))[1]} for k in dict.fromkeys(list(KEYS) + found) if k not in ALIAS]


# section = {"name", "base_path", "is_default", "rows": {key: [folders]}}
def parse_yaml(text):
    import yaml
    try:
        data = yaml.safe_load(text) or {}
        assert isinstance(data, dict)
    except (yaml.YAMLError, AssertionError) as e:
        raise UserError(T("The current extra_model_paths.yaml has errors and cannot be read: ", "El extra_model_paths.yaml actual tiene errores y no se puede leer: ") + str(e))
    sections = []
    for name, conf in data.items():
        section = {"name": str(name), "base_path": "", "is_default": False, "rows": {}}
        for key, value in (conf or {}).items() if isinstance(conf or {}, dict) else []:
            if key == "base_path":
                section["base_path"] = str(value or "")
            elif key == "is_default":
                section["is_default"] = bool(value)
            else:
                rows = section["rows"].setdefault(ALIAS.get(key, str(key)), [])
                rows += [p.strip() for p in str(value or "").split("\n") if p.strip() and p.strip() not in rows]
        sections.append(section)
    return sections


def clean_sections(sections):
    names, result = set(), []
    for s in sections:
        name = str(s["name"]).strip()
        if not name or re.search(r"[\0\r\n]", name):
            raise UserError(T("Every block needs a name.", "Cada bloque necesita un nombre."))
        if name in names:
            raise UserError(T("There are two blocks with the same name: ", "Hay dos bloques con el mismo nombre: ") + name)
        names.add(name)
        rows = {str(k): [str(p).strip() for p in v if str(p).strip()] for k, v in s["rows"].items()}
        texts = [str(s["base_path"])] + [p for v in rows.values() for p in v]
        if any(re.search(r"[\0\r\n]", t) for t in texts) or not all(re.fullmatch(r"[\w.-]+", k) for k in rows):
            raise UserError(T("A folder or type has characters that cannot be used.", "Una carpeta o tipo tiene caracteres que no se pueden usar."))
        result.append({"name": name, "base_path": str(s["base_path"]).strip(), "is_default": bool(s["is_default"]), "rows": {k: v for k, v in rows.items() if v}})
    return result


def to_yaml(sections):
    q = lambda text: "'" + text.replace("'", "''") + "'"
    lines = ["# extra_model_paths.yaml - generated by the AcademiaSD Model Paths Editor",
             "# %s  (previous version: extra_model_paths.yaml.bak)" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
             "# Relative paths are relative to base_path. Keys: see ComfyUI/folder_paths.py"]
    for s in sections:
        lines += ["", (s["name"] if re.fullmatch(r"[A-Za-z_]\w*", s["name"]) else q(s["name"])) + ":"]
        if s["base_path"]:
            lines.append("    base_path: " + q(s["base_path"]))
        if s["is_default"]:
            lines.append("    is_default: true")
        for key, paths in s["rows"].items():
            if len(paths) == 1:
                lines.append("    %s: %s" % (key, q(paths[0])))
            else:
                lines += ["    %s: |" % key] + ["        " + p for p in paths]
        if not (s["base_path"] or s["is_default"] or s["rows"]):
            lines[-1] += " {}"
    return "\n".join(lines) + "\n"


def full_path(base, path):
    """same rules as load_extra_path_config in ComfyUI"""
    base = os.path.expandvars(os.path.expanduser(base))
    if base and not os.path.isabs(base):
        base = os.path.join(COMFY, base)
    return os.path.normpath(os.path.join(base or COMFY, path))


def check_sections(sections):
    """for every section: does base_path exist, and which folders are missing"""
    return [{"base": not s["base_path"] or os.path.isdir(full_path(s["base_path"], "")),
             "rows": {k: [os.path.isdir(full_path(s["base_path"], p)) for p in v] for k, v in s["rows"].items()}} for s in sections]


def save_yaml(sections):
    text = to_yaml(sections)
    if parse_yaml(text) != sections:
        raise UserError(T("The file could not be created correctly (names with unusual characters?).", "El archivo no se pudo crear bien (nombres con caracteres raros?)."))
    if os.path.exists(YAML_FILE):
        shutil.copy2(YAML_FILE, YAML_FILE + ".bak")
    save_text(YAML_FILE, text)


def save_text(path, text):
    write(path + ".tmp", text)
    os.replace(path + ".tmp", path)


def browse(path):
    path = os.path.abspath(os.path.expanduser(path or "~"))
    while not os.path.isdir(path):
        path = os.path.dirname(path)
    try:
        entries = list(os.scandir(path))
    except OSError as e:
        raise UserError(str(e))
    folders, files = [], []
    for e in entries:
        if not e.name.startswith("."):
            try:
                (folders if e.is_dir() else files).append(e.name)
            except OSError:
                pass
    return {"path": path, "parent": os.path.dirname(path), "folders": sorted(folders, key=str.lower), "files": sorted(files, key=str.lower)[:500]}


# ================================================================ web page
class App:
    lang = "en"
    token = secrets.token_urlsafe(24)
    options = None
    hw = None


def T(en, es):
    return es if App.lang == "es" else en


def handle(request):
    action = request.get("action")
    if action == "lang":
        App.lang = "es" if request["lang"] == "es" else "en"
        write(LANG_FILE, App.lang + "\n")
        return {}
    if action == "browse":
        return browse(request.get("path", ""))
    if action.startswith("options."):
        if App.options is None:
            App.hw, App.options = hardware(), Options()
        o, state = App.options, request.get("state")
        if action == "options.load":
            return {"options": list(o.table.values()), "groups": o.groups, "hw": App.hw, "state": o.load(App.hw)}
        if action == "options.default":
            return {"state": o.default(App.hw)}
        if action == "options.auto":
            return o.auto(state, App.hw)
        if action == "options.preview":
            return {"line": shlex.join(o.to_args(state)), "error": o.check(state)}
        if action == "options.save":
            o.save(state, App.hw)
            return {}
    if action == "paths.load":
        return {"file": YAML_FILE, "keys": model_keys(), "templates": TEMPLATES, "sections": parse_yaml(read(YAML_FILE))}
    if action == "paths.check":
        return {"checks": check_sections(request["sections"])}
    if action == "paths.yaml":
        return {"text": to_yaml(clean_sections(request["sections"]))}
    if action == "paths.save":
        save_yaml(clean_sections(request["sections"]))
        return {}
    raise UserError("?")


class Handler(http.server.BaseHTTPRequestHandler):
    def reply(self, code, body, kind="application/json"):
        body = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        # another web page must not reach this server through a name that points to 127.0.0.1
        return self.headers.get("Host", "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost")

    def do_GET(self):
        if self.path.split("?")[0] != "/" or not self.local():
            return self.reply(404, "{}")
        # the page has no private data: the key goes after # and the page sends it with every request
        self.reply(200, read(os.path.join(TOOLS, "editor.html")), "text/html")

    def do_POST(self):
        if self.path != "/api" or not self.local() or not hmac.compare_digest(self.headers.get("X-Token", "").encode(), App.token.encode()):
            return self.reply(403, json.dumps({"error": "403"}))
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size < MAX_BODY:
                raise UserError("size")
            request = json.loads(self.rfile.read(size))
            if request.get("action") == "quit":
                self.reply(200, "{}")
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            answer = handle(request)
        except UserError as e:
            answer = {"error": str(e), "failed": True}
        except Exception as e:
            answer = {"error": "%s: %s" % (type(e).__name__, e), "failed": True}
        self.reply(200, json.dumps(answer))

    def log_message(self, *_):
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("page", choices=("options", "paths"))
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--no-browser", action="store_true")
    a = parser.parse_args()
    App.lang = "es" if read(LANG_FILE).strip() == "es" else "en"
    try:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    except OSError:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    url = "http://127.0.0.1:%d/#%s-%s-%s" % (port, a.page, App.lang, App.token)
    print("\n  %s\n\n  Ctrl+C: %s\n" % (url, T("close", "cerrar")), flush=True)
    if os.environ.get("SSH_CONNECTION"):
        print("  SSH: ssh -L %d:127.0.0.1:%d user@server\n" % (port, port), flush=True)
    if not a.no_browser and not os.environ.get("SSH_CONNECTION"):
        threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
