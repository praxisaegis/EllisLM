"""Connections for AI App: secret-using tools, Google (Gmail/Docs/Sheets/Drive), and scheduled tasks."""
import base64, datetime as dt, json, os, re, subprocess, threading, time, urllib.request, urllib.error, uuid
from email.mime.text import MIMEText
from vault import Vault

S = {"type": "string"}
def _t(name, desc, props, req):
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": props, "required": req}}}

GOOGLE_SCOPES = ["https://www.googleapis.com/auth/gmail.modify", "https://www.googleapis.com/auth/documents",
                 "https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive.readonly"]

TOOLS = [
    _t("secrets_list", "List saved secrets/connections by name (values are never shown). Use them as {{secret:NAME}}.", {}, []),
    _t("http_request", "Make an HTTP API call. Put secrets in as {{secret:NAME}} (e.g. header Authorization: 'Bot {{secret:DISCORD_BOT}}'); "
       "the app fills them in and you never see the value. Good for Discord bots, GitHub, any REST API.",
       {"method": S, "url": S, "headers": {"type": "object"}, "body": {"description": "JSON object or text"}}, ["method", "url"]),
    _t("run_with_secrets", "Run a command with secrets as environment variables (only secrets the user allowed for commands). "
       + ("Use where='pc' on this computer." if os.name == "posix" else
        "where: 'vm' (default) or 'pc'. Example: run a Discord bot script that reads os.environ['DISCORD_BOT']."),
       {"command": S, "secrets": {"type": "array", "items": S}, "where": S}, ["command", "secrets"]),
    _t("gmail_search", "Search the user's Gmail (Gmail search syntax, e.g. 'from:boss is:unread newer_than:7d'). Returns id, from, subject, date, snippet.",
       {"query": S, "max": {"type": "integer"}}, ["query"]),
    _t("gmail_read", "Read one email by id (plain text body).", {"id": S}, ["id"]),
    _t("gmail_draft", "Create a Gmail draft (not sent).", {"to": S, "subject": S, "body": S}, ["to", "subject", "body"]),
    _t("gmail_send", "Send an email from the user's Gmail.", {"to": S, "subject": S, "body": S}, ["to", "subject", "body"]),
    _t("drive_search", "Find Google Docs/Sheets/files by name or text.", {"query": S}, ["query"]),
    _t("docs_read", "Read a Google Doc (id or URL) as text.", {"doc": S}, ["doc"]),
    _t("docs_create", "Create a Google Doc with text. Returns its URL.", {"title": S, "text": S}, ["title", "text"]),
    _t("docs_append", "Append text to the end of a Google Doc.", {"doc": S, "text": S}, ["doc", "text"]),
    _t("sheets_read", "Read a range from a Google Sheet (id or URL), e.g. range 'Sheet1!A1:F50'.", {"sheet": S, "range": S}, ["sheet", "range"]),
    _t("sheets_write", "Write rows to a Google Sheet range (values = list of rows).",
       {"sheet": S, "range": S, "values": {"type": "array", "items": {"type": "array", "items": {}}}}, ["sheet", "range", "values"]),
    _t("schedule_task", "Schedule a task for you to run later on your own. when: 'every 30m', 'every 2h', 'daily 08:00', "
       "'weekdays 09:15', 'mon,thu 18:00', or 'once 2026-12-24 10:00'. prompt = full instructions for that future run.",
       {"name": S, "prompt": S, "when": S, "mode": {"type": "string", "description": "pc" if os.name == "posix" else "pc or vm (default pc)"}}, ["name", "prompt", "when"]),
    _t("list_tasks", "List scheduled tasks.", {}, []),
    _t("delete_task", "Delete a scheduled task by id.", {"id": S}, ["id"]),
]
WRITE_TOOLS = {"gmail_send": "send", "gmail_draft": "write", "docs_create": "write", "docs_append": "write", "sheets_write": "write"}

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

def next_run(when, after=None):
    now = after or dt.datetime.now()
    w = when.strip().lower()
    m = re.fullmatch(r"every\s+(\d+)\s*(m|min|minutes?|h|hours?|d|days?)", w)
    if m:
        n, u = int(m.group(1)), m.group(2)[0]
        return now + dt.timedelta(minutes=max(5, n) if u == "m" else 0, hours=n if u == "h" else 0, days=n if u == "d" else 0)
    m = re.fullmatch(r"once\s+(\d{4}-\d{2}-\d{2})\s+(\d{1,2}):(\d{2})", w)
    if m:
        t = dt.datetime.strptime(f"{m.group(1)} {m.group(2)}:{m.group(3)}", "%Y-%m-%d %H:%M")
        return t if t > now else None
    m = re.fullmatch(r"(daily|weekdays|weekends|[a-z,]+)\s+(\d{1,2}):(\d{2})", w)
    if m:
        days = {"daily": DAYS, "weekdays": DAYS[:5], "weekends": DAYS[5:]}.get(m.group(1)) or [d.strip()[:3] for d in m.group(1).split(",")]
        if not all(d in DAYS for d in days):
            raise ValueError("unknown day in schedule")
        for i in range(8):
            c = (now + dt.timedelta(days=i)).replace(hour=int(m.group(2)), minute=int(m.group(3)), second=0, microsecond=0)
            if c > now and DAYS[c.weekday()] in days:
                return c
    raise ValueError("couldn't read schedule; use e.g. 'daily 08:00', 'every 2h', 'once 2026-12-24 10:00'")


class Connect:
    def __init__(self, srv):
        self.srv = srv
        self.vault = Vault(srv.ROOT)
        self.tasks_path = os.path.join(srv.ROOT, "tasks.json")
        self.names = {t["function"]["name"] for t in TOOLS}
        self.lock = threading.Lock()
        threading.Thread(target=self._scheduler, daemon=True).start()

    # ---------------------------------------------------------------- policy
    def schemas(self, mode):
        return TOOLS

    def _level(self, name):
        e = self.vault.meta(name) or {}
        return e.get("level", "writes")

    def needs_approval(self, name, args):
        """Per-secret levels: always ask / ask for sends+deletes / never ask."""
        if name == "http_request":
            refs = self.vault.refs(args.get("url"), args.get("headers"), args.get("body"))
            write = (args.get("method") or "GET").upper() not in ("GET", "HEAD", "OPTIONS")
            return any(self._level(r) == "always" or (self._level(r) == "writes" and write) for r in refs)
        if name == "run_with_secrets":
            return any(self._level(r) in ("always", "writes") for r in args.get("secrets") or [])
        if name.startswith(("gmail_", "docs_", "sheets_", "drive_")):
            lvl = self._level("GOOGLE")
            return lvl == "always" or (lvl == "writes" and name in WRITE_TOOLS)
        if name in ("schedule_task", "delete_task"):
            return False
        return False

    def redact(self, text):
        try:
            return self.vault.redact(text)
        except Exception:
            return text

    # ---------------------------------------------------------------- run
    def run(self, name, a):
        try:
            if name == "secrets_list":
                items = self.vault.listing()
                return json.dumps(items) if items else "No secrets saved. The user adds them in Settings > Vault."
            if name == "http_request":
                return self.http_request(a)
            if name == "run_with_secrets":
                return self.run_with_secrets(a)
            if name.startswith(("gmail_", "docs_", "sheets_", "drive_")):
                return self.google(name, a)
            if name == "schedule_task":
                return self.schedule(a)
            if name == "list_tasks":
                return json.dumps(self.tasks(), indent=1) or "[]"
            if name == "delete_task":
                ts = [t for t in self.tasks() if t["id"] != a.get("id")]
                self._save_tasks(ts)
                return "Deleted."
        except Exception as e:
            return f"({name} error: {e})"
        return f"(unknown tool {name})"

    def http_request(self, a):
        method = (a.get("method") or "GET").upper()
        url = self.vault.fill(a.get("url", ""))
        headers = {k: self.vault.fill(str(v)) for k, v in (a.get("headers") or {}).items()}
        body = a.get("body")
        data = None
        if body is not None:
            raw = body if isinstance(body, str) else json.dumps(body)
            data = self.vault.fill(raw).encode()
            if not isinstance(body, str):
                headers.setdefault("Content-Type", "application/json")
        headers.setdefault("User-Agent", "AI-App/1.0")
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                code, text = r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            code, text = e.code, e.read().decode("utf-8", "replace")
        return f"HTTP {code}\n{text[:6000]}"

    def run_with_secrets(self, a):
        env, names = {}, a.get("secrets") or []
        for n in names:
            m = self.vault.meta(n)
            if not m:
                return f"(no secret named {n})"
            if not m.get("shell"):
                return f"(secret {n} isn't allowed in commands; the user can turn that on in Settings > Vault)"
            env[n] = self.vault.get(n)
        cmd = a.get("command", "")
        if os.name == "posix":
            from native_desktop import argv
            if a.get("where") == "vm":
                return "(VM mode unavailable)"
            p = subprocess.run(argv(cmd), env={**os.environ, **env}, capture_output=True, text=True, timeout=300)
        elif (a.get("where") or "vm") == "pc":
            p = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], env={**os.environ, **env}, capture_output=True, text=True, timeout=300)
        else:
            exports = "".join(f"export {k}={json.dumps(v)}\n" for k, v in env.items())   # piped via stdin, never on a command line
            p = subprocess.run(["wsl", "-d", self.srv.CFG["vm_name"], "-u", "root", "--", "bash", "-s"], input=exports + "cd ~\n" + cmd,
                               capture_output=True, text=True, timeout=300)
        return ((p.stdout or "") + (p.stderr or "")).strip()[-6000:] or f"(no output, exit {p.returncode})"

    # ---------------------------------------------------------------- Google
    def google_connect(self):
        """Runs the 'Connect' flow: opens the browser, the user clicks Continue, token is saved in the vault."""
        from google_auth_oauthlib.flow import InstalledAppFlow
        client = self.vault.get("GOOGLE_OAUTH_CLIENT")
        if not client:
            raise RuntimeError("Google app ID isn't set up yet (one-time setup in Settings > Connections).")
        flow = InstalledAppFlow.from_client_config(json.loads(client), GOOGLE_SCOPES)
        creds = flow.run_local_server(port=0, open_browser=True, prompt="consent",
                                      success_message="Connected to AI App. You can close this tab.")
        lvl = (self.vault.meta("GOOGLE") or {}).get("level", "writes")
        self.vault.set("GOOGLE", creds.to_json(), level=lvl, kind="connection", note="Gmail, Docs, Sheets, Drive")
        return True

    def _gcreds(self):
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        raw = self.vault.get("GOOGLE")
        if not raw:
            raise RuntimeError("Google isn't connected. The user can click Connect in Settings > Connections.")
        c = Credentials.from_authorized_user_info(json.loads(raw), GOOGLE_SCOPES)
        if not c.valid and c.refresh_token:
            c.refresh(Request())
            self.vault.set("GOOGLE", c.to_json())
        return c

    def _svc(self, api, ver):
        from googleapiclient.discovery import build
        return build(api, ver, credentials=self._gcreds(), cache_discovery=False)

    @staticmethod
    def _id(x):
        m = re.search(r"/d/([A-Za-z0-9_-]{20,})", x or "")
        return m.group(1) if m else (x or "").strip()

    def google(self, name, a):
        if name == "gmail_search":
            g = self._svc("gmail", "v1").users()
            res = g.messages().list(userId="me", q=a["query"], maxResults=min(int(a.get("max") or 10), 25)).execute()
            out = []
            for m in res.get("messages", []):
                d = g.messages().get(userId="me", id=m["id"], format="metadata", metadataHeaders=["From", "Subject", "Date"]).execute()
                h = {x["name"]: x["value"] for x in d["payload"].get("headers", [])}
                out.append(f"{m['id']} | {h.get('Date','')} | {h.get('From','')} | {h.get('Subject','')}\n   {d.get('snippet','')}")
            return "\n".join(out) or "(no matching emails)"
        if name == "gmail_read":
            d = self._svc("gmail", "v1").users().messages().get(userId="me", id=a["id"], format="full").execute()
            h = {x["name"]: x["value"] for x in d["payload"].get("headers", [])}
            def walk(p):
                if p.get("mimeType") == "text/plain" and p.get("body", {}).get("data"):
                    return base64.urlsafe_b64decode(p["body"]["data"]).decode("utf-8", "replace")
                for c in p.get("parts", []) or []:
                    t = walk(c)
                    if t:
                        return t
                return ""
            body = walk(d["payload"]) or d.get("snippet", "")
            return f"From: {h.get('From')}\nTo: {h.get('To')}\nDate: {h.get('Date')}\nSubject: {h.get('Subject')}\n\n{body[:8000]}"
        if name in ("gmail_draft", "gmail_send"):
            msg = MIMEText(a["body"]); msg["to"] = a["to"]; msg["subject"] = a["subject"]
            raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
            u = self._svc("gmail", "v1").users()
            if name == "gmail_draft":
                r = u.drafts().create(userId="me", body={"message": {"raw": raw}}).execute()
                return f"Draft saved (id {r['id']})."
            r = u.messages().send(userId="me", body={"raw": raw}).execute()
            return f"Sent (id {r['id']})."
        if name == "drive_search":
            q = a["query"].replace("'", "\\'")
            r = self._svc("drive", "v3").files().list(q=f"(name contains '{q}' or fullText contains '{q}') and trashed=false",
                                                      pageSize=15, fields="files(id,name,mimeType,modifiedTime,webViewLink)").execute()
            return "\n".join(f"{f['name']} | {f['mimeType'].split('.')[-1]} | {f['modifiedTime'][:10]} | {f['webViewLink']}" for f in r.get("files", [])) or "(nothing found)"
        if name == "docs_read":
            d = self._svc("docs", "v1").documents().get(documentId=self._id(a["doc"])).execute()
            txt = "".join(r.get("textRun", {}).get("content", "") for el in d["body"]["content"] for r in el.get("paragraph", {}).get("elements", []))
            return f"# {d.get('title')}\n{txt[:10000]}"
        if name == "docs_create":
            docs = self._svc("docs", "v1").documents()
            d = docs.create(body={"title": a["title"]}).execute()
            docs.batchUpdate(documentId=d["documentId"], body={"requests": [{"insertText": {"location": {"index": 1}, "text": a["text"]}}]}).execute()
            return f"Created: https://docs.google.com/document/d/{d['documentId']}/edit"
        if name == "docs_append":
            docs = self._svc("docs", "v1").documents(); did = self._id(a["doc"])
            end = docs.get(documentId=did).execute()["body"]["content"][-1]["endIndex"] - 1
            docs.batchUpdate(documentId=did, body={"requests": [{"insertText": {"location": {"index": end}, "text": "\n" + a["text"]}}]}).execute()
            return "Appended."
        if name == "sheets_read":
            r = self._svc("sheets", "v4").spreadsheets().values().get(spreadsheetId=self._id(a["sheet"]), range=a["range"]).execute()
            return "\n".join("\t".join(str(c) for c in row) for row in r.get("values", []))[:10000] or "(empty)"
        if name == "sheets_write":
            r = self._svc("sheets", "v4").spreadsheets().values().update(spreadsheetId=self._id(a["sheet"]), range=a["range"],
                                                                          valueInputOption="USER_ENTERED", body={"values": a["values"]}).execute()
            return f"Updated {r.get('updatedCells', 0)} cells."
        return "(unknown Google tool)"

    # ---------------------------------------------------------------- scheduled tasks
    def tasks(self):
        try:
            return json.load(open(self.tasks_path, encoding="utf-8"))
        except Exception:
            return []

    def _save_tasks(self, ts):
        with self.lock:
            json.dump(ts, open(self.tasks_path, "w", encoding="utf-8"), indent=2)

    def schedule(self, a):
        nxt = next_run(a["when"])
        if not nxt:
            return "(that time is already in the past)"
        cur = getattr(self.srv, "AG", None) and self.srv.AG.cur or {}
        t = {"id": uuid.uuid4().hex[:8], "name": a["name"][:60], "prompt": a["prompt"], "when": a["when"],
             "mode": a.get("mode") if os.name == "nt" and a.get("mode") in ("pc", "vm") else "pc",
             "model": cur.get("model") or self.srv.CFG["model"], "enabled": True,
             "next": nxt.isoformat(timespec="minutes"), "last": None}
        self._save_tasks(self.tasks() + [t])
        return f"Scheduled '{t['name']}' (id {t['id']}), next run {t['next']}. It runs while the app is open."

    def _scheduler(self):
        time.sleep(20)
        while True:
            try:
                now = dt.datetime.now()
                ts = self.tasks(); changed = False
                for t in ts:
                    if t.get("enabled") and t.get("next") and dt.datetime.fromisoformat(t["next"]) <= now:
                        threading.Thread(target=self.run_task, args=(dict(t),), daemon=True).start()
                        t["last"] = now.isoformat(timespec="minutes")
                        n = None
                        if not t["when"].lower().startswith("once"):
                            try: n = next_run(t["when"], now)
                            except Exception: n = None
                        t["next"] = n.isoformat(timespec="minutes") if n else None
                        if not n: t["enabled"] = False
                        changed = True
                if changed:
                    self._save_tasks(ts)
            except Exception:
                pass
            time.sleep(30)

    def run_task(self, t):
        srv = self.srv
        chat = srv.load_chat(uuid.uuid4().hex)
        chat.update(title=f"[Scheduled] {t['name']}", mode=t.get("mode", "pc"), model=t.get("model") or srv.CFG["model"], tools="all")
        out = []
        def emit(ev):
            if ev.get("type") == "approval":      # nobody is there to approve: deny
                p = srv.PENDING.get(ev["id"])
                if p:
                    p["ok"] = False; p["event"].set()
            elif ev.get("type") == "token":
                out.append(ev["text"])
        note = ("[Scheduled task, running unattended. Nobody can answer questions or approve actions right now; "
                "anything that needs approval will be denied, so note it in your summary instead. End with a short summary.]\n\n")
        try:
            srv.run_turn(chat, note + t["prompt"], [], False, emit)
        except Exception as e:
            out.append(f"(task failed: {e})")
        self.toast(f"Task done: {t['name']}", ("".join(out).strip() or "Finished.")[:180])

    @staticmethod
    def toast(title, text):
        if os.name == "posix":
            from native_desktop import host
            try:
                host.notify(title, text)
            except OSError:
                pass
            return
        esc = lambda s: s.replace("'", "''").replace("<", " ").replace(">", " ").replace("&", "and")
        ps = ("[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
              "$x = New-Object Windows.Data.Xml.Dom.XmlDocument;"
              f"$x.LoadXml('<toast><visual><binding template=\"ToastGeneric\"><text>{esc(title)}</text><text>{esc(text)}</text></binding></visual></toast>');"
              "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Johny.AIApp').Show([Windows.UI.Notifications.ToastNotification]::new($x))")
        subprocess.Popen(["powershell", "-NoProfile", "-Command", ps], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
