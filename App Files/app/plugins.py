"""GitHub plugins for AI App.

Install with "owner/repo" or a GitHub link. Supported:
  1. MCP servers (Node or Python) - the standard tool-server format most AI tools on GitHub use.
  2. Native plugins: a repo with ai_app_plugin.py defining TOOLS (Ollama tool schemas) and run(name, args).
If auto-detect picks the wrong start command, edit plugin.json inside the plugin folder.
"""
import importlib.util, json, os, re, shutil, subprocess, sys, threading, time, urllib.request, zipfile, io

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def parse_repo(text):
    t = text.strip().rstrip("/")
    m = re.search(r"github\.com[/:]([^/\s]+)/([^/\s#?]+)", t)
    if m:
        owner, repo = m.group(1), m.group(2)
    else:
        parts = t.split("/")
        if len(parts) != 2:
            raise ValueError("Use owner/repo or a GitHub link")
        owner, repo = parts
    repo = re.sub(r"\.git$", "", repo)
    if not re.fullmatch(r"[\w.-]+", owner) or not re.fullmatch(r"[\w.-]+", repo):
        raise ValueError("Bad repo name")
    return owner, repo


def sh(argv, cwd, log):
    log(" ".join(argv))
    p = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, creationflags=NOWIN, shell=(os.name == "nt" and argv[0] in ("npm", "npx")))
    if p.stdout.strip():
        log(p.stdout.strip()[-1500:])
    if p.returncode != 0:
        log(p.stderr.strip()[-1500:])
        raise RuntimeError(f"{argv[0]} failed (exit {p.returncode})")


class MCPClient:
    """Minimal MCP stdio client: initialize, tools/list, tools/call."""

    def __init__(self, command, cwd, env=None):
        self.logpath = os.path.join(cwd, "plugin.log")
        self.p = subprocess.Popen(command, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=open(self.logpath, "w", encoding="utf-8", errors="replace"), creationflags=NOWIN,
                                  env={**os.environ, **(env or {})}, shell=(os.name == "nt" and command[0] in ("npx", "npm")))
        self.n = 0
        self.lock = threading.Lock()
        self.req("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "ai-app", "version": "1.0"}})
        self.note("notifications/initialized")

    def note(self, method, params=None):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        self.p.stdin.write((json.dumps(msg) + "\n").encode())
        self.p.stdin.flush()

    def req(self, method, params, timeout=120):
        with self.lock:
            self.n += 1
            rid = self.n
            self.p.stdin.write((json.dumps({"jsonrpc": "2.0", "id": rid, "method": method, "params": params}) + "\n").encode())
            self.p.stdin.flush()
            result = {}
            def reader():
                while True:
                    line = self.p.stdout.readline()
                    if not line:
                        result["err"] = "plugin process exited"; return
                    try:
                        msg = json.loads(line)
                    except Exception:
                        continue
                    if msg.get("id") == rid:
                        result["msg"] = msg; return
            t = threading.Thread(target=reader, daemon=True)
            t.start()
            t.join(timeout)
            if "msg" not in result:
                why = result.get("err", "plugin timed out")
                try:
                    tail = [l for l in open(self.logpath, encoding="utf-8", errors="replace").read().strip().splitlines() if l.strip()]
                    if tail:
                        why += ": " + tail[-1][:300] + " (full log: plugin.log)"
                except Exception:
                    pass
                raise RuntimeError(why)
            if "error" in result["msg"]:
                raise RuntimeError(result["msg"]["error"].get("message", "plugin error"))
            return result["msg"].get("result", {})

    def tools(self):
        return self.req("tools/list", {}).get("tools", [])

    def call(self, name, args):
        r = self.req("tools/call", {"name": name, "arguments": args}, timeout=300)
        parts = []
        for c in r.get("content", []):
            parts.append(c.get("text") if c.get("type") == "text" else f"[{c.get('type')} content]")
        return "\n".join(p for p in parts if p) or json.dumps(r)[:4000]

    def close(self):
        try:
            self.p.kill()
        except Exception:
            pass


class Plugins:
    def __init__(self, root, python_exe):
        self.dir = os.path.join(root, "plugins")
        os.makedirs(self.dir, exist_ok=True)
        self.py = python_exe
        self.reg_path = os.path.join(self.dir, "plugins.json")
        self.live = {}   # name -> {"kind", "client"/"mod", "tools":[schemas], "error"}
        self.lock = threading.Lock()
        self.reg = self._load()

    def _load(self):
        try:
            with open(self.reg_path) as f:
                return json.load(f)
        except Exception:
            return {}

    def _save(self):
        with open(self.reg_path, "w") as f:
            json.dump(self.reg, f, indent=2)

    # ---------- install ----------
    def install(self, text, log):
        owner, repo = parse_repo(text)
        name = re.sub(r"[^\w-]", "-", repo).lower()
        dest = os.path.join(self.dir, name)
        if os.path.exists(dest):
            raise ValueError(f"{name} is already installed")
        log(f"Downloading {owner}/{repo}...")
        if shutil.which("git"):
            sh(["git", "clone", "--depth", "1", f"https://github.com/{owner}/{repo}.git", dest], self.dir, log)
        else:
            data = urllib.request.urlopen(f"https://codeload.github.com/{owner}/{repo}/zip/HEAD", timeout=120).read()
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                top = z.namelist()[0].split("/")[0]
                z.extractall(self.dir)
            os.rename(os.path.join(self.dir, top), dest)
        try:
            cfg = self._setup(dest, log)
        except Exception:
            log("Setup failed. The files are kept in the plugin folder; edit plugin.json there and click Retry.")
            cfg = {"kind": "mcp", "command": [], "env": {}}
            with open(os.path.join(dest, "plugin.json"), "w") as f:
                json.dump(cfg, f, indent=2)
            raise
        finally:
            self.reg[name] = {"repo": f"{owner}/{repo}", "enabled": True}
            self._save()
        self.start(name, log)
        return name

    def _setup(self, d, log):
        pj = os.path.join(d, "plugin.json")
        if os.path.exists(pj):
            with open(pj) as f:
                return json.load(f)
        if os.path.exists(os.path.join(d, "ai_app_plugin.py")):
            cfg = {"kind": "native"}
        elif os.path.exists(os.path.join(d, "package.json")):
            cfg = self._setup_node(d, log)
        elif os.path.exists(os.path.join(d, "pyproject.toml")) or os.path.exists(os.path.join(d, "requirements.txt")):
            cfg = self._setup_python(d, log)
        else:
            raise RuntimeError("Not a recognised plugin (no package.json, pyproject.toml or ai_app_plugin.py)")
        with open(pj, "w") as f:
            json.dump(cfg, f, indent=2)
        return cfg

    def _setup_node(self, d, log):
        with open(os.path.join(d, "package.json"), encoding="utf-8") as f:
            pkg = json.load(f)
        sh(["npm", "install", "--no-audit", "--no-fund"], d, log)
        if "build" in pkg.get("scripts", {}):
            sh(["npm", "run", "build"], d, log)
        entry = None
        b = pkg.get("bin")
        if isinstance(b, str):
            entry = b
        elif isinstance(b, dict) and b:
            entry = list(b.values())[0]
        entry = entry or pkg.get("main") or "index.js"
        return {"kind": "mcp", "command": ["node", entry], "env": {}}

    def _setup_python(self, d, log):
        deps = os.path.join(d, "_deps")
        if os.path.exists(os.path.join(d, "pyproject.toml")):
            sh([self.py, "-m", "pip", "install", "--target", deps, "."], d, log)
        else:
            sh([self.py, "-m", "pip", "install", "--target", deps, "-r", "requirements.txt"], d, log)
        target = None
        pp = os.path.join(d, "pyproject.toml")
        if os.path.exists(pp):
            txt = open(pp, encoding="utf-8").read()
            m = re.search(r"\[project\.scripts\]\s*\n\s*[\w.-]+\s*=\s*\"([\w.]+):(\w+)\"", txt)
            if m:
                target = (m.group(1), m.group(2))
        if target:
            code = (f"import site; site.addsitedir(r'{deps}'); from {target[0]} import {target[1]} as f; r=f(); "
                    "import asyncio; asyncio.run(r) if asyncio.iscoroutine(r) else None")
            return {"kind": "mcp", "command": [self.py, "-c", code], "env": {}}
        for cand in ("server.py", "main.py", "app.py"):
            if os.path.exists(os.path.join(d, cand)):
                code = f"import site, runpy; site.addsitedir(r'{deps}'); runpy.run_path(r'{os.path.join(d, cand)}', run_name='__main__')"
                return {"kind": "mcp", "command": [self.py, "-c", code], "env": {}}
        raise RuntimeError("Installed, but couldn't find how to start it. Set \"command\" in plugin.json.")

    # ---------- run ----------
    def start_all(self):
        for name, r in list(self.reg.items()):
            if r.get("enabled"):
                threading.Thread(target=self.start, args=(name, lambda m: None), daemon=True).start()

    def start(self, name, log):
        self.stop(name)
        d = os.path.join(self.dir, name)
        try:
            with open(os.path.join(d, "plugin.json")) as f:
                cfg = json.load(f)
            if cfg.get("kind") == "native":
                spec = importlib.util.spec_from_file_location(f"plug_{name}", os.path.join(d, "ai_app_plugin.py"))
                mod = importlib.util.module_from_spec(spec)
                sys.path.insert(0, d)
                spec.loader.exec_module(mod)
                tools = [t["function"] if "function" in t else t for t in mod.TOOLS]
                entry = {"kind": "native", "mod": mod, "tools": tools}
            else:
                if not cfg.get("command"):
                    raise RuntimeError("No start command. Set \"command\" in plugin.json.")
                cli = MCPClient(cfg["command"], d, cfg.get("env"))
                tools = [{"name": t["name"], "description": t.get("description", ""),
                          "parameters": t.get("inputSchema") or {"type": "object", "properties": {}}} for t in cli.tools()]
                entry = {"kind": "mcp", "client": cli, "tools": tools}
            with self.lock:
                self.live[name] = entry
            log(f"{name}: {len(tools)} tools ready")
        except Exception as e:
            with self.lock:
                self.live[name] = {"kind": "error", "tools": [], "error": str(e)}
            log(f"{name}: {e}")

    def stop(self, name):
        with self.lock:
            e = self.live.pop(name, None)
        if e and e.get("client"):
            e["client"].close()

    def set_enabled(self, name, on):
        if name in self.reg:
            self.reg[name]["enabled"] = bool(on)
            self._save()
            if on:
                threading.Thread(target=self.start, args=(name, lambda m: None), daemon=True).start()
            else:
                self.stop(name)

    def remove(self, name):
        self.stop(name)
        self.reg.pop(name, None)
        self._save()
        def force(func, path, _):
            os.chmod(path, 0o666)  # git marks its object files read-only
            func(path)
        time.sleep(0.5)  # let the stopped plugin release its files
        shutil.rmtree(os.path.join(self.dir, name), onerror=force)

    def listing(self):
        out = []
        for name, r in self.reg.items():
            e = self.live.get(name, {})
            out.append({"name": name, "repo": r["repo"], "enabled": r.get("enabled", True),
                        "tools": [t["name"] for t in e.get("tools", [])], "error": e.get("error")})
        return out

    # ---------- for the agent ----------
    def schemas(self):
        out = []
        with self.lock:
            for name, e in self.live.items():
                if not self.reg.get(name, {}).get("enabled"):
                    continue
                for t in e.get("tools", []):
                    out.append({"type": "function", "function": {
                        "name": f"{name}__{t['name']}"[:64],
                        "description": f"[plugin {name}] " + (t.get("description") or "")[:900],
                        "parameters": t.get("parameters") or {"type": "object", "properties": {}}}})
        return out

    def owns(self, tool_name):
        return "__" in tool_name and tool_name.split("__", 1)[0] in self.live

    def call(self, tool_name, args):
        name, t = tool_name.split("__", 1)
        e = self.live.get(name)
        if not e:
            return f"(plugin {name} is not running)"
        try:
            if e["kind"] == "native":
                r = e["mod"].run(t, args)
                return r if isinstance(r, dict) else str(r)
            if e["kind"] == "mcp":
                return e["client"].call(t, args)
            return f"(plugin error: {e.get('error')})"
        except Exception as ex:
            return f"(plugin error: {ex})"
