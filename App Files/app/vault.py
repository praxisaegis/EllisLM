"""Write-only secret vault for AI App.

Values are encrypted with Windows DPAPI (tied to the user's Windows account) and stored in App Files\\vault.json.
The AI never receives values: it references {{secret:NAME}} and the app substitutes them on the way out,
then scrubs them (and common encodings) from anything that comes back.
Levels: "always" = ask every use, "writes" = ask for sends/posts/deletes, "never" = never ask.
"""
import base64, ctypes, ctypes.wintypes as wt, json, os, re, threading, urllib.parse

class _BLOB(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

def _blob(b):
    buf = ctypes.create_string_buffer(b, len(b))
    return _BLOB(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf

def _protect(data: bytes) -> bytes:
    inp, _keep = _blob(data); out = _BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(inp), "AI App vault", None, None, None, 0x1, ctypes.byref(out)):
        raise OSError("encrypt failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)

def _unprotect(data: bytes) -> bytes:
    inp, _keep = _blob(data); out = _BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(inp), None, None, None, None, 0x1, ctypes.byref(out)):
        raise OSError("decrypt failed (vault belongs to another Windows user?)")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)

if os.name == "posix":
    from native_desktop import cipher
    def _protect(data):
        return cipher(create=True).encrypt(data)

    def _unprotect(data):
        return cipher().decrypt(data)

LEVELS = ("always", "writes", "never")
REF = re.compile(r"\{\{secret:([A-Za-z0-9_.-]+)\}\}")

class Vault:
    def __init__(self, root):
        self.path = os.path.join(root, "vault.json")
        self.lock = threading.Lock()

    def _load(self):
        try:
            return json.load(open(self.path, encoding="utf-8"))
        except Exception:
            return {}

    def _save(self, d):
        tmp = self.path + ".tmp"
        json.dump(d, open(tmp, "w", encoding="utf-8"), indent=2)
        os.replace(tmp, self.path)

    # ---- for the UI / AI (never values)
    def listing(self):
        return [{"name": k, "level": v.get("level", "writes"), "shell": v.get("shell", False), "note": v.get("note", ""), "kind": v.get("kind", "secret")}
                for k, v in sorted(self._load().items()) if not v.get("hidden")]

    def set(self, name, value=None, level=None, shell=None, note=None, kind=None, hidden=None):
        name = re.sub(r"[^A-Za-z0-9_.-]", "_", name.strip())[:60]
        if not name:
            raise ValueError("name required")
        with self.lock:
            d = self._load(); e = d.get(name, {"level": "writes", "shell": False})
            if value is not None:
                e["blob"] = base64.b64encode(_protect(value.encode("utf-8"))).decode()
            if level in LEVELS: e["level"] = level
            if shell is not None: e["shell"] = bool(shell)
            if note is not None: e["note"] = str(note)[:120]
            if kind is not None: e["kind"] = kind
            if hidden is not None: e["hidden"] = bool(hidden)
            if "blob" not in e:
                raise ValueError("a value is required for a new secret")
            d[name] = e; self._save(d)
        return name

    def delete(self, name):
        with self.lock:
            d = self._load(); d.pop(name, None); self._save(d)

    def meta(self, name):
        return self._load().get(name)

    # ---- server-internal only
    def get(self, name):
        e = self._load().get(name)
        return _unprotect(base64.b64decode(e["blob"])).decode("utf-8") if e else None

    def refs(self, *texts):
        names = set()
        for t in texts:
            if t:
                names.update(REF.findall(t if isinstance(t, str) else json.dumps(t)))
        return names

    def fill(self, text):
        """Replace {{secret:NAME}} with real values (only ever sent out, never shown to the AI)."""
        def sub(m):
            v = self.get(m.group(1))
            if v is None:
                raise KeyError(f"no secret named {m.group(1)}")
            return v
        return REF.sub(sub, text)

    def redact(self, text):
        """Scrub every secret value (and its common encodings) from text going back to the AI."""
        if not text or not isinstance(text, str):
            return text
        d = self._load()
        for k, e in d.items():
            try:
                v = _unprotect(base64.b64decode(e["blob"])).decode("utf-8")
            except Exception:
                continue
            if len(v) < 4:
                continue
            forms = {v, urllib.parse.quote(v), urllib.parse.quote_plus(v), base64.b64encode(v.encode()).decode().rstrip("="),
                     v.encode().hex()}
            for f in sorted(forms, key=len, reverse=True):
                if f and f in text:
                    text = text.replace(f, "{{secret:" + k + "}}")
        return text
