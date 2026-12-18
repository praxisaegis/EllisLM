"""Linux integration. No secrets are written to disk by the keyring backend."""
import os
import subprocess

shell = "/bin/bash"
gui = "gtk"
name = "Linux"


def keyring():
    from keyring.backends.SecretService import Keyring
    return Keyring()


def notify(title, message):
    subprocess.Popen(["notify-send", "--", title, message])


def gpu():
    rows = {}
    try:
        data = subprocess.check_output(["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory",
                                       "--format=csv,noheader,nounits"], text=True, timeout=5)
        for line in data.splitlines():
            pid, exe, mb = map(str.strip, line.split(",", 2))
            label = os.path.basename(exe)
            if not mb.isdigit() or "ollama" in label.lower():
                continue
            row = rows.setdefault(label, dict(name=label, pids=[], mb=0))
            row["pids"].append(int(pid))
            row["mb"] += int(mb)
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return dict(hogs=list(rows.values()), total_mb=sum(r["mb"] for r in rows.values()))
