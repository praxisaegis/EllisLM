"""Bootstrap local Ollama without changing an existing service or its model location."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

BASE = Path(__file__).resolve().parent
MAC = sys.platform == "darwin"
OLLAMA = "https://github.com/ollama/ollama/releases/download/v0.40.24/"
ASSETS = {
    True: ("ollama-darwin.tgz", "c80e7b0e96d5ba001f5c3a46c4d9eab36274c8a108c1523d093f68d0550a8eb1"),
    False: ("ollama-linux-amd64.tar.zst", "0c19ca9dd31b1c942442ddbe2eb901a9961ee55d127e3d0828f34cb4beef2245"),
}
VOICE = "vosk-model-small-en-us-0.15"
URL = "http://127.0.0.1:11434"


def download(url, target, digest):
    print("Downloading", target.name, flush=True)
    with urllib.request.urlopen(url, timeout=120) as response, target.open("wb") as f:
        shutil.copyfileobj(response, f, 1024 * 1024)
    with target.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != digest:
            raise RuntimeError("Checksum mismatch for " + target.name)


def ready():
    try:
        with urllib.request.urlopen(URL+"/api/version", timeout=2) as reply:
            return bool(json.load(reply).get("version"))
    except (OSError, ValueError):
        return False


def ensure(install=False):
    if ready():
        return
    root = BASE/"ollama"
    exe = shutil.which("ollama")
    if not exe and MAC and Path("/Applications/Ollama.app/Contents/Resources/ollama").exists():
        exe = "/Applications/Ollama.app/Contents/Resources/ollama"
    if not exe:
        if not root.exists() and install:
            name, sha = ASSETS[MAC]
            with tempfile.TemporaryDirectory(dir=BASE) as temp:
                archive = Path(temp)/name
                download(OLLAMA+name, archive, sha)
                folder = Path(temp)/"runtime"
                folder.mkdir()
                subprocess.run(["tar","-xf",str(archive),"-C",str(folder)], check=True)
                if not any(p.is_file() for p in folder.rglob("ollama")):
                    raise RuntimeError("Ollama binary missing")
                folder.rename(root)
        exe = next((str(p) for p in root.rglob("ollama") if p.is_file()), None)
    if not exe:
        raise RuntimeError("Start Ollama or rerun setup.")
    with (BASE/"ollama.log").open("ab") as log:
        subprocess.Popen([exe, "serve"], stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                         env={**os.environ, "OLLAMA_HOST":"127.0.0.1:11434"}, start_new_session=True)
    for _ in range(60):
        if ready():
            return
        time.sleep(1)
    raise RuntimeError("Ollama did not start. Check ollama.log.")


def setup(model):
    ensure(True)
    req = urllib.request.Request(URL+"/api/pull", json.dumps({"model":model}).encode(),
                                 headers={"Content-Type":"application/json"})
    status = ""
    with urllib.request.urlopen(req, timeout=300) as stream:
        for raw in stream:
            event = json.loads(raw)
            if "error" in event:
                raise RuntimeError(event["error"])
            if event.get("status") != status:
                status = event.get("status")
                print(status, flush=True)
    if status != "success":
        raise RuntimeError("Model download incomplete. Rerun setup.")
    voice = BASE/"Models/vosk"
    if not voice.exists():
        with tempfile.TemporaryDirectory(dir=BASE) as temp:
            path = Path(temp)/(VOICE+".zip")
            download("https://alphacephei.com/vosk/models/"+path.name, path,
                     "30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498")
            with zipfile.ZipFile(path) as z:
                z.extractall(temp)
            voice.parent.mkdir(exist_ok=True)
            (Path(temp)/VOICE).rename(voice)
    config = BASE/"App Files/config.json"
    if not config.exists():
        with config.open("x") as f:
            json.dump(dict(model=model, startup_models=[model]), f)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        setup(sys.argv[1])
    else:
        ensure()
