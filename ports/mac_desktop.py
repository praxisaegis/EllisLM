"""Apple Silicon. GPU memory is shared with system memory."""
import subprocess

shell = "/bin/zsh"
gui = "cocoa"
name = "macOS"


def keyring():
    from keyring.backends.macOS import Keyring
    return Keyring()


def notify(title, message):
    subprocess.Popen(["osascript", "-e", "on run argv", "-e",
                      "display notification (item 2 of argv) with title (item 1 of argv)",
                      "-e", "end run", "--", title, message])


def gpu():
    return dict(hogs=[], total_mb=0, shared=True)
