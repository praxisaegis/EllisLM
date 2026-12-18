# Third-party notices

Last checked: December 18, 2026. This is a good-faith summary, not legal advice. Each project's own license text is what counts.

**What this repository and the Setup zip contain:** only EllisLM's own code. Nothing in the tables below is bundled. Setup, or the app when you ask for it, downloads each item from its official source onto your computer, where that item's own license applies to you. If you pass any of these items on to someone else, you have to follow its license yourself.

EllisLM is not affiliated with, endorsed by, or sponsored by any company or project listed here. Names and trademarks belong to their owners.

## Programs

| Item | Used for | License or terms |
|---|---|---|
| [Ollama](https://github.com/ollama/ollama) | Runs the models | MIT for the source code. The [Ollama Terms of Service](https://ollama.com/terms) also apply to its software and services, and require users to be 18 or older |
| [Python 3.11](https://docs.python.org/3/license.html) | Runs the app | PSF License Version 2 |
| [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/) | Draws the app window and browser tabs | Microsoft Software License Terms (proprietary, free) |
| Microsoft Edge | Fallback browser window | Microsoft Software License Terms (proprietary, free) |
| Windows Subsystem for Linux, Ubuntu 24.04 | Optional VM | Microsoft and Canonical terms. Ubuntu packages each have their own license |
| [OpenCode](https://github.com/anomalyco/opencode) | Optional coding agent, only if you install it yourself | MIT. EllisLM is not built by the OpenCode team |

## AI models

No model weights are included. The licenses below are what each publisher stated when this was last checked. Read the model's own page before you use or share it.

| Model | Publisher | License or terms |
|---|---|---|
| [Qwen 3.5](https://huggingface.co/Qwen/Qwen3.5-9B) (standard models offered by Setup) | Alibaba Cloud, Qwen team | Apache-2.0 |
| [huihui_ai/qwen3.5-abliterated](https://ollama.com/huihui_ai/qwen3.5-abliterated) (abliterated models offered by Setup) | huihui-ai, modified from Qwen 3.5 | Apache-2.0. See the publisher's usage warnings below |
| Gemma 4 and abliterated versions of it (optional) | Google; huihui-ai for the modified versions | Apache-2.0 ([Gemma 4 license](https://gemma.ai/resources/apache-2/)) |
| Gemma 1, 2, 3, 3n and other earlier Gemma models (optional) | Google | [Gemma Terms of Use](https://gemma.ai/resources/terms/), **including the [Gemma Prohibited Use Policy](https://ai.google.dev/gemma/prohibited_use_policy)**. These also apply to modified versions, such as abliterated ones. Anyone who redistributes them must pass on the terms, the use restrictions, and a notice |
| [Vosk small US English 0.15](https://alphacephei.com/vosk/models) | Alpha Cephei | Apache-2.0 |
| Whisper (optional, converted by Systran) | OpenAI | MIT |
| Any other model you download | Its publisher | That model's own license and usage policy |

**About abliterated models.** Their publisher warns that safety filtering is reduced, that outputs may be sensitive or inappropriate, that they are not suitable for underage users, that they are meant for research and testing, and that users are solely responsible for the legal and ethical consequences. EllisLM passes that warning on: abliterated models can produce harmful content. See TERMS.md, sections 3, 4 and 6.

## Python packages

Versions are pinned in `App Files/requirements.lock`. Licenses come from each package's own metadata. The full texts are installed with the packages in `App Files/python/Lib/site-packages`.

| Package | Version | License |
|---|---|---|
| anyio | 4.16.0 | MIT |
| av | 18.1.1 | BSD-3-Clause |
| bottle | 0.13.5 | MIT |
| certifi | 2026.11.20 | MPL-2.0 |
| cffi | 2.1.1 | MIT-0 |
| charset-normalizer | 3.5.3 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| clr_loader | 0.3.1 | MIT |
| colorama | 0.4.6 | BSD-3-Clause |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause |
| ctranslate2 | 4.9.3 | MIT |
| ddgs | 9.16.1 | MIT |
| faster-whisper | 1.2.1 | MIT |
| filelock | 4.6.1 | MIT |
| flatbuffers | 26.12.11 | Apache-2.0 |
| fsspec | 2026.9.0 | BSD-3-Clause |
| google-api-core | 2.46.2 | Apache-2.0 |
| google-api-python-client | 2.204.1 | Apache-2.0 |
| google-auth | 2.63.7 | Apache-2.0 |
| google-auth-httplib2 | 0.4.4 | Apache-2.0 |
| google-auth-oauthlib | 1.6.0 | Apache-2.0 |
| googleapis-common-protos | 1.76.0 | Apache-2.0 |
| greenlet | 3.5.6 | MIT AND PSF-2.0 |
| h11 | 0.16.0 | MIT |
| hf-xet | 1.8.2 | Apache-2.0 |
| httpcore2 | 2.18.1 | BSD-3-Clause |
| httplib2 | 0.32.1 | MIT |
| httpx2 | 2.18.1 | BSD-3-Clause |
| huggingface_hub | 2.8.0 | Apache-2.0 |
| idna | 3.22 | BSD-3-Clause |
| lxml | 6.2.1 | BSD-3-Clause |
| numpy | 2.4.6 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| oauthlib | 4.0.1 | BSD-3-Clause |
| onnxruntime | 1.32.0 | MIT |
| opentelemetry-api | 1.46.2 | Apache-2.0 |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pillow | 13.0.0 | MIT-CMU |
| playwright | 1.66.0 | Apache-2.0 |
| primp | 2.0.2 | MIT |
| proto-plus | 1.29.0 | Apache-2.0 |
| protobuf | 7.37.0 | BSD-3-Clause |
| proxy_tools | 0.1.0 | MIT |
| psutil | 7.2.2 | BSD-3-Clause |
| pyasn1 | 0.6.5 | BSD-2-Clause |
| pyasn1_modules | 0.4.2 | BSD-2-Clause |
| pycparser | 3.12 | BSD-3-Clause |
| pyparsing | 3.3.4 | MIT |
| pypdf | 7.4.1 | BSD-3-Clause |
| pythonnet | 3.2.1 | MIT |
| pywebview | 6.2.1 | BSD-3-Clause |
| PyYAML | 6.0.5 | MIT |
| requests | 2.34.2 | Apache-2.0 |
| requests-oauthlib | 2.0.0 | ISC |
| srt | 3.5.3 | MIT |
| tokenizers | 0.23.3 | Apache-2.0 |
| tqdm | 4.70.2 | MPL-2.0 AND MIT |
| truststore | 0.10.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| uritemplate | 4.2.0 | BSD 3-Clause OR Apache-2.0 |
| urllib3 | 2.8.1 | MIT |
| vosk | 0.3.45 | Apache-2.0 |
| websockets | 17.4 | BSD-3-Clause |

Some packages carry other software inside them, with its own license. Examples: PyAV (`av`) includes FFmpeg and codec libraries (LGPL, and GPL for some parts), Playwright includes Node.js (MIT), and NumPy includes OpenBLAS (BSD-3-Clause). See the license files inside each package.

## Plugins

Plugins you install from GitHub are third-party code under their own licenses.

## Linux and macOS preview packages

- [AppImage Type 2 runtime](https://github.com/AppImage/type2-runtime) embeds the Linux launcher. Its source and bundled library notices are available upstream.
- [keyring](https://github.com/jaraco/keyring) and [SecretStorage](https://github.com/mitya57/secretstorage) provide access to system credential services.
- [PyObjC](https://github.com/ronaldoussoren/pyobjc), [PyGObject](https://pygobject.gnome.org/) and system WebKit provide the native interface.
- [Playwright](https://playwright.dev/python/) downloads a Chromium browser and its bundled notices during installation.
