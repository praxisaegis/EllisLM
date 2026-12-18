"""Apply an idle timeout only to resident models used by this app session."""
import json
import os
import threading
import urllib.request
from pathlib import Path


class Retention:
    durations = {"off": 0, "15m": "15m", "1h": "1h", "session": -1}

    def __init__(self, root):
        self.file = Path(root) / "model-retention.json"
        self.lock = threading.Lock()
        self.used = {}
        try:
            choice = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            choice = None
        self.choice = choice if isinstance(choice, str) and choice in self.durations else "off"

    def save(self, choice):
        if not isinstance(choice, str) or choice not in self.durations:
            raise ValueError("Invalid duration")
        with self.lock:
            tmp = self.file.with_suffix(".tmp")
            tmp.write_text(json.dumps(choice), encoding="utf-8")
            os.replace(tmp, self.file)
            self.choice = choice

    def remember(self, body):
        model = body.get("model")
        if isinstance(model, str) and model:
            # Preserve runner sizing without copying prompts or sampling settings.
            options = body.get("options") or {}
            name = model if ":" in model.rsplit("/", 1)[-1] else model + ":latest"
            with self.lock:
                self.used[name.casefold()] = {k: options[k] for k in ("num_ctx", "num_thread") if k in options}

    def close(self, url, get):
        with self.lock:
            used = self.used.copy()
            duration = self.durations[self.choice]
        if not used:
            return
        try:
            running = get("/api/ps", timeout=2).get("models", [])
        except (OSError, ValueError):
            return
        for entry in running:
            name = entry.get("name") or entry.get("model")
            if not name or name.casefold() not in used:
                continue
            body = {"model": name, "stream": False, "keep_alive": duration}
            if duration:
                opts = used[name.casefold()].copy()
                if entry.get("context_length"):
                    opts["num_ctx"] = entry["context_length"]
                body["options"] = opts
            request = urllib.request.Request(url + "/api/generate", data=json.dumps(body).encode(),
                                             headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(request, timeout=3) as response:
                    response.read()
            except OSError:
                continue
