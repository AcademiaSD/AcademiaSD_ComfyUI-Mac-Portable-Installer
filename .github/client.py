"""checks a running ComfyUI (or the options editor) for test.sh"""
import json, re, sys, time, urllib.request


def call(url, data=None, headers={}):
    with urllib.request.urlopen(urllib.request.Request(url, json.dumps(data).encode() if data is not None else None, {"Content-Type": "application/json", **headers}), timeout=60) as r:
        return r.read()


def editor(log, folder):
    port, token = re.search(r"127\.0\.0\.1:(\d+)/#options-\w+-(\S+)", open(log).read()).groups()

    def api(action, **more):
        r = json.loads(call("http://127.0.0.1:%s/api" % port, {"action": action, **more}, {"X-Token": token}))
        assert not r.get("failed") and not r.get("error"), r
        return r
    data = api("options.load")
    print(len(data["options"]), "options", data["hw"])
    auto = api("options.auto", state=data["state"])
    print(*auto["yes"], *auto["no"], sep="\n")
    auto["state"]["on"]["--preview-size"] = "256"
    print(api("options.preview", state=auto["state"]))
    api("options.save", state=auto["state"])
    block = {"name": "drive", "base_path": folder, "is_default": False, "rows": {"loras": ["models/loras"]}}
    assert api("paths.check", sections=[block])["checks"] == [{"base": True, "rows": {"loras": [True]}}]
    api("paths.save", sections=[block])
    assert api("browse", path="~")["folders"] is not None
    api("quit")


def prompt(base, nodes, out, limit):
    t = time.time()
    ident = json.loads(call(base + "/prompt", {"prompt": nodes}))["prompt_id"]
    while time.time() - t < limit:
        done = json.loads(call(base + "/history/" + ident)).get(ident)
        if done:
            assert done["status"]["status_str"] == "success", json.dumps(done["status"])[:3000]
            image = done["outputs"]["9"]["images"][0]
            data = call(base + "/view?filename=%s&type=%s&subfolder=%s" % (image["filename"], image["type"], image["subfolder"]))
            from io import BytesIO
            from PIL import Image
            picture = Image.open(BytesIO(data)).convert("RGB")
            print("image %s, colours %s, %.0f s" % (picture.size, picture.getextrema(), time.time() - t))
            if out:
                open(out, "wb").write(data)
            return picture
        time.sleep(1)
    sys.exit("time limit")


def mcp(port):
    """an AI agent that uses the MCP of 5_extra_tools.sh, in both ways, run from the portable folder"""
    import os, subprocess
    config = json.loads(re.search(r"^{$.*?^}$", open("_tools/mcp/MCP_connection.txt", encoding="utf-8").read(), re.M | re.S)[0])["mcpServers"]["comfyui"]
    workflow = os.path.abspath("_tools/mcp/test_workflow.json")
    json.dump({"1": {"class_type": "EmptyImage", "inputs": {"width": 64, "height": 64, "batch_size": 1, "color": 255}},
               "2": {"class_type": "SaveImage", "inputs": {"images": ["1", 0], "filename_prefix": "mcp"}}}, open(workflow, "w"))
    start = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}
    steps = [("initialize", start), ("notifications/initialized", None), ("tools/call", {"name": "server_info", "arguments": {}}),
             ("tools/call", {"name": "run_workflow", "arguments": {"workflow_path": workflow}})]

    def verify(send):
        for number, (method, params) in enumerate(steps, 1):
            message = {"jsonrpc": "2.0", "method": method, **({"params": params} if params else {}), **({"id": number} if params else {})}
            result = send(message)
            if method == "tools/call":
                text = result["content"][0]["text"]
                assert not result.get("isError"), text
                print("  %s: %s" % (params["name"], text[:150]))
                data = json.loads(text)
                if params["name"] == "server_info":
                    assert data["server"] == {**data["server"], "running": True, "url": "http://127.0.0.1:%s" % port}, data["server"]
                    assert os.path.samefile(data["workspace"]["path"], "ComfyUI") and data["python"]["virtualenv"].endswith("python_embeded"), data
                else:
                    assert data["status"] == "completed" and os.path.isfile(data["outputs"][0]), data

    p = subprocess.Popen([config["command"], *config["args"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, cwd="/", env={"PATH": "/usr/bin:/bin", "HOME": os.environ["HOME"]})

    def stdio(message):
        p.stdin.write(json.dumps(message) + "\n"); p.stdin.flush()
        while "id" in message:
            answer = json.loads(p.stdout.readline())
            if answer.get("id") == message["id"]:
                return answer["result"]
    print("stdio"); verify(stdio); p.stdin.close(); p.wait(30)

    server, session = subprocess.Popen(["bash", "run_mcp_server.sh"]), {}

    def http(message):
        request = urllib.request.Request("http://127.0.0.1:8765/mcp", json.dumps(message).encode(), {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", **session})
        with urllib.request.urlopen(request, timeout=90) as r:
            if r.headers.get("mcp-session-id"):
                session["mcp-session-id"] = r.headers["mcp-session-id"]
            body = r.read().decode()
        for line in body.splitlines():
            line = line[5:].strip() if line.startswith("data:") else line
            if line.startswith("{") and json.loads(line).get("id") == message.get("id"):
                return json.loads(line)["result"]
    try:
        for _ in range(40):
            try:
                urllib.request.urlopen("http://127.0.0.1:8765/", timeout=2)
            except urllib.error.HTTPError:
                break
            except OSError:
                time.sleep(1)
        print("http"); verify(http)
    finally:
        server.terminate(); server.wait(30)


def main():
    if sys.argv[1] == "editor":
        return editor(*sys.argv[2:])
    base, action = "http://127.0.0.1:" + sys.argv[1], sys.argv[2]
    if action == "check":
        s = json.loads(call(base + "/system_stats"))
        print(s["system"]["comfyui_version"], s["system"]["pytorch_version"], [d["name"] for d in s["devices"]])
        files = call(base + "/extensions").decode()
        assert "manager_button.js" in files and "comfyui-manager-legacy" in files, files
    elif action == "mcp":
        mcp(sys.argv[1])
    elif action == "image":
        prompt(base, {"1": {"class_type": "EmptyImage", "inputs": {"width": 64, "height": 64, "batch_size": 1, "color": 0x3366CC}},
                      "2": {"class_type": "ImageScale", "inputs": {"image": ["1", 0], "upscale_method": "lanczos", "width": 128, "height": 128, "crop": "disabled"}},
                      "9": {"class_type": "SaveImage", "inputs": {"images": ["2", 0], "filename_prefix": "test"}}}, None, 60)
    elif action == "generate":
        picture = prompt(base, {
            "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "sd15.safetensors"}},
            "5": {"class_type": "EmptyLatentImage", "inputs": {"width": 384, "height": 384, "batch_size": 1}},
            "6": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["4", 1], "text": "photo of a red fox in a forest"}},
            "7": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["4", 1], "text": "blurry"}},
            "3": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0], "latent_image": ["5", 0], "seed": 7, "steps": 12, "cfg": 7,
                                                        "sampler_name": "euler", "scheduler": "normal", "denoise": 1}},
            "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
            "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": "gen"}}}, sys.argv[3], 900)
        # a black or flat image means that it failed without an error
        assert all(high - low > 60 for low, high in picture.getextrema()), "flat image"


main()
