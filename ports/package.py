"""Create only the public files from an explicit manifest. Run from repo root."""
import ast
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "App Files"
PORTS = ROOT / "ports"
RUNTIME = "617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46"
FILES = """agents.py browser_core.py browser_panel.py connect.js connect.py context.js context.py
extras.css extras.js features.css features.js features.py local_tools.py logo.svg panel.css panel.js plugins.py
retention.js retention.py server.py session.js ui.html vault.py""".split()


def stage(dst, mac):
    def put(src, target):
        p = dst / target
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(src.read_bytes().replace(b"\r\n", b"\n"))
    for doc in ("TERMS.md", "LICENSE", "THIRD-PARTY-NOTICES.md", "README.md"):
        put(ROOT / doc, doc)
    cs = (APP / "release/Setup.cs").read_text(encoding="utf-8-sig")
    notice = cs.split("const string NoticeText =", 1)[1].split('";', 1)[0] + '"'
    parts = re.findall(r'"(?:\\.|[^"\\])*"', notice)
    text = "".join(ast.literal_eval(s) for s in parts).replace("\r", "")
    assert "18 or older" in text and "third-party notices" in text
    (dst / "NOTICE.txt").write_text(text, encoding="utf-8", newline="\n")
    for f in FILES:
        put(APP / "app" / f, "app/" + f)
    for f in ("native_desktop.py", "desktop.js", "mac_desktop.py" if mac else "linux_desktop.py"):
        put(PORTS / f, "app/" + f)
    for skill in ("agents", "browser", "connections"):
        f = "skills/" + skill + "/SKILL.md"
        put(APP / f, f)
    connections = dst / "skills/connections/SKILL.md"
    lines = connections.read_text(encoding="utf-8").splitlines()
    connections.write_text("\n".join(line for line in lines if "put it in the VM" not in line)+"\n", encoding="utf-8", newline="\n")
    for f in ("ai_app_plugin.py", "plugin.json"):
        put(APP / "plugins/browser" / f, "plugins/browser/" + f)
    put(APP / "release/plugins.default.json", "plugins/plugins.json")
    put(PORTS / "install.sh", "Install EllisLM.command" if mac else "AppRun")
    put(PORTS / "start.sh", "start.sh")
    put(PORTS / "requirements.txt", "requirements.txt")
    put(PORTS / "setup_models.py", "setup_models.py")
    if not mac:
        put(APP / "app/logo.svg", "ellislm.svg")
        put(APP / "app/logo.svg", ".DirIcon")
        (dst / "ellislm.desktop").write_text("[Desktop Entry]\nType=Application\nName=EllisLM\nExec=AppRun\nIcon=ellislm\nCategories=Utility;\nTerminal=true\n", newline="\n")
    fingerprint = hashlib.sha256()
    for item in sorted(dst.rglob("*")):
        if item.is_file():
            fingerprint.update(item.relative_to(dst).as_posix().encode())
            fingerprint.update(item.read_bytes())
    (dst/"version").write_bytes(fingerprint.hexdigest().encode())
    for f in ("start.sh", "Install EllisLM.command" if mac else "AppRun"):
        (dst / f).chmod(0o755)


def build(dest, mac):
    dest.mkdir(exist_ok=True, parents=True)
    output = dest / ("EllisLM-macOS-AppleSilicon.dmg" if mac else "EllisLM-Linux-x64.AppImage")
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        app = tmp / "EllisLM"
        stage(app, mac)
        if mac:
            if sys.platform != "darwin" or os.uname().machine != "arm64":
                raise SystemExit("Build on an Apple Silicon runner")
            subprocess.run(["hdiutil", "create", "-ov", "-format", "UDZO", "-fs", "HFS+",
                            "-volname", "EllisLM", "-srcfolder", str(app), str(output)], check=True)
            subprocess.run(["hdiutil", "verify", str(output)], check=True)
        else:
            if os.getenv("APPIMAGE_RUNTIME"):
                runtime = Path(os.environ["APPIMAGE_RUNTIME"]).read_bytes()
            else:
                runtime = urllib.request.urlopen("https://github.com/AppImage/type2-runtime/releases/download/continuous/runtime-x86_64", timeout=90).read()
            if hashlib.sha256(runtime).hexdigest() != RUNTIME:
                raise SystemExit("AppImage runtime changed. Review the new release digest before updating the pin.")
            # Tar metadata preserves Linux mode bits even on a Windows build host.
            with tarfile.open(tmp/"payload.tar", "w", format=tarfile.GNU_FORMAT) as tar:
                for f in sorted(app.rglob("*")):
                    info = tar.gettarinfo(str(f), arcname=f.relative_to(app).as_posix())
                    info.uid = info.gid = 0
                    info.uname = info.gname = "root"
                    info.mtime = 0
                    info.mode = 0o755 if f.is_dir() or f.name in ("AppRun","start.sh") else 0o644
                    if f.is_dir():
                        tar.addfile(info)
                    else:
                        with f.open("rb") as stream:
                            tar.addfile(info, stream)
            with (tmp/"payload.tar").open("rb") as stream:
                subprocess.run([os.getenv("MKSQUASHFS","mksquashfs"), "-", "root.sqfs",
                                "-tar","-all-root","-root-mode","755","-noappend","-comp","gzip","-processors","2","-no-progress"],
                                stdin=stream, cwd=tmp, check=True)
            output.write_bytes(runtime + (tmp/"root.sqfs").read_bytes())
            output.chmod(0o755)
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    sums = dest/"SHA256SUMS.txt"
    previous = sums.read_text().splitlines() if sums.exists() else []
    rows = [r for r in previous if not r.endswith("  " + output.name)]
    sums.write_text("\n".join(rows+[digest+"  "+output.name])+"\n", newline="\n")
    print(digest, output.name)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("system", choices=["linux", "mac"])
    parser.add_argument("--out", type=Path, default=ROOT/"dist")
    args = parser.parse_args()
    build(args.out.resolve(), args.system == "mac")
