#!/bin/bash
set -euo pipefail
umask 077
src=$(cd "$(dirname "$0")" && pwd)
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
case "$(uname -sm)" in
  "Linux x86_64")
    dest="${XDG_DATA_HOME:-$HOME/.local/share}/ellis-lm"
    python=/usr/bin/python3
    ;;
  "Darwin arm64")
    dest="$HOME/Library/Application Support/EllisLM"
    python=$(command -v python3.12 || true)
    ;;
  *) echo "Use Ubuntu 24.04 x64 or macOS on Apple Silicon."; exit 1 ;;
esac
if [[ -f "$dest/installed" && "${1:-}" != --setup ]] && cmp -s "$dest/installed" "$src/version"; then
  exec /bin/bash "$dest/start.sh"
fi
if [[ ! -t 0 && "${1:-}" != --ci ]]; then
  if command -v x-terminal-emulator >/dev/null; then
    if [[ -n "${APPIMAGE:-}" ]]; then exec x-terminal-emulator -e "$APPIMAGE" --setup; fi
    exec x-terminal-emulator -e /bin/bash "$src/AppRun" --setup
  fi
  echo "Open this installer in a terminal." >&2
  exit 1
fi
if [[ "${1:-}" == --ci && "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]]; then
  model=qwen3:0.6b
else
  for doc in TERMS.md LICENSE THIRD-PARTY-NOTICES.md NOTICE.txt; do
    if command -v less >/dev/null; then less -X -E "$src/$doc"; else cat "$src/$doc"; fi
    read -r -p "Press Enter to continue. Ctrl+C cancels. " answer
  done
  read -r -p 'I am 18 or older and accept all four pages. Type "I agree" to install: ' answer
  [[ "$answer" == "I agree" ]] || exit 1
  echo "Setup will download dependencies, Chromium, English dictation and a model."
  echo "If Ollama is missing, a private copy of the runtime will be installed."
  read -r -p 'Ollama model [qwen3:0.6b]: ' model
  model=${model:-qwen3:0.6b}
fi
[[ "$model" =~ ^[A-Za-z0-9][A-Za-z0-9._:/-]*$ ]] || exit 1
if [[ "$(uname)" == Linux ]]; then
  if ! "$python" -c 'import gi, venv, ensurepip; gi.require_version("WebKit2","4.1"); from gi.repository import WebKit2, Gtk' 2>/dev/null || ! command -v zstd >/dev/null; then
    echo 'Required Ubuntu packages: sudo apt install python3-venv python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1 zstd libnotify-bin'
    exit 1
  fi
elif [[ -z "$python" ]]; then
  echo "Install Apple Silicon Python 3.12 from python.org or Homebrew, then rerun setup."
  exit 1
fi
if [[ "$(uname)" == Darwin && "$("$python" -c 'import platform;print(platform.machine())')" != arm64 ]]; then
  echo "Use native Apple Silicon Python, not Rosetta."; exit 1
fi
mkdir -p "$dest/App Files/plugins"
cd "$dest"
if [[ "$(uname)" == Linux ]]; then
  "$python" -m venv --system-site-packages venv
else
  "$python" -m venv venv
fi
venv/bin/python -m pip install --upgrade pip wheel setuptools
venv/bin/python -m pip install -r "$src/requirements.txt"
venv/bin/python -m playwright install chromium
cp "$src/start.sh" "$src/setup_models.py" "$src/TERMS.md" "$src/LICENSE" "$src/THIRD-PARTY-NOTICES.md" "$src/NOTICE.txt" .
cp -R "$src/app" "$src/skills" "App Files/"
cp -R "$src/plugins/browser" "App Files/plugins/"
if [[ ! -e "App Files/plugins/plugins.json" ]]; then cp "$src/plugins/plugins.json" "App Files/plugins/"; fi
venv/bin/python setup_models.py "$model"
chmod 700 start.sh
if [[ "$(uname)" == Darwin ]]; then
  mkdir -p "$HOME/Applications"
  printf '#!/bin/bash\nexec /bin/bash "%s/start.sh"\n' '$HOME/Library/Application Support/EllisLM' > "$HOME/Applications/EllisLM.command"
  chmod 700 "$HOME/Applications/EllisLM.command"
else
  menus="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
  mkdir -p "$menus"
  printf '[Desktop Entry]\nType=Application\nName=EllisLM\nExec="%s/start.sh"\nIcon=%s/App Files/app/logo.svg\nCategories=Utility;\nTerminal=false\n' "$dest" "$dest" > "$menus/ellislm.desktop"
fi
cp "$src/version" installed
if [[ "${1:-}" != --ci ]]; then exec /bin/bash "$dest/start.sh"; fi
