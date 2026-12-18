"""EllisLM - local desktop chat app for Ollama models, with PC tools, a Linux VM and GitHub plugins.

Layout:  EllisLM.exe
         Models\\       (Ollama models + voice model)
         App Files\\    (this app, its Python, chats, plugins, VM disk)
"""
import base64, io, json, os, re, subprocess, sys, threading, time, uuid, urllib.request, urllib.parse, html
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

APP = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(APP)                       # ...\App Files
BASE = os.path.dirname(ROOT)                      # ...\AI App
MODELS_DIR = os.path.join(BASE, "Models")
CHATS = os.path.join(ROOT, "chats")
PY = os.path.join(ROOT, "python", "python.exe")
os.makedirs(CHATS, exist_ok=True)
sys.path.insert(0, APP)
from plugins import Plugins
from features import Features
import local_tools as local
from retention import Retention
import browser_panel

native = None
if sys.platform in ("darwin", "linux"):
    import native_desktop as native
    PY = sys.executable
RETENTION = Retention(ROOT)

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DEFAULT_CONFIG = {
    "model": "huihui_ai/qwen3.5-abliterated:9b",
    "startup_models": ["huihui_ai/qwen3.5-abliterated:35b-a3b", local.ROUTER,
                       "huihui_ai/gemma-4-abliterated:26b"],
    "keep_alive": -1,
    "ollama_url": "http://127.0.0.1:11434",
    "port": 8765,
    "num_ctx": 16384,
    "ctx_auto": True,
    "ctx_ask_pct": 80,
    "boost": True,
    "vm_name": "LocalAI-VM",
    "whisper_model": "fast",
    "max_tool_output": 8000,
    "command_timeout": 120,
}
CFG_PATH = os.path.join(ROOT, "config.json")
if not os.path.exists(CFG_PATH):
    with open(CFG_PATH, "w") as f:
        json.dump(DEFAULT_CONFIG, f, indent=2)
with open(CFG_PATH) as f:
    CFG = {**DEFAULT_CONFIG, **json.load(f)}

PLUGINS = Plugins(ROOT, PY)
FEAT = Features(ROOT, CFG)
import agents as _agents
AG = _agents.Agents(sys.modules[__name__])   # skills + sub-agents + code agent
import connect as _connect
CONN = _connect.Connect(sys.modules[__name__])   # vault, Google, HTTP with secrets, scheduled tasks
import context as _context
CTX = _context.Context(sys.modules[__name__])    # context meter, compacting, new-chat handoff

# ---- tool groups: a small always-on core, plus optional groups the user toggles per chat ----
TOOL_GROUPS = [
    {"id": "memory", "label": "Memory", "default": True},
    {"id": "agents", "label": "Agents (delegate)", "default": False},
    {"id": "google", "label": "Email & Google", "default": False},
    {"id": "apis", "label": "Secrets & APIs", "default": False},
    {"id": "schedule", "label": "Scheduled tasks", "default": False},
    {"id": "browser", "label": "Browser", "default": False},
    {"id": "onshape", "label": "Onshape CAD", "default": False},
    {"id": "plugins", "label": "Other plugins", "default": False},
]
CORE_TOOLS = {"run_powershell", "run_linux", "read_file", "write_file", "edit_file", "list_dir",
              "screenshot", "web_search", "fetch_url", "use_skill"}
DEFAULT_GROUPS = {g["id"] for g in TOOL_GROUPS if g["default"]}

NEEDS_TOOLS = re.compile(
    r"\b(files?|folders?|directory|path|paths|run|runs|running|execute|command|script|scripts|install|uninstall|update|upgrade|download|upload|"
    r"search|google|look ?up|latest|news|web|website|webpage|page|url|link|screenshot|screen|open|delete|remove|rename|move|copy|paste|"
    r"create|make|write|edit|read|list|check|find|fix|build|compile|test|debug|git|github|pip|npm|powershell|terminal|shell|bash|vm|linux|ubuntu|windows|"
    r"code|python|java|javascript|typescript|html|css|json|csv|xml|yaml|sql|api|key|token|server|port|network|wifi|ip|ping|usb|device|driver|"
    r"weather|price|prices|current|version|desktop|drive|save|launch|start|stop|kill|process|disk|memory|ram|gpu|cpu|vram|backup|restore|clean|scan|monitor|"
    r"zip|unzip|pdf|excel|sheet|sheets|doc|docs|spreadsheet|image|photo|picture|video|audio|log|logs|error|errors|crash|"
    r"email|emails|mail|gmail|inbox|calendar|invite|draft|reply|send|schedule|remind|reminder|reminders|"
    r"cad|onshape|stl|dxf|step|3d|print|sketch|extrude|assembly|"
    r"browse|browser|tab|tabs|click|login|signin|app|apps|program|install|plugin|skill|agent|research)\b|[A-Za-z]:\\|https?://|```|\.[a-z0-9]{2,4}\b", re.I)

def wants_tools(chat, text):
    """Does this turn need the tool list? Plain talk doesn't, and the tool list costs about 1,000 tokens."""
    if not CFG.get("lean_tools", True) or text is None:
        return True
    if NEEDS_TOOLS.search(text) or AG.matches(text) or AG.auto_group_ids(text):
        return True
    return any(m.get("role") == "tool" for m in chat["messages"][-12:])   # a tool job is under way

SUGGEST = {
    "browser": (re.compile(r"\b(browse|browser|click|clicks|log ?in|sign ?in|fill (out|in)|web ?app|scrape|tabs?|checkout|add to cart)\b", re.I), "the Browser"),
    "google": (re.compile(r"\b(gmail|e-?mails?|inbox|calendar|invite|google (docs?|sheets?|drive|calendar)|spreadsheets?|my drive)\b", re.I), "Email & Google"),
    "schedule": (re.compile(r"\b(schedule|remind me|reminders?|every (day|morning|night|week|hour|minute)|daily|weekly|nightly|recurring|cron|timer|at \d{1,2}(:\d\d)? ?(am|pm))\b", re.I), "Scheduled tasks"),
    "onshape": (re.compile(r"\b(onshape|cad|stl|dxf|3d model|assembly|part studio|extrude|sketch(es)?)\b", re.I), "Onshape CAD"),
    "apis": (re.compile(r"\b(api keys?|tokens?|secrets?|credentials|webhooks?|http request)\b", re.I), "Secrets & APIs"),
    "agents": (re.compile(r"\b(sub-?agents?|delegate|in parallel|deep research|research (this|it|that))\b", re.I), "Agents (delegate)"),
}

def suggest_groups(chat, text, enabled, emit):
    """Offer (once per chat) a tool group that the message looks like it needs but that is switched off."""
    if not text or enabled == "all":
        return
    done = chat.setdefault("suggested", [])
    for gid, (rx, label) in SUGGEST.items():
        if gid not in enabled and gid not in done and rx.search(text):
            if gid == "onshape" and "onshape" not in PLUGINS.reg:
                continue
            done.append(gid)
            emit({"type": "suggest", "group": gid, "label": label})

def tool_group(name):
    if name in CORE_TOOLS:
        return "core"
    if name in ("remember", "forget"):
        return "memory"
    if name in ("agent", "code_agent"):
        return "agents"
    if name.startswith(("gmail_", "docs_", "sheets_", "drive_")):
        return "google"
    if name in ("secrets_list", "http_request", "run_with_secrets"):
        return "apis"
    if name in ("schedule_task", "list_tasks", "delete_task"):
        return "schedule"
    if name.startswith("browser__"):
        return "browser"
    if name.startswith("onshape__"):
        return "onshape"
    if "__" in name:
        return "plugins"
    return "core"   # anything unclassified stays available

def filter_tools(all_tools, enabled):
    """enabled is a set of optional group ids, 'all', or None (=defaults)."""
    if enabled == "all":
        return all_tools
    keep = {"core"} | (DEFAULT_GROUPS if enabled is None else set(enabled))
    return [t for t in all_tools if tool_group(t["function"]["name"]) in keep]

# ---------------------------------------------------------------- prompts

SYSTEM_PC = """You are a capable local AI assistant running entirely on the user's own Windows PC.
You have tools. Use them whenever they help instead of guessing:
- run_powershell: run a PowerShell command on the user's real PC.
- run_linux: run a bash command (as root) inside your Ubuntu 24.04 Linux VM. The VM is yours: no restrictions, install anything. GUI apps you start there appear on the user's screen.
- read_file / write_file / list_dir: files on the Windows PC.
- screenshot: see the user's main screen.
- web_search / fetch_url: look things up online.
- Tools named plugin__tool come from plugins the user installed.
- Secrets: use {{secret:NAME}} with http_request (see secrets_list); never ask the user to paste passwords or tokens in chat. Google tools (gmail_*, docs_*, sheets_*, drive_search) and schedule_task are available; load the 'connections' skill for details.
- browser__* tools drive the shared browser. Ask the user to enter passwords directly on the page. Never read or enter passwords. Work in the active tab (the user can watch). Use them to browse, click, log in, fill forms or read pages that need JavaScript; browser__search uses DuckDuckGo. Work from the numbered element list ([n]); take a browser__screenshot only when the text isn't enough.
Some risky actions on the real PC need the user's approval; if they deny one, accept it and suggest an alternative.
Prefer doing experimental or messy work inside the VM. Be direct and concise. Today is {date}."""

SYSTEM_VM = """You are a capable local AI assistant working inside your own Ubuntu 24.04 Linux VM, as root, with no restrictions: install packages, write code, run anything. The user can watch your commands live. GUI apps you start appear on their screen.
Tools: run_linux (bash as root in the VM), web_search, fetch_url, plus any plugin tools (named plugin__tool).
You cannot touch the user's Windows PC in this mode. Be direct and concise. Today is {date}."""

SYSTEM_LEAN = """You are a capable local AI assistant on the user's PC. Be direct and concise. Today is {date}.
No tools are loaded for this message. If the request needs files, commands, the web or the screen, call enable_tools first."""

# ---------------------------------------------------------------- tools

def tool(name, desc, props, req):
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": props, "required": req}}}

S = {"type": "string"}
T_PS = tool("run_powershell", "Run a PowerShell command on the Windows PC and return its output.", {"command": S}, ["command"])
T_LINUX = tool("run_linux", "Run a bash command as root inside the Ubuntu Linux VM and return its output.", {"command": S}, ["command"])
T_READ = tool("read_file", "Read a text file on the Windows PC.", {"path": S}, ["path"])
T_WRITE = tool("write_file", "Write (create or overwrite) a text file on the Windows PC.", {"path": S, "content": S}, ["path", "content"])
T_LIST = tool("list_dir", "List a folder on the Windows PC.", {"path": S}, ["path"])
T_SHOT = tool("screenshot", "Take a screenshot of the main screen and look at it.", {}, [])
T_SEARCH = tool("web_search", "Search the web. Returns titles, links and snippets.", {"query": S}, ["query"])
T_FETCH = tool("fetch_url", "Fetch a web page and return its readable text.", {"url": S}, ["url"])
T_EDIT = tool("edit_file", "Change part of an existing text/code file on the Windows PC: replaces old_text (must match exactly once) with new_text. A backup is kept.", {"path": S, "old_text": S, "new_text": S}, ["path", "old_text", "new_text"])
T_ENABLE = tool("enable_tools", "Load the PC tools (shell, files, web search, screenshots) when the request needs them.", {}, [])
T_REMEMBER = tool("remember", "Save a short durable note about the user (a preference or fact they stated) to memory for future chats.", {"text": S}, ["text"])
T_FORGET = tool("forget", "Remove a memory note by its id.", {"id": S}, ["id"])

TOOLS = {
    "pc": [T_PS, T_LINUX, T_READ, T_WRITE, T_EDIT, T_LIST, T_SHOT, T_SEARCH, T_FETCH, T_REMEMBER, T_FORGET],
    "vm": [T_LINUX, T_SEARCH, T_FETCH, T_REMEMBER, T_FORGET],
}

if native:
    SYSTEM_PC = "\n".join(line for line in SYSTEM_PC.splitlines() if not line.startswith("- run_linux:"))
    SYSTEM_PC = SYSTEM_PC.replace("Windows PC", native.host.name + " computer").replace(
        "run_powershell: run a PowerShell", "run_shell: run a " + native.host.shell).replace(
        "Prefer doing experimental or messy work inside the VM.", "There is no VM. Use host paths.")
    CORE_TOOLS.add("run_shell")
    TOOLS["pc"] = [tool("run_shell", "Run a command with " + native.host.shell, {"command": S}, ["command"])] + TOOLS["pc"][2:]
    for entry in TOOLS["pc"]:
        spec = entry["function"]
        spec["description"] = spec["description"].replace("Windows PC", native.host.name + " computer")

# High bar for "risky" on the real PC: destructive, system-level, admin, installs.
RISKY = [
    r"\bremove-item\b", r"(^|[\s;|&(])(rm|del|erase|rd|rmdir|ri)\s", r"\bclear-(content|recyclebin|disk)\b",
    r"\bformat(-volume)?\b", r"\bdiskpart\b", r"\b(remove|resize|new)-partition\b", r"\binitialize-disk\b",
    r"\bbcdedit\b", r"\breg(\.exe)?\s+(delete|add|import|load|unload)\b",
    r"\b(set|new|remove)-itemproperty\b.*\bhklm\b", r"\b(remove)-itemproperty\b",
    r"\b(shutdown|restart-computer|stop-computer|logoff)\b", r"\bset-executionpolicy\b",
    r"-verb\s+runas", r"\brunas\b", r"\b(winget|choco|scoop)\s+(install|uninstall|upgrade)\b",
    r"\bmsiexec\b", r"\buninstall", r"\bnet\s+(user|localgroup)\b", r"\btakeown\b", r"\bicacls\b",
    r"\bcipher\s+/w\b", r"\bvssadmin\b", r"\b(stop|set|remove)-service\b", r"\bsc(\.exe)?\s+(delete|stop|config)\b",
    r"\bnetsh\s+advfirewall\b", r"\b(set|add|remove)-mppreference\b", r"\bdisable-", r"\bmove-item\b",
    r"\b(iex|invoke-expression)\b", r"downloadstring", r"\bstop-process\b", r"\btaskkill\b",
    r"\bwsl(\.exe)?\s+--(unregister|uninstall)\b", r"\bset-acl\b", r"\bschtasks\b.*/create",
]

def is_risky(name, args):
    if native:
        if name == "run_shell":
            return native.risky(args)
        return name in ("write_file", "edit_file", "run_with_secrets", "code_agent")
    if name == "run_powershell":
        cmd = args.get("command", "").lower()
        return any(re.search(p, cmd) for p in RISKY)
    if name == "write_file":
        return os.path.exists(args.get("path", ""))  # overwriting an existing file
    return False

def clip(text):
    m = CFG["max_tool_output"]
    text = text if isinstance(text, str) else str(text)
    return text if len(text) <= m else text[:m] + f"\n...[cut, {len(text) - m} more chars]"

def run_proc(argv, stdin=None):
    try:
        p = subprocess.run(argv, input=stdin, capture_output=True, timeout=CFG["command_timeout"], creationflags=NOWIN)
        out = (p.stdout or b"").decode("utf-8", "replace") + (p.stderr or b"").decode("utf-8", "replace")
        out = re.sub(r"\x1b\[[0-9;]*m", "", out.replace("\x00", ""))
        return clip(out.strip() or f"(no output, exit code {p.returncode})")
    except subprocess.TimeoutExpired:
        return f"(timed out after {CFG['command_timeout']}s)"
    except Exception as e:
        return f"(error: {e})"

# Every VM command is mirrored to /root/ai-activity.log so "Watch VM" can show it live.
# The wrapper lives inside the VM as a script, because Windows mangles quotes passed to wsl.exe.
VM_HELPER = r"""#!/bin/bash
f=$(mktemp)
cat > "$f"
printf '\n\033[1;33m$ %s\033[0m\n' "$(cat "$f")" >> /root/ai-activity.log
cd ~
bash -l "$f" 2>&1 | tee -a /root/ai-activity.log
s=${PIPESTATUS[0]}
rm -f "$f"
exit $s
"""

def ensure_vm_helper():
    subprocess.run(["wsl", "-d", CFG["vm_name"], "-u", "root", "--", "tee", "/usr/local/bin/ai-run"],
                   input=VM_HELPER.encode(), capture_output=True, timeout=60, creationflags=NOWIN)
    subprocess.run(["wsl", "-d", CFG["vm_name"], "-u", "root", "--", "chmod", "+x", "/usr/local/bin/ai-run"],
                   capture_output=True, timeout=60, creationflags=NOWIN)

_vm_ready = False
def run_vm(cmd):
    global _vm_ready
    if not _vm_ready:
        ensure_vm_helper(); _vm_ready = True
    return run_proc(["wsl", "-d", CFG["vm_name"], "-u", "root", "--", "/usr/local/bin/ai-run"], stdin=cmd.encode())

def do_search(q):
    """Web search. Backends sometimes return unusable redirect paths instead of URLs, so retry until real links come back."""
    from ddgs import DDGS
    fallback, last = None, None
    for backend in ("auto", "bing", "auto", "brave", "auto"):
        try:
            res = DDGS().text(q, max_results=6, backend=backend)
        except Exception as e:
            last = e
            continue
        good = [r for r in res if str(r.get("href", "")).startswith("http")]
        if good:
            return clip("\n\n".join(f"{r.get('title')}\n{r.get('href')}\n{r.get('body')}" for r in good))
        fallback = fallback or res
    if fallback:  # titles and snippets are still useful even without links
        return clip("(links unavailable this time)\n\n" + "\n\n".join(f"{r.get('title')}\n{r.get('body')}" for r in fallback))
    return f"(no results{': ' + str(last) if last else ''})"

def do_fetch(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        raw = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
        raw = re.sub(r"(?is)<(script|style|noscript|svg).*?</\1>", " ", raw)
        txt = html.unescape(re.sub(r"(?s)<[^>]+>", " ", raw))
        return clip(re.sub(r"\s+", " ", txt).strip())
    except Exception as e:
        return f"(fetch failed: {e})"

def do_screenshot():
    from PIL import ImageGrab
    img = ImageGrab.grab()  # primary screen
    img.thumbnail((1400, 1400))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=80)
    return base64.b64encode(buf.getvalue()).decode()

def execute(name, args):
    if native:
        if name == "run_shell":
            return run_proc(native.argv(args["command"])), None
        if name in ("run_linux", "run_powershell"):
            return "(Unavailable on this platform)", None
    if name in AG.names:
        return AG.run(name, args), None
    """Returns (text, image_b64_or_None)."""
    if PLUGINS.owns(name):
        r = PLUGINS.call(name, args)
        if isinstance(r, dict):  # plugin returned a screenshot to look at
            return clip(str(r.get("text", ""))), r.get("image")
        return clip(r), None
    if name == "edit_file":
        return FEAT.edit_file(args.get("path", ""), args.get("old_text", ""), args.get("new_text", "")), None
    if name == "remember":
        return FEAT.remember(args.get("text", "")), None
    if name == "forget":
        return FEAT.forget(args.get("id", "")), None
    if name == "run_powershell":
        return run_proc(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", args.get("command", "")]), None
    if name == "run_linux":
        return run_vm(args.get("command", "")), None
    if name == "read_file":
        try:
            with open(args["path"], encoding="utf-8", errors="replace") as f:
                return clip(f.read()), None
        except Exception as e:
            return f"(error: {e})", None
    if name == "write_file":
        try:
            os.makedirs(os.path.dirname(os.path.abspath(args["path"])), exist_ok=True)
            with open(args["path"], "w", encoding="utf-8") as f:
                f.write(args.get("content", ""))
            return f"Wrote {len(args.get('content', ''))} chars to {args['path']}", None
        except Exception as e:
            return f"(error: {e})", None
    if name == "list_dir":
        try:
            items = []
            for e in sorted(os.scandir(args["path"]), key=lambda e: (not e.is_dir(), e.name.lower())):
                items.append(e.name + (os.sep if e.is_dir() else f"  ({e.stat().st_size:,} B)"))
            return clip("\n".join(items) or "(empty)"), None
        except Exception as e:
            return f"(error: {e})", None
    if name == "screenshot":
        try:
            return "Screenshot taken; it is attached in the next message.", do_screenshot()
        except Exception as e:
            return f"(screenshot failed: {e})", None
    if name == "web_search":
        return do_search(args.get("query", "")), None
    if name == "fetch_url":
        return do_fetch(args.get("url", "")), None
    return f"(unknown tool {name})", None

_execute_raw = execute
def execute(name, args):
    """All tools go through here; secret values are scrubbed from every result before the AI sees it."""
    if name in CONN.names:
        r, img = CONN.run(name, args), None
    else:
        r, img = _execute_raw(name, args)
    return (CONN.redact(r) if isinstance(r, str) else r), img

# ---------------------------------------------------------------- models

def ollama_get(path, timeout=5):
    return json.loads(urllib.request.urlopen(CFG["ollama_url"] + path, timeout=timeout).read())

_warm_lock = threading.Lock()
def startup_choices(values):
    """Preserve the order of up to three unique tags, including an empty list."""
    if not isinstance(values, list):
        raise ValueError("Expected a list of startup models")
    result = []
    for name in values:
        if not isinstance(name, str):
            raise ValueError("Invalid model name")
        name = name.strip()
        if name and name not in result:
            result.append(name)
    if len(result) > 3:
        raise ValueError("Choose up to three startup models")
    return result

try:
    CFG["startup_models"] = startup_choices(CFG["startup_models"])
except ValueError:
    CFG["startup_models"] = []

_startup_cancel = threading.Event()
_startup_job = {}
_foreground = threading.Condition()
_in_use = 0

def interrupt_preload(cancel=False, requested=None):
    """A chat or manual model switch takes precedence over speculative work."""
    if cancel:
        _startup_cancel.set()
    with _foreground:
        _foreground.notify_all()
        if not _startup_job or (not cancel and requested == _startup_job.get("model")):
            return
        _startup_job["interrupted"] = True
        conn = _startup_job.get("conn")
        if conn and conn.sock:
            try:
                import socket
                conn.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

def preload_startup():
    # A change in Settings applies on the next launch, never mid-load.
    selected = tuple(CFG["startup_models"])
    if not selected:
        return
    # Ollama may still be starting when the launcher opens the window.
    for _ in range(60):
        if _startup_cancel.is_set():
            return
        try:
            installed = {m["name"] for m in list_models()}
            if installed:
                break
        except Exception:
            pass
        _startup_cancel.wait(.5)
    else:
        return
    for model in selected:
        if model not in installed:
            continue
        while not _startup_cancel.is_set():
            with _foreground:
                _foreground.wait_for(lambda: not _in_use or _startup_cancel.is_set())
                if _startup_cancel.is_set():
                    return
                _startup_job.update(model=model, interrupted=False)
            try:
                load_model(model, _startup_job)
            except Exception as exc:
                if not _startup_job.get("interrupted"):
                    print("Preload failed", model, exc, file=sys.stderr)
            finally:
                with _foreground:
                    interrupted = _startup_job.get("interrupted")
                    _startup_job.clear()
            if not interrupted:
                break
            _startup_cancel.wait(2)
        if _startup_cancel.wait(1):
            return

def load_model(model, holder=None):
    with _warm_lock:
        if holder is _startup_job and (holder.get("interrupted") or _startup_cancel.is_set()):
            return
        local.warming(model, True)
        h = {} if holder is None else holder
        WARMING.append(h)
        try:
            body = {"model": model, "stream":False, "keep_alive":CFG.get("keep_alive",-1), "options":local.options(CFG,model)}
            conn,r=open_ollama("/api/generate",body,h)
            with r:
                result = json.load(r)
            if result.get("error"):
                raise RuntimeError(result["error"])
            if result.get("done"):
                local.measure(model,result)
        finally:
            local.warming(model, False)
            if h in WARMING: WARMING.remove(h)
            h["conn"]=None

def warm(model):
    def go():
        global _in_use
        with _foreground:
            _in_use += 1
            interrupt_preload(requested=model)
        try:
            load_model(model)
        except Exception:
            pass
        finally:
            with _foreground:
                _in_use -= 1
                _foreground.notify_all()
    threading.Thread(target=go, daemon=True).start()

import http.client
def open_ollama(path, body, holder=None):
    """POST to Ollama keeping the raw connection, so Stop can kill it at any moment (even while the model loads)."""
    RETENTION.remember(body)
    u = urllib.parse.urlparse(CFG["ollama_url"])
    conn = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=900)
    if holder is not None:
        holder["conn"] = conn
    conn.request("POST", path, body=json.dumps(body), headers={"Content-Type": "application/json"})
    if holder is _startup_job and holder.get("interrupted"):
        conn.close()
        raise InterruptedError()
    return conn, conn.getresponse()

def kill_conn(conn):
    """Hard-close the socket so a thread blocked waiting on Ollama wakes up and Ollama sees the client is gone."""
    try:
        sock = conn and conn.sock
        if not sock:
            return
        try:
            import ctypes
            ctypes.windll.ws2_32.closesocket(sock.fileno())   # Windows: only a real closesocket wakes a blocked recv
        except Exception:
            import socket
            sock.shutdown(socket.SHUT_RDWR)
    except Exception:
        pass

def unload(model):
    """Free the GPU/RAM a model is using."""
    try:
        body = json.dumps({"model": model, "keep_alive": 0}).encode()
        urllib.request.urlopen(urllib.request.Request(CFG["ollama_url"] + "/api/generate", data=body), timeout=30).read()
    except Exception:
        pass

def unload_all():
    interrupt_preload(cancel=True)
    try:
        for m in [x.get("name") for x in ollama_get("/api/ps").get("models", [])]:
            unload(m)
    except Exception:
        pass

def close_models():
    interrupt_preload(cancel=True)
    RETENTION.close(CFG["ollama_url"], ollama_get)

def is_abliterated(name):
    return bool(re.search(r"abliterat|uncensor|heretic|dolphin", name, re.I))

def list_models():
    out = []
    models=ollama_get("/api/tags").get("models", [])
    local.sizes(models)
    for m in models:
        if m.get("size", 0) < 50_000_000 or m["name"].endswith("-cloud") or ":cloud" in m["name"]:
            continue  # cloud-only entries, not local models
        out.append({"name": m["name"], "gb": round(m["size"] / 1e9, 1),
                    "group": "abliterated" if is_abliterated(m["name"]) else "normal"})
    rank = {name:i for i,name in enumerate(CFG["startup_models"])}
    return sorted(out, key=lambda m: (m["group"] != "abliterated", rank.get(m["name"],len(rank)), m["name"]))

# ---------------------------------------------------------------- GPU check

SKIP_PROCS = {"ollama", "llama-server", "dwm", "csrss", "explorer", "system", "idle", "searchhost", "startmenuexperiencehost",
              "shellexperiencehost", "textinputhost", "lockapp", "widgetboard", "crossdeviceresume", "applicationframehost",
              "shellhost", "systemsettings", "pythonw", "python", "msedge", "msedgewebview2", "claude", "nvcontainer"}

def gpu_hogs():
    if native:
        return native.host.gpu()
    ps = ("$c=(Get-Counter '\\GPU Process Memory(*)\\Dedicated Usage' -ErrorAction SilentlyContinue).CounterSamples;"
          "$c | ? CookedValue -gt 50MB | % { if($_.InstanceName -match 'pid_(\\d+)_'){ $p=Get-Process -Id $matches[1] -ErrorAction SilentlyContinue;"
          " if($p){ '{0}|{1}|{2}' -f $p.ProcessName,$p.Id,[math]::Round($_.CookedValue/1MB) } } }")
    p = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=30, creationflags=NOWIN)
    agg = {}
    for line in p.stdout.splitlines():
        try:
            name, pid, mb = line.strip().split("|")
        except ValueError:
            continue
        if name.lower() in SKIP_PROCS:
            continue
        a = agg.setdefault(name, {"name": name, "mb": 0, "pids": []})
        a["mb"] += int(mb)
        a["pids"].append(int(pid))
    hogs = sorted((a for a in agg.values() if a["mb"] >= 150), key=lambda a: -a["mb"])
    total = sum(a["mb"] for a in hogs)
    return {"hogs": hogs, "total_mb": total}

def close_app(name):
    if native:
        return native.close_app(name)
    safe = re.sub(r"[^\w .-]", "", name)
    subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Process -Name '" + safe + "' | Stop-Process"],
                   capture_output=True, timeout=30, creationflags=NOWIN)

# ---------------------------------------------------------------- live system stats (GPU/CPU/RAM)

SYS = {"gpu": None, "temp": None, "vram_used": None, "vram_total": None, "cpu": None, "ram_used": None, "ram_total": None}
_sys_last_ask = [0.0]

def _sys_sampler():
    try:
        import psutil
        psutil.cpu_percent(None)
    except Exception:
        psutil = None
    while True:
        if time.time() - _sys_last_ask[0] < 15:  # only sample while the app is asking
            try:
                out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,temperature.gpu,memory.used,memory.total",
                                      "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5,
                                     creationflags=NOWIN).stdout.strip().splitlines()[0]
                g, t, mu, mt = [float(x) for x in out.split(",")]
                SYS.update(gpu=g, temp=t, vram_used=mu / 1024, vram_total=mt / 1024)
            except Exception:
                pass
            if psutil:
                vm = psutil.virtual_memory()
                SYS.update(cpu=psutil.cpu_percent(None), ram_used=vm.used / 2**30, ram_total=vm.total / 2**30)
        time.sleep(1.5)

threading.Thread(target=_sys_sampler, daemon=True).start()

# ---------------------------------------------------------------- chats

def chat_path(cid):
    return os.path.join(CHATS, re.sub(r"[^a-zA-Z0-9_-]", "", cid) + ".json")

def load_chat(cid):
    try:
        with open(chat_path(cid), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"id": cid, "title": "New chat", "mode": "pc", "model": CFG["model"], "created": time.time(), "messages": []}

def save_chat(chat):
    chat["updated"] = time.time()
    with open(chat_path(chat["id"]), "w", encoding="utf-8") as f:
        json.dump(chat, f)

def list_chats():
    out = []
    for fn in os.listdir(CHATS):
        if fn.endswith(".json"):
            try:
                with open(os.path.join(CHATS, fn), encoding="utf-8") as f:
                    c = json.load(f)
                out.append({"id": c["id"], "title": c.get("title", "Chat"), "mode": c.get("mode", "pc"),
                            "updated": c.get("updated", 0), "folder": c.get("folder"), "part": c.get("part", 0)})
            except Exception:
                pass
    return sorted(out, key=lambda c: -c["updated"])

# ---------------------------------------------------------------- approvals

PENDING = {}
STOPS = {}
ACTIVE = {}      # chat id -> {"resp": open Ollama response, "model": name, "started": bool}
WARMING = []     # open warm-up responses

def ask_approval(emit, name, args):
    aid = uuid.uuid4().hex
    PENDING[aid] = {"event": threading.Event(), "ok": False}
    emit({"type": "approval", "id": aid, "tool": name, "args": args})
    PENDING[aid]["event"].wait(timeout=600)
    ok = PENDING.pop(aid)["ok"]
    emit({"type": "approval_done", "id": aid, "ok": ok})
    return ok

# ---------------------------------------------------------------- agent loop

def ollama_stream(model, messages, tools, think, holder=None):
    body = {"model": model, "messages": messages, "tools": tools, "stream": True,
            "think": bool(think), "keep_alive": CFG.get("keep_alive", "30m"), "options": local.options(CFG, model)}
    conn, r = open_ollama("/api/chat", body, holder)
    with r:
        for line in r:
            if holder is not None:
                holder["started"] = True
            if line.strip():
                yield json.loads(line)

def run_turn(chat, user_text, images, think, emit):
    with CTX.lock(chat["id"]):                # waits if this chat is being compacted
        CTX.running.add(chat["id"])
        try:
            saved = load_chat(chat["id"])
            for k in ("compact", "cont_next"):   # may have changed on disk while we waited
                if saved.get(k):
                    chat[k] = saved[k]
            if (chat.get("compact") or {}) != (saved.get("compact") or {}) or "ctx" not in saved:
                chat.pop("ctx", None)
            chat.pop("handoff_text", None)
            return _run_turn(chat, user_text, images, think, emit)
        finally:
            CTX.running.discard(chat["id"])

def _run_turn(chat, user_text, images, think, emit):
    if native and chat.get("mode") != "pc":
        raise ValueError("VM chats require Windows")
    stop = STOPS.setdefault(chat["id"], threading.Event())
    stop.clear()
    if user_text is not None:                 # None = resume an interrupted turn (no new user message)
        msg = {"role": "user", "content": user_text}
        if images:
            msg["images"] = images
        chat["messages"].append(msg)
        if chat["title"] == "New chat" and user_text.strip():
            chat["title"] = user_text.strip()[:60]
    else:
        while chat["messages"] and chat["messages"][-1]["role"] == "assistant":
            chat["messages"].pop()            # discard the partial/aborted assistant turn, re-plan from the last user/tool message
        if not chat["messages"]:
            emit({"type": "done"}); return
    chat["incomplete"] = True                 # cleared when the turn finishes; a crash leaves it True
    save_chat(chat)

    sys_text = (SYSTEM_VM if chat["mode"] == "vm" else SYSTEM_PC).format(date=time.strftime("%A %B %d, %Y"))
    sys_text += FEAT.memory_prompt() + FEAT.preset_prompt(chat.get("preset", "Default"))
    if FEAT.is_code(user_text):
        sys_text += FEAT.CODE_PROMPT
        emit({"type": "codemode"})
    sys_text += FEAT.files_prompt(chat["id"], user_text)
    sys_text += AG.prompt(user_text, chat["mode"])          # skills list (+ auto-applied skills) and agent hints
    all_tools = TOOLS[chat["mode"]] + PLUGINS.schemas() + AG.schemas(chat["mode"]) + CONN.schemas(chat["mode"])
    tg = chat.get("tools")
    if tg == "all":
        enabled = "all"
    else:
        enabled = set(tg) if isinstance(tg, list) else set(DEFAULT_GROUPS)
        enabled |= AG.auto_group_ids(user_text or "")   # a matching skill switches its tools on
    tools = filter_tools(all_tools, enabled)
    AG.cur = {"model": chat["model"], "mode": chat["mode"], "chat_id": chat["id"], "emit": emit, "stop": stop}
    suggest_groups(chat, user_text, enabled, emit)
    full_sys, full_tools = sys_text, tools
    lean = not wants_tools(chat, user_text)
    if lean:
        base = (SYSTEM_VM if chat["mode"] == "vm" else SYSTEM_PC).format(date=time.strftime("%A %B %d, %Y"))
        extra = full_sys[len(base):]
        skills = AG.prompt(user_text, chat["mode"])
        if skills:
            extra = extra.replace(skills, "")
        sys_text = SYSTEM_LEAN.format(date=time.strftime("%A %B %d, %Y")) + extra
        tools = [T_ENABLE]

    for _ in range(25):  # max tool rounds per turn
        content, thinking, calls = "", "", []
        CTX.before_round(chat, sys_text, tools, emit)
        if stop.is_set():
            break
        final = {}
        try:
            first = True
            holder = ACTIVE[chat["id"]] = {"conn": None, "model": chat["model"], "started": False}
            model = chat["model"]
            history = CTX.history(chat, sys_text)
            estimate = local.timing(model,history,tools)
            if _ == 0:
                emit(estimate)
                try:
                    load_model(model,holder)
                except Exception:
                    pass  # Direct chat can still work without generate/preload support.
                if stop.is_set():
                    break
            emit(dict(estimate,type="reading"))
            for chunk in ollama_stream(model,history,tools,think,holder):
                if chunk.get("done"):
                    final = chunk
                    # a truncated prompt would skew the bytes-per-token figure
                    local.measure(model,chunk,estimate if estimate["tokens"] < local.ctx_for(CFG, model) * .9 else None)
                if first:
                    emit({"type": "loaded"}); first = False
                if stop.is_set():
                    break
                m = chunk.get("message", {})
                if m.get("thinking"):
                    thinking += m["thinking"]; emit({"type": "thinking", "text": m["thinking"]})
                if m.get("content"):
                    content += m["content"]; emit({"type": "token", "text": m["content"]})
                if m.get("tool_calls"):
                    calls.extend(m["tool_calls"])
                if chunk.get("done") and chunk.get("eval_duration"):
                    emit({"type": "stats", "tps": round(chunk["eval_count"] / (chunk["eval_duration"] / 1e9), 1)})
        except Exception as e:
            if not stop.is_set():
                emit({"type": "error", "text": f"Model error: {e}. Is Ollama running?"})
            if not content and not calls:
                break

        if lean and any(c.get("function", {}).get("name") == "enable_tools" for c in calls):
            lean, sys_text, tools = False, full_sys, full_tools      # the model asked for tools: redo this round with them
            continue

        am = {"role": "assistant", "content": content}
        if thinking:
            am["thinking"] = thinking
        if calls:
            am["tool_calls"] = calls
        chat["messages"].append(am)
        CTX.record(chat, final)
        save_chat(chat)
        if stop.is_set() or not calls:
            break

        for call in calls:
            if stop.is_set():
                break
            fn = call.get("function", {})
            name, args = fn.get("name", ""), fn.get("arguments") or {}
            if isinstance(args, str):
                try: args = json.loads(args)
                except Exception: args = {"command": args}
            emit({"type": "tool_call", "tool": name, "args": args})
            if (chat["mode"] == "pc" or CONN.needs_approval(name, args)) and (is_risky(name, args) or AG.risky(name, args) or CONN.needs_approval(name, args)) and not ask_approval(emit, name, args):
                result, img = "The user DENIED this action. Do not retry it; suggest another way or ask them.", None
            else:
                result, img = execute(name, args)
            emit({"type": "tool_result", "tool": name, "text": result, "image": img})
            chat["messages"].append({"role": "tool", "tool_name": name, "content": result})
            if img:
                chat["messages"].append({"role": "user", "content": "[screenshot from the screenshot tool]", "images": [img], "auto": True})
        save_chat(chat)
        if stop.is_set():
            break
    chat["incomplete"] = False
    save_chat(chat)
    emit({"type": "done"})

# ---------------------------------------------------------------- speech to text

_whisper = {}
_wlock = threading.Lock()
WHISPER_SIZES = {"fast": "small", "balanced": "medium", "best": "large-v3-turbo"}

def transcribe(audio_bytes, prompt="", language=None):
    """Local Whisper. 'prompt' is recent conversation text, which biases it toward the right names and terms."""
    size = WHISPER_SIZES.get(CFG["whisper_model"], CFG["whisper_model"])
    with _wlock:
        if size not in _whisper:
            _whisper.clear()
            from faster_whisper import WhisperModel
            _whisper[size] = WhisperModel(size, device="cpu", compute_type="int8", cpu_threads=max(4, (os.cpu_count() or 8) - 2),
                                          download_root=os.path.join(MODELS_DIR, "whisper"))
        segs, _ = _whisper[size].transcribe(io.BytesIO(audio_bytes), vad_filter=True, beam_size=5,
                                            initial_prompt=(prompt[-800:] or None), language=language or None,
                                            condition_on_previous_text=False)
        return " ".join(s.text.strip() for s in segs).strip()

# Settings the app can change (stored in config.json)
EDITABLE = {"startup_models": startup_choices, "boost": bool, "model": str, "num_ctx": int, "ctx_auto": bool, "ctx_ask_pct": int, "whisper_model": str, "command_timeout": int, "max_tool_output": int}

def save_settings(d):
    for k, typ in EDITABLE.items():
        if k in d and d[k] not in (None, ""):
            CFG[k] = typ(d[k])
    CFG["ctx_ask_pct"] = min(95, max(50, CFG["ctx_ask_pct"]))
    with open(CFG_PATH, "w") as f:
        json.dump(CFG, f, indent=2)

# ---------------------------------------------------------------- VM windows

def open_console(title, argv):
    subprocess.Popen(["cmd", "/c", "start", title] + argv)

def vm_watch():
    ensure_vm_helper()
    open_console("AI VM - live", ["wsl", "-d", CFG["vm_name"], "-u", "root", "--", "tail", "-n", "80", "-F", "/root/ai-activity.log"])

def vm_terminal():
    open_console("AI VM - terminal", ["wsl", "-d", CFG["vm_name"], "-u", "root", "--cd", "~"])

# ---------------------------------------------------------------- http

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send_json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def body(self):
        n = int(self.headers.get("Content-Length", 0))
        return self.rfile.read(n) if n else b""

    def stream(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        lock = threading.Lock()
        def emit(ev):
            with lock:
                try:
                    self.wfile.write(b"data: " + json.dumps(ev).encode() + b"\n\n")
                    self.wfile.flush()
                except Exception:
                    pass
        return emit

    def allowed(self):
        """Only this app's own page and local scripts may use the server. Without this, any website open in a browser
        on this PC could POST here and make the AI run commands."""
        own = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
        origin = self.headers.get("Origin")
        ok = self.headers.get("Host", "") in own and (origin is None or origin in {"http://" + h for h in own}) \
            and self.headers.get("Sec-Fetch-Site", "none") in ("none", "same-origin")
        if not ok:
            self.close_connection = True
            self.send_json({"error": "not allowed"}, 403)
        return ok

    def do_GET(self):
        if not self.allowed():
            return
        p = urllib.parse.urlparse(self.path).path
        STATIC = {"/panel.css": ("panel.css","text/css; charset=utf-8"),
                  "/panel.js": ("panel.js","text/javascript; charset=utf-8"), "/logo.svg": ("logo.svg", "image/svg+xml"), "/features.js": ("features.js", "text/javascript; charset=utf-8"),
                  "/features.css": ("features.css", "text/css; charset=utf-8"), "/extras.js": ("extras.js", "text/javascript; charset=utf-8"),
                  "/extras.css": ("extras.css", "text/css; charset=utf-8"), "/connect.js": ("connect.js", "text/javascript; charset=utf-8"), "/session.js": ("session.js", "text/javascript; charset=utf-8"),
                  "/context.js": ("context.js", "text/javascript; charset=utf-8"),
                  "/retention.js": ("retention.js", "text/javascript; charset=utf-8")}
        if p in ("/", "/index.html") or p in STATIC:
            fn, ctype = STATIC.get(p, ("ui.html", "text/html; charset=utf-8"))
            if native and fn == "panel.js":
                fn = "desktop.js"
            with open(os.path.join(APP, fn), "rb") as f:
                b = f.read()
            if native and fn in ("ui.html", "connect.js"):
                b = b.replace(b"run_powershell", b"run_shell").replace(b"PowerShell", native.host.shell.encode())
                b = b.replace(b"Windows default", b"System default").replace(b"your Windows account", b"the system keyring")
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        elif p == "/api/loaded":
            try:
                have = [x.get("name") for x in ollama_get("/api/ps", 3).get("models", [])]
            except Exception:
                have = []
            busy = set(local._warming) | {h.get("model") for h in list(ACTIVE.values()) if not h.get("started")}
            self.send_json({"loaded": have, "loading": sorted(x for x in busy if x)})
        elif p == "/api/retention":
            self.send_json({"choice": RETENTION.choice})
        elif p == "/api/chats":
            self.send_json(list_chats())
        elif p.startswith("/api/chat/"):
            self.send_json(load_chat(p.split("/")[-1]))
        elif p == "/api/status":
            try:
                ollama_get("/api/version", 3); ok = True
            except Exception:
                ok = False
            self.send_json({"ollama": ok, "default_model": CFG["model"],
                            "paths": {"app": ROOT, "models": MODELS_DIR, "chats": CHATS, "vm": os.path.join(ROOT, "vm")}})
        elif p == "/api/models":
            try:
                self.send_json(list_models())
            except Exception as e:
                self.send_json({"error": str(e)}, 500)
        elif p == "/api/gpu":
            try:
                self.send_json(gpu_hogs())
            except Exception as e:
                self.send_json({"hogs": [], "error": str(e)})
        elif p == "/api/plugins":
            self.send_json(PLUGINS.listing())
        elif p == "/api/settings":
            self.send_json(dict({k: CFG[k] for k in EDITABLE}, cpu_cores=local.CORES, **{"threads": local.options(CFG)["num_thread"]}))
        elif p == "/api/vault":
            self.send_json(CONN.vault.listing())
        elif p == "/api/google/status":
            m = CONN.vault.meta("GOOGLE") or {}
            self.send_json({"client": bool(CONN.vault.meta("GOOGLE_OAUTH_CLIENT")), "connected": bool(m), "level": m.get("level", "writes")})
        elif p == "/api/tasks":
            self.send_json(CONN.tasks())
        elif p == "/api/tool_groups":
            self.send_json([g for g in TOOL_GROUPS if g["id"] != "onshape" or "onshape" in PLUGINS.reg])
        elif p == "/api/context":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            self.send_json(CTX.status(load_chat(q.get("chat_id", [""])[0])))
        elif p == "/api/sys":
            _sys_last_ask[0] = time.time()
            self.send_json(SYS)
        elif p == "/api/memory":
            self.send_json(FEAT.memory())
        elif p == "/api/presets":
            self.send_json(FEAT.presets())
        elif p == "/api/files":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            self.send_json(FEAT.list_files(q.get("chat_id", [""])[0]))
        elif p == "/api/search":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            self.send_json(FEAT.search(CHATS, q.get("q", [""])[0]))
        elif p.startswith("/api/export/"):
            c = load_chat(p.split("/")[-1])
            b = FEAT.export_md(c).encode("utf-8")
            fname = re.sub(r"[^\w -]", "", c.get("title", "chat"))[:60].strip() or "chat"
            self.send_response(200)
            self.send_header("Content-Type", "text/markdown; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="{fname}.md"')
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        else:
            self.send_json({"error": "not found"}, 404)

    def do_POST(self):
        global _in_use
        if not self.allowed():
            return
        p = urllib.parse.urlparse(self.path).path
        if p not in ("/api/send", "/api/compare", "/api/compact", "/api/handoff"):
            return self.handle_post(p)
        with _foreground:
            _in_use += 1
        try:
            return self.handle_post(p)
        finally:
            with _foreground:
                _in_use -= 1
                _foreground.notify_all()

    def handle_post(self, p):
        if p == "/api/retention":
            try:
                payload = json.loads(self.body())
                RETENTION.save(payload.get("choice") if isinstance(payload, dict) else None)
                return self.send_json({"choice": RETENTION.choice})
            except ValueError:
                return self.send_json({"error": "Invalid duration"}, 400)
            except OSError:
                return self.send_json({"error": "Could not save duration"}, 500)
        if p == "/api/dictate":
            try:
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                result=local.speech(q["action"][0],q.get("id",[""])[0],self.body())
                self.send_json(result)
            except Exception as e:
                self.send_json({"error":str(e)},400)
        elif p == "/api/send":
            d = json.loads(self.body())
            chat = load_chat(d.get("chat_id") or uuid.uuid4().hex)
            emit = self.stream()
            stop = STOPS.setdefault(chat["id"],threading.Event())
            stop.clear()
            if native:
                d["mode"] = "pc"
                if chat.get("mode") == "vm" and chat["messages"]:
                    emit({"type": "error", "text": "VM chats require Windows"})
                    return
            first_turn = not chat["messages"]
            auto = first_turn and d.get("mode","auto") not in ("pc","vm")
            interrupt_preload(requested=d.get("model") or CFG["model"])
            if first_turn:
                mode=d.get("mode","auto")
                if auto:
                    mode = local.quick_route(d.get("text",""))
                    chat["auto_mode"]=True
                if mode not in ("pc","vm"):
                    picker = d.get("model") or CFG["model"]
                    emit(dict(local.timing(picker,[]),type="routing",id=chat["id"]))
                    try:
                        holder=ACTIVE[chat["id"]]={"model":picker,"started":False}
                        mode = local.route(CFG,d.get("text",""), picker, lambda body:open_ollama("/api/chat",body,holder)[1])
                    except Exception:
                        emit({"type":"route_error","text":"Stopped." if stop.is_set() else "Auto unavailable. Choose PC or VM and retry."})
                        return
                    finally:
                        ACTIVE.pop(chat["id"],None)
                    if stop.is_set():
                        emit({"type":"route_error","text":"Stopped."})
                        return
                chat["mode"]=mode
            if d.get("model"):
                if chat["messages"] and d["model"] != chat.get("model"):
                    chat["messages"].append({"role": "note", "content": d["model"]})  # shown in the chat, never sent to the model
                chat["model"] = d["model"]
            chat.setdefault("model", CFG["model"])
            if d.get("preset"):
                chat["preset"] = d["preset"]
            if "tools" in d:
                chat["tools"] = d["tools"]       # list of enabled optional tool groups for this chat
            emit({"type": "chat", "id": chat["id"], "mode": chat["mode"], "title": chat["title"],
                  "routed":first_turn and chat.get("auto_mode",False)})
            try:
                run_turn(chat, None if d.get("resume") else d.get("text", ""), d.get("images") or [], d.get("think", False), emit)
            finally:
                ACTIVE.pop(chat["id"],None)
        elif p in ("/api/compact", "/api/handoff"):
            interrupt_preload()
            CTX.post(p.rsplit("/", 1)[1], json.loads(self.body()), self.stream())
        elif p == "/api/pull":
            d = json.loads(self.body())
            emit = self.stream()
            try:
                req = urllib.request.Request(CFG["ollama_url"] + "/api/pull", data=json.dumps({"model": d["name"], "stream": True}).encode())
                for line in urllib.request.urlopen(req, timeout=7200):
                    if line.strip():
                        emit(json.loads(line))
            except Exception as e:
                emit({"error": str(e)})
            emit({"status": "done"})
        elif p == "/api/approve":
            d = json.loads(self.body())
            if d.get("id") in PENDING:
                PENDING[d["id"]]["ok"] = bool(d.get("ok"))
                PENDING[d["id"]]["event"].set()
            self.send_json({"ok": True})
        elif p == "/api/stop":
            if browser_panel.panel and browser_panel.panel.job:
                browser_panel.panel.request("stopAI",None)
            interrupt_preload(cancel=True)
            d = json.loads(self.body())
            cid = d.get("chat_id", "")
            STOPS.setdefault(cid, threading.Event()).set()
            for v in PENDING.values():
                v["event"].set()
            h = ACTIVE.get(cid) or {}
            stopped_during_load = h and not h.get("started")
            for x in [h] + [v for v in WARMING if v is not h and v is not _startup_job]:
                kill_conn(x.get("conn"))     # Ollama aborts the request as soon as the connection drops
            if stopped_during_load and h.get("model"):
                threading.Thread(target=unload, args=(h["model"],), daemon=True).start()
            self.send_json({"ok": True})
        elif p == "/api/unload":
            unload_all()
            self.send_json({"ok": True})
        elif p == "/api/delete":
            d = json.loads(self.body())
            try: os.remove(chat_path(d["chat_id"]))
            except Exception: pass
            self.send_json({"ok": True})
        elif p == "/api/transcribe":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            try:
                self.send_json({"text": transcribe(self.body(), q.get("prompt", [""])[0], q.get("lang", [""])[0])})
            except Exception as e:
                self.send_json({"error": str(e)}, 500)
        elif p == "/api/vault/set":
            d = json.loads(self.body())
            try:
                CONN.vault.set(d["name"], d.get("value") or None, d.get("level"), d.get("shell"), d.get("note"))
                self.send_json({"ok": True})
            except Exception as e:
                self.send_json({"error": str(e)}, 400)
        elif p == "/api/vault/delete":
            CONN.vault.delete(json.loads(self.body())["name"]); self.send_json({"ok": True})
        elif p == "/api/google/client":
            raw = self.body().decode("utf-8", "replace")
            try:
                j = json.loads(raw); assert "installed" in j or "web" in j
                CONN.vault.set("GOOGLE_OAUTH_CLIENT", json.dumps(j), level="never", kind="setup", hidden=True)
                self.send_json({"ok": True})
            except Exception:
                self.send_json({"error": "That doesn't look like a Google OAuth client JSON (Desktop app)."}, 400)
        elif p == "/api/google/connect":
            try:
                CONN.google_connect(); self.send_json({"ok": True})
            except Exception as e:
                self.send_json({"error": str(e)}, 400)
        elif p == "/api/tasks/toggle":
            d = json.loads(self.body()); ts = CONN.tasks()
            for t in ts:
                if t["id"] == d["id"]:
                    t["enabled"] = bool(d["enabled"])
                    if t["enabled"] and not t.get("next"):
                        n = _connect.next_run(t["when"]); t["next"] = n.isoformat(timespec="minutes") if n else None
            CONN._save_tasks(ts); self.send_json({"ok": True})
        elif p == "/api/tasks/delete":
            d = json.loads(self.body()); CONN._save_tasks([t for t in CONN.tasks() if t["id"] != d["id"]]); self.send_json({"ok": True})
        elif p == "/api/tasks/run":
            d = json.loads(self.body())
            for t in CONN.tasks():
                if t["id"] == d["id"]:
                    threading.Thread(target=CONN.run_task, args=(t,), daemon=True).start()
            self.send_json({"ok": True})
        elif p == "/api/external":
            d = json.loads(self.body())
            if native and d.get("mode", "pc") != "pc":
                return self.send_json({"error": "Only PC mode is available"}, 400)
            chat = load_chat(d.get("chat_id") or ("ext-" + uuid.uuid4().hex[:8]))
            chat.update(external=True, mode=d.get("mode", chat.get("mode", "pc")), model=d.get("model") or chat.get("model") or CFG["model"], tools="all")
            if not chat.get("title") or chat["title"] == "New chat":
                chat["title"] = d.get("title") or ("[" + (d.get("from") or "external") + "] " + d.get("text", "")[:40])
            def go():
                try:
                    run_turn(chat, d.get("text", ""), [], False, lambda ev: None)
                except Exception:
                    pass
            threading.Thread(target=go, daemon=True).start()
            self.send_json({"ok": True, "chat_id": chat["id"], "context": CTX.usage(chat)["pct"],
                            "continued_in": (chat.get("cont_next") or {}).get("id")})
        elif p == "/api/memory":
            self.send_json(FEAT.set_memory(json.loads(self.body())))
        elif p == "/api/presets":
            self.send_json(FEAT.set_presets(json.loads(self.body())))
        elif p == "/api/files/upload":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            try:
                self.send_json(FEAT.add_file(q["chat_id"][0], q["name"][0], self.body()))
            except Exception as e:
                self.send_json({"error": str(e)}, 400)
        elif p == "/api/files/remove":
            d = json.loads(self.body()); FEAT.remove_file(d["chat_id"], d["name"]); self.send_json({"ok": True})
        elif p == "/api/compare":
            interrupt_preload()
            d = json.loads(self.body())
            emit = self.stream()
            msg = {"role": "user", "content": d.get("text", "")}
            if d.get("images"):
                msg["images"] = d["images"]
            for side, model in enumerate(d.get("models", [])[:2]):
                emit({"side": side, "type": "start", "model": model})
                try:
                    first = True
                    for chunk in ollama_stream(model, [{"role": "system", "content": "Be helpful and direct."}, msg], [], False):
                        if first:
                            emit({"side": side, "type": "loaded"}); first = False
                        m = chunk.get("message", {})
                        if m.get("content"):
                            emit({"side": side, "type": "token", "text": m["content"]})
                        if chunk.get("done") and chunk.get("eval_duration"):
                            emit({"side": side, "type": "stats", "tps": round(chunk["eval_count"] / (chunk["eval_duration"] / 1e9), 1)})
                except Exception as e:
                    emit({"side": side, "type": "error", "text": str(e)})
            emit({"type": "done"})
        elif p == "/api/warm":
            warm(json.loads(self.body())["model"]); self.send_json({"ok": True})
        elif p == "/api/settings":
            try:
                save_settings(json.loads(self.body()))
            except (ValueError, TypeError) as exc:
                return self.send_json({"error": str(exc)}, 400)
            self.send_json(dict({k: CFG[k] for k in EDITABLE}, cpu_cores=local.CORES, **{"threads": local.options(CFG)["num_thread"]}))
        elif p == "/api/close_app":
            close_app(json.loads(self.body())["name"])
            self.send_json({"ok": True})
        elif p == "/api/browser/open":
            try:
                import browser_core
                browser_core.B.call(lambda: (browser_core.B.ensure().goto("https://duckduckgo.com", timeout=30000), "ok")[1], timeout=60)
                self.send_json({"ok": True})
            except Exception as e:
                self.send_json({"error": str(e)}, 500)
        elif p == "/api/browser/close":
            try:
                import browser_core
                B2 = browser_core.B
                def _close():
                    if B2.ctx:
                        B2.ctx.close(); B2.ctx = None; B2.page = None
                    return "ok"
                B2.call(_close, timeout=30)
                self.send_json({"ok": True})
            except Exception as e:
                self.send_json({"error": str(e)}, 500)
        elif native and p.startswith("/api/vm/"):
            self.send_json({"error": "VM mode requires Windows"}, 404)
        elif p == "/api/vm/watch":
            vm_watch(); self.send_json({"ok": True})
        elif p == "/api/vm/terminal":
            vm_terminal(); self.send_json({"ok": True})
        elif p == "/api/plugins/install":
            d = json.loads(self.body())
            emit = self.stream()
            try:
                name = PLUGINS.install(d.get("repo", ""), lambda m: emit({"log": m}))
                emit({"done": True, "name": name})
            except Exception as e:
                emit({"error": str(e)})
        elif p == "/api/plugins/toggle":
            d = json.loads(self.body()); PLUGINS.set_enabled(d["name"], d["on"]); self.send_json({"ok": True})
        elif p == "/api/plugins/retry":
            d = json.loads(self.body()); PLUGINS.start(d["name"], lambda m: None); self.send_json({"ok": True})
        elif p == "/api/plugins/remove":
            d = json.loads(self.body()); PLUGINS.remove(d["name"]); self.send_json({"ok": True})
        else:
            self.send_json({"error": "not found"}, 404)

def find_edge():
    for base in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", ""), os.environ.get("LOCALAPPDATA", "")):
        p = os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe")
        if os.path.exists(p):
            return p
    return "msedge"

def open_edge_window(url):
    """Fallback if the desktop window library is missing."""
    prof = os.path.join(ROOT, "window-profile")
    return subprocess.Popen([find_edge(), f"--app={url}", f"--user-data-dir={prof}", "--window-size=1280,880",
                             "--no-first-run", "--no-default-browser-check", "--disable-features=Translate"])

class WindowApi:
    def browser(self, action, value=None):
        if not browser_panel.panel:
            return {"error": "Browser unavailable"}
        return browser_panel.panel.request(action,value)

    """Called from the page's custom top bar (window.pywebview.api.*)."""
    def __init__(self):
        self._win = None
        self._max = False
    def pick_files(self):
        return local.choose_files(self._win)
    def minimize(self):
        self._win.minimize()
    def _maximize(self):
        # A borderless form otherwise inherits the Windows cascade offset.
        from System import Action
        from System.Drawing import Rectangle
        from System.Windows.Forms import Screen, FormWindowState
        form = self._win.native
        def fit():
            screen = Screen.FromHandle(form.Handle)
            area = screen.WorkingArea
            form.MaximizedBounds = Rectangle(area.X - screen.Bounds.X, area.Y - screen.Bounds.Y,
                                              area.Width, area.Height)
            form.WindowState = FormWindowState.Maximized
        form.Invoke(Action(fit))

    def toggle_max(self):
        was = self.is_max()
        self._win.restore() if was else self._maximize()
        self._max = not was
        return self._max
    def close(self):
        self._win.destroy()
    def size(self):
        return [self._win.width, self._win.height]
    def resize(self, w, h):
        self._win.resize(max(720, int(w)), max(480, int(h)))
    def is_max(self):
        """Ask Windows, since Win+Down and friends change it without going through this app."""
        try:
            self._max = str(self._win.native.WindowState) == "Maximized"
        except Exception:
            pass
        return self._max

def set_window_icon(title):
    """Give the frameless window the app icon (taskbar + alt-tab)."""
    try:
        import ctypes
        ico = os.path.join(APP, "logo.ico")
        u = ctypes.windll.user32
        for _ in range(40):
            hwnd = u.FindWindowW(None, title)
            if hwnd:
                break
            time.sleep(0.25)
        if not hwnd:
            return
        LR_LOADFROMFILE, IMAGE_ICON, WM_SETICON = 0x10, 1, 0x80
        big = u.LoadImageW(None, ico, IMAGE_ICON, 256, 256, LR_LOADFROMFILE)
        small = u.LoadImageW(None, ico, IMAGE_ICON, 32, 32, LR_LOADFROMFILE)
        u.SendMessageW(hwnd, WM_SETICON, 1, big)
        u.SendMessageW(hwnd, WM_SETICON, 0, small)
    except Exception:
        pass

def main():
    port = CFG["port"]
    url = f"http://127.0.0.1:{port}/"
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Johny.AIApp")  # own taskbar entry, not Python's
    except Exception:
        pass
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    except OSError:
        if native:
            raise RuntimeError("EllisLM port already in use")
        srv = None  # already running: just open another window
    if srv:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        threading.Thread(target=preload_startup, name="EllisLM startup", daemon=True).start()
        PLUGINS.start_all()
    try:
        import webview
    except Exception:
        webview = None
    if native and webview is None:
        raise RuntimeError("Missing desktop dependencies. Run the installer again.")
    if webview is None:
        if srv:
            win = open_edge_window(url); win.wait()
            close_models()
            srv.shutdown()
        else:
            open_edge_window(url)
        return
    w, h = CFG.get("window_size", [1280, 860])
    if native:
        try:
            native.window(webview, url, local.choose_files, ROOT, (w, h))
        finally:
            if srv:
                close_models()
                srv.shutdown()
        return
    api = WindowApi()
    win = webview.create_window("EllisLM", url, width=w, height=h, min_size=(720, 480), frameless=True,
                                easy_drag=False, text_select=True, background_color="#141312", js_api=api)
    api._win, api._max = win, True
    win.events.shown += api._maximize
    browser_panel.attach(win,ROOT,port)
    def enable_edit_menu():
        # WebView2 disables native copy/paste menus outside debug mode by default.
        if not getattr(win.native, "webview", None):
            return
        from System import Action
        view = win.native.webview
        def enable():
            if not view.IsDisposed and view.CoreWebView2:
                view.CoreWebView2.Settings.AreDefaultContextMenusEnabled = True
        view.BeginInvoke(Action(enable))
    win.events.loaded += enable_edit_menu
    def on_closing():
        browser_panel.panel.shutdown()
        try:
            if not api.is_max():
                CFG["window_size"] = [win.width, win.height]
                with open(CFG_PATH, "w") as f:
                    json.dump(CFG, f, indent=2)
        except Exception:
            pass
    win.events.closing += on_closing
    threading.Thread(target=set_window_icon, args=("EllisLM",), daemon=True).start()
    webview.start(gui="edgechromium", icon=os.path.join(APP,"logo.ico"), private_mode=False, storage_path=os.path.join(ROOT, "window-data"))
    if srv:
        close_models()
        srv.shutdown()

if __name__ == "__main__":
    main()
