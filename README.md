# <img src=".github/images/logo.svg" width="36" alt=""> EllisLM

Chat with local AI models through Ollama.

![EllisLM showing how to fix a jittery camera in Python](.github/images/chat.png)

## Download

| System | Download | Status |
|---|---|---|
| Windows 64-bit | [EllisLM-Windows-x64-Setup.zip](https://github.com/praxisaegis/EllisLM/releases/latest/download/EllisLM-Windows-x64-Setup.zip) | Available |
| Windows 32-bit | None | Not supported |
| Windows ARM | | Coming soon |
| Linux x64 | [EllisLM-Linux-x64.AppImage](https://github.com/praxisaegis/EllisLM/releases/latest/download/EllisLM-Linux-x64.AppImage) | Available |
| Mac, Apple Silicon | [EllisLM-macOS-AppleSilicon.dmg](https://github.com/praxisaegis/EllisLM/releases/latest/download/EllisLM-macOS-AppleSilicon.dmg) | Beta |
| Mac, Intel | | Coming soon |

## What it does

- Choose a standard or abliterated model, compare replies and dictate messages.
- Ask about files or screenshots. Use PC mode for local tools. On Windows, VM mode provides a separate Ubuntu system.
- Browse alongside the chat. You and the AI can use the same tabs.
- Watch the context meter. When a chat fills up, summarize older messages or continue in a new chat with a handoff.

## Install on Windows

1. Extract **EllisLM-Windows-x64-Setup.zip** where you want the app to live. Allow roughly 5 to 45 GB for models.
2. Run **Setup.exe**. The installer is unsigned. Windows may warn about an unknown publisher.
3. Agree to the Terms, check the recommended models, and click *Install*.

Setup installs Ollama if you don't have it, gives the app its own Python, downloads the models you picked, and adds shortcuts. If you already use Ollama, Setup points it at this folder's `Models` folder, so models stored elsewhere stop showing up until you change `OLLAMA_MODELS` back.

If something fails, click *Try again*. Finished downloads are kept. *Copy log* copies the details.

## Linux x64 and Apple Silicon

Verify your download against [SHA256SUMS.txt](https://github.com/praxisaegis/EllisLM/releases/latest/download/SHA256SUMS.txt) before installing.

These packages require internet access on first run. They install a local Python environment, Chromium, offline dictation, and an Ollama model. Setup uses an existing local Ollama service when available. Otherwise it starts Ollama, downloading a user-local copy if needed. Existing model locations stay unchanged. Read all four notices and type **I agree** only if you accept them.

### Ubuntu 24.04 x64

From a terminal in the download folder, install the system dependencies, then start the AppImage.

~~~bash
sudo apt install python3-venv python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1 zstd libnotify-bin
chmod +x EllisLM-Linux-x64.AppImage
./EllisLM-Linux-x64.AppImage
~~~

If FUSE is unavailable, add the --appimage-extract-and-run flag. After setup, open EllisLM from Applications. Files live in ~/.local/share/ellis-lm by default.

### Apple Silicon beta

**Beta, not tested on a real desktop.** Install native Python 3.12 first. Mount the DMG and open **Install EllisLM.command**. The disk image is unsigned and unnotarized. Gatekeeper may block it. Verify the published SHA-256 first. If you trust the source, use the individual Open Anyway option in System Settings > Privacy & Security. Keep Gatekeeper enabled.

Open EllisLM.command from your home Applications folder after installation. Data lives under ~/Library/Application Support/EllisLM.

Both ports use host mode only. Review shell requests before approving them. Linux uses Bash and Secret Service. macOS uses zsh and Keychain. The vault requires an unlocked keyring. Browser tools use a separate Chromium window. Voice and screen capture depend on desktop permissions. GPU process reporting requires NVIDIA tools.

## Windows requirements
- Windows 10 or 11, 64-bit, and internet for setup
- 8 GB of memory, 16 to 32 GB recommended
- An NVIDIA or AMD graphics card is recommended. The CPU works too, slower
- For VM mode: Windows Subsystem for Linux (`wsl --install` as administrator, then restart)

## Safety

**18+ only.** Abliterated models can produce harmful content. You are responsible for how you use the app and for following the law and each model's license. Read [TERMS.md](TERMS.md) before installing.

PC mode can run PowerShell on Windows, Bash on Linux or zsh on macOS. Review requests before allowing changes. Browser tools can use signed-in tabs. Enter passwords yourself. Chat runs locally, but browsing and downloads contact external services.

## Build it yourself

From the repository root on Windows, run this in PowerShell with the .NET Framework C# compiler available.

```powershell
& '.\App Files\release\Make Release.ps1'
```

The build writes the Windows zip and `SHA256SUMS.txt` to `Release`. It does not install the app.

For the two previews, use Python 3.12 on the corresponding system. Run python3 ports/package.py linux with squashfs-tools, or python3 ports/package.py mac on Apple Silicon. The desktop packages workflow builds both, runs an isolated model smoke test and combines the checksums. It does not publish a release.

## Legal
EllisLM's own code is under the [MIT License](LICENSE), provided as is, with no warranty. No model weights are included: they are downloaded from their publishers and keep their own licenses. See [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

EllisLM is an independent project. It is not affiliated with or endorsed by Alibaba, Google, Ollama, Anthropic, OpenAI, Microsoft or any other company named here. Nothing in these documents is legal advice.
