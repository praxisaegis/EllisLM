"""Shared by the two Unix packages. Never imported on Windows."""
import os
import re
import sys
import threading

if sys.platform == "darwin":
    import mac_desktop as host
else:
    import linux_desktop as host

# Unknown programs, substitutions, pipelines and compound commands require approval.
DANGEROUS = re.compile(r"\b(rm|rmdir|sudo|su|dd|mkfs|diskutil|chown|chmod|mv|kill|apt|dnf|brew|pip|npm|launchctl|systemctl|curl|wget)\b|[;&|<>$\x60\n]")
READ_ONLY = re.compile(r"(?:pwd|whoami|date|uname(?: -[amsr]+)?|ls(?: -[alh]+)?(?: [./\w-]+)?)")
_lock = threading.Lock()


def risky(args):
    cmd = str(args.get("command", ""))
    return bool(DANGEROUS.search(cmd)) or not READ_ONLY.fullmatch(cmd.strip())


def argv(cmd):
    return [host.shell, "-f" if host.gui == "cocoa" else "--norc", "-c", cmd]


def cipher(create=False):
    from cryptography.fernet import Fernet
    try:
        with _lock:
            store = host.keyring()
            key = store.get_password("EllisLM", "vault-v1")
            if not key and create and not os.path.exists(os.path.join(os.path.dirname(__file__), "..", "vault.json")):
                key = Fernet.generate_key().decode("ascii")
                store.set_password("EllisLM", "vault-v1", key)
                if store.get_password("EllisLM", "vault-v1") != key:
                    raise ValueError()
            if not key:
                raise ValueError()
            return Fernet(key.encode("ascii"))
    except Exception as exc:
        raise RuntimeError("Vault unavailable. Unlock your system keyring.") from exc


def close_app(name):
    import psutil
    for row in host.gpu()["hogs"]:
        if row["name"] == name:
            for pid in row["pids"]:
                try:
                    proc = psutil.Process(pid)
                    if proc.uids().real == os.getuid() and proc.name() == name:
                        proc.terminate()
                except psutil.Error:
                    pass


def window(webview, url, pick, root, size, smoke=None):
    # Expose only native file selection. The browser runs separately.
    class Files:
        def pick_files(self):
            return pick(win)
    win = webview.create_window("EllisLM", url, width=size[0], height=size[1],
                                min_size=(720, 480), text_select=True, js_api=Files(),
                                background_color="#141312")
    win.events.shown += win.maximize
    webview.start(smoke, gui=host.gui, private_mode=False, storage_path=os.path.join(root, "window-data"))
