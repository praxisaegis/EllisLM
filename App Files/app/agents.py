"""Skills + agents for AI App.

Skills: instruction packs in App Files\\skills\\<name>\\SKILL.md (frontmatter: name, description, triggers).
  - The model sees a one-line list and loads a skill with use_skill when a task matches.
  - If the message contains one of a skill's trigger words, the skill is applied automatically.
Agents:
  - agent: a sub-agent with a fresh context and the same tools does a side task and returns a short result.
  - code_agent: hands a coding job to OpenCode (a coding agent CLI) running on the local model, in a window the user can watch.
"""
import json, os, re, shutil, subprocess, threading, time, urllib.request

S = {"type": "string"}

def _tool(name, desc, props, req):
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": props, "required": req}}}

T_SKILL = _tool("use_skill", "Load a skill's full instructions (see SKILLS list). Do this before starting a task the skill covers.",
                {"name": S}, ["name"])
T_AGENT = _tool("agent", "Start a sub-agent with a fresh context and your tools to do a self-contained side task (research, digging through files or "
                "pages, checking something) and return a short result. Use it to keep this chat's context small on big tasks. "
                "Give it a complete, specific task: it can't see this chat.", {"task": S}, ["task"])
T_CODE = _tool("code_agent", "Hand a coding job to a real coding agent (OpenCode) that edits files in a project folder and runs commands, "
               "on the local model, in a window the user can watch. Use for multi-file coding work. Give a complete task description.",
               {"task": S, "folder": {"type": "string", "description": "absolute project folder path on the PC"}}, ["task", "folder"])

AGENT_SYSTEM = ("You are a sub-agent working for the main assistant. Do exactly the task below using your tools, then reply with a concise "
                "result (at most ~200 words: findings, file paths, commands run, anything that failed). No chit-chat. "
                "You cannot ask the user questions and you cannot do risky actions on the PC; if one is needed, say so in your result.")


class Agents:
    def __init__(self, srv):
        self.srv = srv                      # the server module (ollama_stream, execute, TOOLS, PLUGINS, is_risky, CFG, ...)
        self.root = srv.ROOT
        self.skills_dir = os.path.join(self.root, "skills")
        self.work_dir = os.path.join(self.root, "agents")
        os.makedirs(self.skills_dir, exist_ok=True)
        os.makedirs(self.work_dir, exist_ok=True)
        self.cur = {}                       # current turn: model, mode, chat_id, emit, stop
        self.names = {"use_skill", "agent", "code_agent"}

    # ------------------------------------------------------------ skills
    def skills(self):
        out = []
        for d in sorted(os.listdir(self.skills_dir)):
            p = os.path.join(self.skills_dir, d, "SKILL.md")
            if not os.path.exists(p):
                continue
            txt = open(p, encoding="utf-8").read()
            meta, body = {}, txt
            m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", txt, re.S)
            if m:
                body = m.group(2)
                for line in m.group(1).splitlines():
                    if ":" in line:
                        k, v = line.split(":", 1)
                        meta[k.strip()] = v.strip().strip('"')
            out.append({"name": meta.get("name", d), "description": meta.get("description", ""),
                        "triggers": [t.strip().lower() for t in meta.get("triggers", "").split(",") if t.strip()], "body": body.strip()})
        return out

    def prompt(self, user_text, mode):
        sk = self.skills()
        if not sk:
            return ""
        low = (user_text or "").lower()
        auto = [s for s in sk if any(re.search(r"\b" + re.escape(t) + r"\b", low) for t in s["triggers"])]
        out = "\n\nSKILLS (instruction packs). When a task matches one, call use_skill(name) first and follow it:\n" + \
              "\n".join(f"- {s['name']}: {s['description']}" for s in sk)
        out += ("\nAGENTS: for big jobs you can delegate: agent(task) for self-contained research/checking with a fresh context, "
                "code_agent(task, folder) for multi-file coding. Delegate when it saves this chat's context or time; do small things yourself.")
        for s in auto[:2]:  # applied automatically for this message
            out += f"\n\n=== SKILL {s['name']} (auto-applied) ===\n{s['body']}"
        return out

    def matches(self, user_text):
        low = (user_text or "").lower()
        return any(re.search(r"\b" + re.escape(t) + r"\b", low) for s in self.skills() for t in s["triggers"])

    SKILL_GROUPS = {"browser": {"browser"}, "onshape-cad": {"onshape"},
                    "connections": {"google", "apis", "schedule"}, "agents": {"agents"}, "security-audit": {"agents"}}

    def auto_group_ids(self, user_text):
        """Tool groups to switch on automatically because a matching skill applies to this message."""
        low = (user_text or "").lower()
        out = set()
        for sk in self.skills():
            if any(re.search(r"\b" + re.escape(t) + r"\b", low) for t in sk["triggers"]):
                out |= self.SKILL_GROUPS.get(sk["name"], set())
        return out

    def use_skill(self, name):
        for s in self.skills():
            if s["name"].lower() == (name or "").lower():
                return s["body"]
        return "(no skill named " + str(name) + "; available: " + ", ".join(s["name"] for s in self.skills()) + ")"

    # ------------------------------------------------------------ wiring
    def schemas(self, mode, sub=False):
        if sub:
            return [T_SKILL]
        return [T_SKILL, T_AGENT] + ([T_CODE] if mode == "pc" else [])

    def risky(self, name, args):
        return name == "code_agent"   # it edits files on its own, so the user OKs it once

    def run(self, name, args):
        if name == "use_skill":
            return self.use_skill(args.get("name", ""))
        if name == "agent":
            return self.sub_agent(args.get("task", ""))
        if name == "code_agent":
            return self.code_agent(args.get("task", ""), args.get("folder", ""))
        return f"(unknown agent tool {name})"

    def _progress(self, text):
        emit = self.cur.get("emit")
        if emit:
            emit({"type": "thinking", "text": text + "\n"})

    def _stopped(self):
        st = self.cur.get("stop")
        return bool(st and st.is_set())

    # ------------------------------------------------------------ sub-agent
    def sub_agent(self, task):
        srv, model, mode = self.srv, self.cur.get("model") or srv.CFG["model"], self.cur.get("mode", "pc")
        base = (srv.SYSTEM_VM if mode == "vm" else srv.SYSTEM_PC).format(date=time.strftime("%A %B %d, %Y"))
        msgs = [{"role": "system", "content": base + "\n\n" + AGENT_SYSTEM + self.prompt(task, mode)},
                {"role": "user", "content": task}]
        tools = srv.TOOLS[mode] + srv.PLUGINS.schemas() + self.schemas(mode, sub=True)
        self._progress(f"[agent] started: {task[:120]}")
        for step in range(15):
            if self._stopped():
                return "(sub-agent stopped)"
            content, calls = "", []
            try:
                for chunk in srv.ollama_stream(model, msgs, tools, False):
                    m = chunk.get("message", {})
                    content += m.get("content") or ""
                    calls += m.get("tool_calls") or []
                    if self._stopped():
                        return "(sub-agent stopped)"
            except Exception as e:
                return f"(sub-agent error: {e})"
            am = {"role": "assistant", "content": content}
            if calls:
                am["tool_calls"] = calls
            msgs.append(am)
            if not calls:
                self._progress("[agent] done")
                return content.strip() or "(sub-agent returned nothing)"
            for c in calls:
                fn = c.get("function", {})
                name, args = fn.get("name", ""), fn.get("arguments") or {}
                if isinstance(args, str):
                    try: args = json.loads(args)
                    except Exception: args = {"command": args}
                self._progress(f"[agent] {name} {json.dumps(args)[:100]}")
                if name in ("agent", "code_agent"):
                    res = "(sub-agents can't start more agents)"
                elif mode == "pc" and srv.is_risky(name, args):
                    res = "BLOCKED: sub-agents can't do risky PC actions. Report what you'd need instead."
                else:
                    try:
                        res, _img = (self.use_skill(args.get("name", "")), None) if name == "use_skill" else srv.execute(name, args)
                    except Exception as e:
                        res = f"(tool error: {e})"
                msgs.append({"role": "tool", "tool_name": name, "content": str(res)[:6000]})
        return "(sub-agent hit its step limit) Last notes: " + (msgs[-1].get("content") or "")[:1500]

    # ------------------------------------------------------------ code agent (OpenCode)
    def _opencode(self):
        for c in ("opencode", "opencode.cmd"):
            p = shutil.which(c)
            if p:
                return p
        p = os.path.join(os.environ.get("APPDATA", ""), "npm", "opencode.cmd")
        return p if os.path.exists(p) else None

    def _config_opencode(self):
        """Point OpenCode at the local Ollama, listing installed models. Other OpenCode settings are kept."""
        cfg_dir = os.path.join(os.path.expanduser("~"), ".config", "opencode")
        os.makedirs(cfg_dir, exist_ok=True)
        path = os.path.join(cfg_dir, "opencode.json")
        try:
            cfg = json.load(open(path, encoding="utf-8"))
        except Exception:
            cfg = {"$schema": "https://opencode.ai/config.json"}
        try:
            names = [m["name"] for m in json.loads(urllib.request.urlopen(self.srv.CFG["ollama_url"] + "/api/tags", timeout=5).read())["models"]
                     if m.get("size", 0) > 50_000_000]
        except Exception:
            names = [self.cur.get("model") or self.srv.CFG["model"]]
        prov = cfg.setdefault("provider", {})
        prov["ollama"] = {"npm": "@ai-sdk/openai-compatible", "name": "Ollama (local)",
                          "options": {"baseURL": self.srv.CFG["ollama_url"].rstrip("/") + "/v1"},
                          "models": {n: {"name": n} for n in names}}
        json.dump(cfg, open(path, "w", encoding="utf-8"), indent=2)

    def code_agent(self, task, folder):
        exe = self._opencode()
        if not exe:
            return "(OpenCode isn't installed. The user can install it with: npm install -g opencode-ai)"
        if not folder or not os.path.isdir(folder):
            return f"(folder not found: {folder})"
        self._config_opencode()
        model = self.cur.get("model") or self.srv.CFG["model"]   # same model as the chat, so nothing reloads
        job = os.path.join(self.work_dir, time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(job, exist_ok=True)
        tfile, log = os.path.join(job, "task.txt"), os.path.join(job, "log.txt")
        open(tfile, "w", encoding="utf-8").write(task)
        ps = ("$host.UI.RawUI.WindowTitle = 'AI App - code agent'; "
              f"Set-Location -LiteralPath '{folder}'; $t = Get-Content -Raw -LiteralPath '{tfile}'; "
              f"& '{exe}' run --model 'ollama/{model}' $t 2>&1 | Tee-Object -FilePath '{log}'; "
              "Write-Host ''; Write-Host 'Code agent finished. This window closes in 5 s.'; Start-Sleep 5")
        self._progress(f"[code agent] working in {folder}" + (" (watch its window)" if os.name == "nt" else ""))
        if os.name == "posix":
            with open(log, "wb") as stream:
                p = subprocess.Popen([exe, "run", "--model", "ollama/" + model, task],
                                     cwd=folder, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
        else:
            p = subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                             creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
        limit = time.time() + float(self.srv.CFG.get("agent_timeout", 1800))
        while p.poll() is None:
            if self._stopped() or time.time() > limit:
                if os.name == "posix":
                    import signal
                    os.killpg(p.pid, signal.SIGTERM)
                else:
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
                return "(code agent stopped" + (" by the user)" if self._stopped() else ": time limit reached)")
            time.sleep(1)
        out = ""
        try:
            out = open(log, encoding="utf-8", errors="replace").read()
        except Exception:
            pass
        out = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", out).strip()
        diff = ""
        if os.path.isdir(os.path.join(folder, ".git")):
            try:
                diff = subprocess.run(["git", "-C", folder, "status", "--short"], capture_output=True, text=True, timeout=30).stdout.strip()
            except Exception:
                pass
        res = "Code agent finished.\n\nLast output:\n" + (out[-3000:] or "(no output)")
        if diff:
            res += "\n\nChanged files (git status):\n" + diff[:1500]
        return res
