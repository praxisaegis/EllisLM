"""Exercise the installed app with a real Ollama reply on a disposable runner."""
import json
import os
from pathlib import Path
import sys
import threading
import traceback
import urllib.error
import urllib.request

if os.getenv("GITHUB_ACTIONS") != "true" or os.getenv("RUNNER_ENVIRONMENT") != "github-hosted":
    raise SystemExit("Only run this test on a disposable hosted runner.")
sys.argv[0] = str(Path(sys.argv[0]).resolve())   # pywebview finds its base folder from argv[0]; keep it valid after chdir
root = Path(sys.argv[1]).resolve() / "App Files"
os.chdir(root)
sys.path.insert(0, str(root/"app"))
import server
import webview
import vosk

server.execute = lambda *_: ("Tool use disabled in tests", None)
server.CFG.update(port=19877, startup_models=[], num_ctx=4096)
base = "http://127.0.0.1:19877"
passed = threading.Event()


def exercise():
    window = webview.windows[0]
    try:
        assert window.events.loaded.wait(60)
        assert window.evaluate_js("typeof send === 'function' && !!document.getElementById('inp')")
        assert window.evaluate_js("getComputedStyle(document.getElementById('seg')).display === 'none'")
        assert server.native is not None
        assert server.is_risky("run_shell", {"command":"sudo apt install example"})
        req = urllib.request.Request(base+"/api/external", b"{}", {"Origin":"https://example.org"})
        try:
            urllib.request.urlopen(req, timeout=10)
            raise AssertionError("foreign origin accepted")
        except urllib.error.HTTPError as e:
            assert e.code == 403
        req = urllib.request.Request(base+"/api/send", json.dumps(dict(
            model="qwen3:0.6b", mode="pc", text="Reply with just the word hello.", tools=[])).encode())
        answer = ""
        with urllib.request.urlopen(req, timeout=240) as stream:
            for line in stream:
                if not line.startswith(b"data: "):
                    continue
                event = json.loads(line[6:])
                if event["type"] == "token":
                    answer += event["text"]
                if event["type"] in ("error","approval"):
                    raise RuntimeError(event["type"])
                if event["type"] == "done":
                    break
        assert answer.strip()
        print("Native UI loaded, foreign origin blocked, nonempty model reply received.")
        passed.set()
    except Exception:
        traceback.print_exc()
    finally:
        window.destroy()


original = server.native.window
server.native.window = lambda *args: original(*args, smoke=exercise)
server.main()
if not passed.is_set():
    raise SystemExit(1)
