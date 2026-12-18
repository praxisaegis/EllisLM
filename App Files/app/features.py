"""Extra features for AI App: chat with files, memory notes, presets, code mode, search/export, side-by-side compare."""
import difflib, io, json, math, os, re, shutil, threading, time, urllib.request, zipfile

class Features:
    def __init__(self, root, cfg):
        self.root, self.cfg = root, cfg
        self.files_dir = os.path.join(root, "chats", "files")
        self.backup_dir = os.path.join(root, "backups")
        self.mem_path = os.path.join(root, "memory.json")
        self.presets_path = os.path.join(root, "presets.json")
        os.makedirs(self.files_dir, exist_ok=True)
        os.makedirs(self.backup_dir, exist_ok=True)
        if not os.path.exists(self.presets_path):
            self._write(self.presets_path, DEFAULT_PRESETS)
        self.lock = threading.Lock()

    # ------------------------------------------------------------ helpers
    def _read(self, path, default):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default

    def _write(self, path, obj):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2)

    def _post_ollama(self, path, body, timeout=120):
        req = urllib.request.Request(self.cfg["ollama_url"] + path, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        return json.loads(urllib.request.urlopen(req, timeout=timeout).read())

    # ------------------------------------------------------------ memory
    def memory(self):
        return self._read(self.mem_path, [])

    def set_memory(self, items):
        items = [{"id": i.get("id") or f"m{int(time.time()*1000)}{n}", "text": str(i["text"]).strip()[:300]}
                 for n, i in enumerate(items) if str(i.get("text", "")).strip()]
        self._write(self.mem_path, items)
        return items

    def remember(self, text):
        items = self.memory()
        words = sum(len(i["text"].split()) for i in items)
        if words > 300:
            return "Memory is full (300 words). Ask the user which notes to forget, or forget an old one first."
        item = {"id": f"m{int(time.time()*1000)}", "text": text.strip()[:300]}
        items.append(item)
        self._write(self.mem_path, items)
        return f"Saved to memory as {item['id']}."

    def forget(self, mid):
        items = self.memory()
        left = [i for i in items if i["id"] != mid]
        self._write(self.mem_path, left)
        return "Forgotten." if len(left) < len(items) else f"No memory with id {mid}."

    def memory_prompt(self):
        items = self.memory()
        if not items:
            return ""
        return ("\n\nMemory (notes you saved about the user in earlier chats; use when relevant, keep it short):\n"
                + "\n".join(f"- [{i['id']}] {i['text']}" for i in items)
                + "\nUse remember/forget to update memory only for durable facts or preferences the user states.")

    # ------------------------------------------------------------ presets
    def presets(self):
        return self._read(self.presets_path, DEFAULT_PRESETS)

    def set_presets(self, items):
        items = [{"name": str(p["name"]).strip()[:40], "prompt": str(p.get("prompt", ""))[:4000]}
                 for p in items if str(p.get("name", "")).strip()]
        if not any(p["name"] == "Default" for p in items):
            items.insert(0, {"name": "Default", "prompt": ""})
        self._write(self.presets_path, items)
        return items

    def preset_prompt(self, name):
        for p in self.presets():
            if p["name"] == name and p["prompt"].strip():
                return "\n\nPreset for this chat (" + name + "):\n" + p["prompt"].strip()
        return ""

    # ------------------------------------------------------------ code mode
    CODE_HINT = re.compile(r"```|\b(code|script|function|class|bug|error|traceback|exception|compile|refactor|"
                           r"python|javascript|typescript|html|css|c\+\+|rust|golang|java|lua|powershell|bash|regex|"
                           r"api|repo|git|npm|pip|debug|stack ?trace|unit test)\b|\.(py|js|ts|tsx|jsx|html|css|json|"
                           r"cpp|c|h|rs|go|java|lua|ps1|sh|bat|yml|yaml|toml|ino)\b", re.I)

    def is_code(self, text):
        return bool(self.CODE_HINT.search(text or ""))

    CODE_PROMPT = ("\n\nCODE MODE is on for this message. Work like a careful engineer: read the relevant files before changing them; "
                   "use edit_file for targeted changes (exact old_text -> new_text) instead of rewriting whole files; "
                   "keep changes minimal; test code in the Linux VM when you can (run_linux); show what changed and why in a few lines.")

    def edit_file(self, path, old, new):
        if not os.path.exists(path):
            return "(file not found: " + path + ")"
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            src = f.read()
        n = src.count(old) if old else 0
        if n == 0:
            return "(old_text not found in the file; read the file and copy the exact text)"
        if n > 1:
            return f"(old_text appears {n} times; include more surrounding lines so it matches once)"
        out = src.replace(old, new, 1)
        bak = os.path.join(self.backup_dir, time.strftime("%Y%m%d-%H%M%S_") + os.path.basename(path))
        shutil.copy2(path, bak)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(out)
        diff = "".join(difflib.unified_diff(src.splitlines(True), out.splitlines(True), "before", "after", n=2))
        return f"Edited {path} (backup: {bak})\n{diff[:6000]}"

    # ------------------------------------------------------------ files (chat with files)
    def _cdir(self, chat_id):
        d = os.path.join(self.files_dir, re.sub(r"[^\w-]", "", chat_id))
        os.makedirs(d, exist_ok=True)
        return d

    def extract(self, name, data):
        ext = os.path.splitext(name)[1].lower()
        if ext == ".pdf":
            from pypdf import PdfReader
            r = PdfReader(io.BytesIO(data))
            return "\n\n".join(f"[page {i+1}]\n" + (p.extract_text() or "") for i, p in enumerate(r.pages))
        if ext in (".docx", ".pptx", ".xlsx"):
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                parts = [n for n in z.namelist() if re.match(r"(word/document|ppt/slides/slide\d+|xl/sharedStrings)\.xml", n)]
                xml = " ".join(z.read(n).decode("utf-8", "replace") for n in sorted(parts))
            xml = re.sub(r"</w:p>|</a:p>|</si>", "\n", xml)
            return re.sub(r"<[^>]+>", "", xml)
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return data.decode("latin-1", "replace")

    def chunks(self, text, size=1200, overlap=200):
        out, i = [], 0
        while i < len(text):
            out.append(text[i:i + size])
            i += size - overlap
        return out

    def embed(self, texts):
        try:
            r = self._post_ollama("/api/embed", {"model": "nomic-embed-text", "input": texts}, timeout=300)
            return r.get("embeddings")
        except Exception:
            return None

    def add_file(self, chat_id, name, data):
        name = re.sub(r"[^\w .()-]", "_", os.path.basename(name))[:120] or "file"
        text = self.extract(name, data).replace("\x00", "")
        if not text.strip():
            raise ValueError("Couldn't read any text from that file (scanned PDFs need OCR).")
        d = self._cdir(chat_id)
        ch = self.chunks(text)
        vecs = self.embed(ch) if len(text) > 20000 else None
        self._write(os.path.join(d, name + ".json"), {"name": name, "chars": len(text), "text": text,
                                                      "chunks": ch, "vecs": vecs})
        return {"name": name, "chars": len(text), "indexed": bool(vecs)}

    def list_files(self, chat_id):
        d = os.path.join(self.files_dir, re.sub(r"[^\w-]", "", chat_id))
        if not os.path.isdir(d):
            return []
        out = []
        for fn in sorted(os.listdir(d)):
            if fn.endswith(".json"):
                j = self._read(os.path.join(d, fn), {})
                out.append({"name": j.get("name", fn[:-5]), "chars": j.get("chars", 0)})
        return out

    def remove_file(self, chat_id, name):
        p = os.path.join(self.files_dir, re.sub(r"[^\w-]", "", chat_id), os.path.basename(name) + ".json")
        if os.path.exists(p):
            os.remove(p)

    def files_prompt(self, chat_id, query):
        d = os.path.join(self.files_dir, re.sub(r"[^\w-]", "", chat_id or ""))
        if not chat_id or not os.path.isdir(d):
            return ""
        docs = [self._read(os.path.join(d, fn), None) for fn in sorted(os.listdir(d)) if fn.endswith(".json")]
        docs = [x for x in docs if x]
        if not docs:
            return ""
        total = sum(x["chars"] for x in docs)
        head = "\n\nFiles the user attached to this chat: " + ", ".join(x["name"] for x in docs) + "."
        if total <= 20000:  # small enough: include everything
            return head + "\n" + "\n\n".join(f"===== {x['name']} =====\n{x['text']}" for x in docs)
        # big: pick the most relevant chunks
        cands = [(x["name"], c, (x.get("vecs") or [None] * len(x["chunks"]))[k]) for x in docs for k, c in enumerate(x["chunks"])]
        qv = None
        if any(v for _, _, v in cands):
            e = self.embed([query or "summary"])
            qv = e[0] if e else None
        qwords = set(re.findall(r"\w{3,}", (query or "").lower()))
        def score(item):
            _, c, v = item
            if qv and v:
                dot = sum(a * b for a, b in zip(qv, v))
                return dot / (math.sqrt(sum(a * a for a in qv)) * math.sqrt(sum(b * b for b in v)) + 1e-9)
            words = re.findall(r"\w{3,}", c.lower())
            return sum(1 for w in words if w in qwords) / (len(words) + 20)
        best = sorted(cands, key=score, reverse=True)[:8]
        return head + " They are long, so here are the parts most relevant to the latest message:\n" + \
            "\n\n".join(f"===== {n} (excerpt) =====\n{c}" for n, c, _ in best)

    # ------------------------------------------------------------ search / export
    def search(self, chats_dir, q):
        q = q.lower().strip()
        out = []
        for fn in os.listdir(chats_dir):
            if not fn.endswith(".json"):
                continue
            c = self._read(os.path.join(chats_dir, fn), None)
            if not c or "messages" not in c:
                continue
            hit = q in c.get("title", "").lower()
            snip = ""
            for m in c["messages"]:
                t = m.get("content") or ""
                k = t.lower().find(q) if isinstance(t, str) else -1
                if k >= 0 and m.get("role") in ("user", "assistant"):
                    hit, snip = True, t[max(0, k - 50):k + 90].replace("\n", " ")
                    break
            if hit:
                out.append({"id": c["id"], "title": c.get("title", "Chat"), "mode": c.get("mode", "pc"),
                            "snippet": snip, "updated": c.get("updated", 0)})
        return sorted(out, key=lambda x: -x["updated"])[:50]

    def export_md(self, chat):
        lines = [f"# {chat.get('title', 'Chat')}", "",
                 f"_Model: {chat.get('model', '')} · Mode: {chat.get('mode', 'pc').upper()} · Exported {time.strftime('%Y-%m-%d %H:%M')}_", ""]
        for m in chat.get("messages", []):
            r = m.get("role")
            if r == "user" and not m.get("auto"):
                lines += ["## You", "", m.get("content", ""), ""]
            elif r == "assistant":
                if m.get("content"):
                    lines += ["## AI", "", m["content"], ""]
                for t in m.get("tool_calls") or []:
                    f = t.get("function", {})
                    lines += [f"> tool: `{f.get('name')}` {json.dumps(f.get('arguments', {}))[:300]}", ""]
            elif r == "tool":
                lines += ["```", (m.get("content") or "")[:2000], "```", ""]
            elif r == "note":
                lines += [f"_Switched to {m.get('content')}_", ""]
        return "\n".join(lines)


DEFAULT_PRESETS = [
    {"name": "Default", "prompt": ""},
    {"name": "Coder", "prompt": "Act as a senior engineer. Prefer working code over explanation. Keep answers tight; explain only the non-obvious parts."},
    {"name": "Writer", "prompt": "Help with writing. Match the user's casual, direct voice unless asked otherwise. No filler, no corporate tone."},
    {"name": "Brutal critic", "prompt": "Give blunt, specific criticism. Point out the biggest problems first, then fixes. No praise padding."},
    {"name": "Short answers", "prompt": "Answer in as few words as possible. Use a short list only if it is clearly clearer."},
]
