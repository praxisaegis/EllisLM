# <img src=".github/images/logo.svg" width="36" alt=""> EllisLM

Chat with AI models running on your Windows PC through Ollama.

![EllisLM showing how to fix a jittery camera in Python](.github/images/chat.png)

## Download

| Your computer | Download | Status |
|---|---|---|
| Windows 10/11, 64-bit Intel or AMD (most PCs) | `EllisLM-Windows-x64-Setup.zip` | Coming soon |
| Windows on ARM (Snapdragon laptops) | | Coming soon |
| Windows 32-bit | | Not supported. Ollama needs 64-bit Windows |
| Linux, 64-bit | | Coming soon |
| Mac with Apple Silicon (M1 or newer) | | Coming soon, beta |
| Mac with Intel | | Not planned |

**Not sure which one?** On Windows, open Settings > System > About > System type. On Mac, open the Apple menu > About This Mac. On Linux, run `uname -m`.

## What it does

- Choose a standard or abliterated model, compare replies and dictate messages.
- Ask about files or screenshots. Use PC mode for local tools or VM mode for a separate Ubuntu system.
- Browse alongside the chat. You and the AI can use the same tabs.
- Watch the context meter. When a chat fills up, summarize older messages or continue in a new chat with a handoff.

## Install

1. Extract **EllisLM-Windows-x64-Setup.zip** where you want the app to live. Allow roughly 5 to 45 GB for models.
2. Run **Setup.exe**. The installer is unsigned. Windows may warn about an unknown publisher.
3. Agree to the Terms, check the recommended models, and click *Install*.

Setup installs Ollama if you don't have it, gives the app its own Python, downloads the models you picked, and adds shortcuts. If you already use Ollama, Setup points it at this folder's `Models` folder, so models stored elsewhere stop showing up until you change `OLLAMA_MODELS` back.

If something fails, click *Try again*. Finished downloads are kept. *Copy log* copies the details.

## Requirements
- Windows 10 or 11, 64-bit, and internet for setup
- 8 GB of memory, 16 to 32 GB recommended
- An NVIDIA or AMD graphics card is recommended. The CPU works too, slower
- For VM mode: Windows Subsystem for Linux (`wsl --install` as administrator, then restart)

## Safety

**18+ only.** Abliterated models can produce harmful content. You are responsible for how you use the app and for following the law and each model's license. Read [TERMS.md](TERMS.md) before installing.

PC mode can run PowerShell commands. Review requests before allowing changes. Browser tools can use signed-in tabs. Enter passwords yourself. Chat runs locally, but browsing and downloads contact external services.

## Build it yourself

From the repository root on Windows, run this in PowerShell with the .NET Framework C# compiler available.

```powershell
& '.\App Files\release\Make Release.ps1'
```

The build writes the Windows zip and `SHA256SUMS.txt` to `Release`. It does not install the app.

## Legal
EllisLM's own code is under the [MIT License](LICENSE), provided as is, with no warranty. No model weights are included: they are downloaded from their publishers and keep their own licenses. See [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

EllisLM is an independent project. It is not affiliated with or endorsed by Alibaba, Google, Ollama, Anthropic, OpenAI, Microsoft or any other company named here. Nothing in these documents is legal advice.
