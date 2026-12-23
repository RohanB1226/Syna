# Project SYNA — Personal Windows Desktop AI Agent

**SYNA** is a local, privacy-first Windows desktop AI assistant embodied as a deep-purple glowing cat companion. Powered by **PySide6**, **Ollama (`llama3.2:3b`)**, organized **transparent PNG character sprites**, and **local offline Text-to-Speech (`QtTextToSpeech`)**, SYNA combines natural-language reasoning with a modular Python tool-execution engine.

## Highlights

- **Exact Reference Character & Asset Pipeline** ([assets/character/](file:///c:/ROHAN/Projects/SYNA/assets/character)):
  - 9 consistent, transparent `256x256` RGBA PNG animation sequences (50 frames + `manifest.json`):
    - `idle/` (8 frames — sitting, blinking, gentle tail sway & look around)
    - `sleeping/` (6 frames — curled-up sleeping with floating lavender `Z` symbols)
    - `peeking/` (4 frames — ears, head, and paws peeking from the bottom edge)
    - `walking/` (6 frames — smooth mirrored walk cycle)
    - `happy/` (6 frames — curved closed eyes, hops, glowing burst ticks & sparkle)
    - `curious/` (4 frames — head tilt, raised paw, floating `?`)
    - `thinking/` (6 frames — paw tap & glowing thought cloud)
    - `talking/` (4 frames — subtle movements & sound arcs synced to speech)
    - `waking_up/` (6 frames — smooth curled-sleeping → sleepy stretch/yawn → awake transition)
  - Regenerate or customize frames anytime via `.\venv\Scripts\python.exe tools\generate_character_assets.py`.
- **Modular Offline Voice System** (`syna/voice/`):
  - Powered by **PySide6 `QtTextToSpeech`** (Windows **OneCore / WinRT** & **SAPI** offline engines — zero extra installs).
  - Non-blocking, interruptible speech coordinated directly with SYNA's `talking` / `curious` / `idle` animations.
  - Full **Voice Settings** tab: Speech Provider selector, installed Voice selector, Voice Personality presets (*Friendly & Soft*, *Playful & Bright*, *Calm & Cozy*, *Crisp Assistant*, *Custom*), **Speed**, **Pitch**, **Volume** sliders, **Test Voice / Stop**, and **Enable/Disable**.
  - Clean `TextToSpeechProvider` and `SpeechToTextProvider` interfaces for future neural TTS/STT plugins.
- **Fast AI Brain + Instant Fast-Path Router** (`syna/brain/`):
  - Instant deterministic execution (~3 ms) for direct commands like `"open downloads"`, `"no open it"`, `"open chrome"`, `"open chrome and go to youtube"`, `"recent downloads"`, and `"what apps are open?"`.
  - Dynamic tool-schema selection, `keep_alive: "30m"`, compact context, startup warmup, and live token streaming with Ollama (`http://localhost:11434/api/chat`, `llama3.2:3b`).
- **29 Modular Tools** (`syna/tools/`):
  - **Computer Control**: Open/close/switch/list Windows apps, open websites, run PowerShell/CMD commands (confirmation + destructive-command blocklist).
  - **File Management**: `open_folder` (Explorer), `list_directory`, search by name/extension/content, open files, create folders/docs, rename/move (safe collision handling), recent downloads, SHA-256 duplicates, read `.txt`/`.md`/code/`.docx`/`.pdf`, and **plan + confirm + organise Downloads**.
  - **Browser & Internet**: DuckDuckGo web search, webpage text extraction, and extensible `BrowserAutomationAdapter`.
  - **Screen Awareness**: Active window title + opt-in single screenshot capture (`data/screenshots/`) with no continuous recording.
  - **Persistent Memory**: Atomic JSON storage in `data/memory.json` and `data/conversations.json`.

## Quick Start

1. **Ensure Ollama is running with `llama3.2:3b`**:
   ```powershell
   ollama list
   # If llama3.2:3b isn't listed yet:
   ollama pull llama3.2:3b
   ```

2. **Launch SYNA** using the existing `venv`:
   - Double-click **`run_syna.bat`**, or run:
   ```powershell
   .\venv\Scripts\python.exe main.py
   ```

3. **Interact with SYNA**:
   - **Click** SYNA to open/hide the neon-glass chat window.
   - **Drag** her anywhere on the desktop.
   - **Double-click** to pet her.
   - **Right-click** for Animations (`Idle`, `Sleeping`, `Wake Up`, `Peek from Bottom`, `Walk Around`, etc.), **Voice Settings...**, **Settings & Memory...**, or Quit.

## Project Layout

```text
SYNA/
├── main.py                              # Entry point
├── run_syna.bat                         # One-click Windows launcher
├── requirements.txt                     # Minimal deps (PySide6, requests)
├── assets/character/                    # 9 transparent RGBA PNG state folders + manifest.json
├── tools/generate_character_assets.py   # Asset exporter script
├── data/                                # Runtime config, memory, conversations, logs, screenshots
└── syna/
    ├── app.py                           # Top-level controller coordinating cat, chat, brain & voice
    ├── config.py                        # Settings dataclass & atomic JSON persistence
    ├── character/                       # CharacterAssetManager & CharacterAnimator state machine
    ├── voice/                           # Modular TTS providers (WinRT/SAPI) & VoiceManager
    ├── brain/                           # Fast-path router, personality, Ollama client & QThread agent
    ├── tools/                           # Tool registry (computer, files, browser, screen, memory)
    ├── memory/                          # Persistent JSON memory & conversation store
    ├── core/                            # Windows shell folder paths & rotating file logging
    └── ui/                              # CatRenderer, CatWidget, ChatWindow, SettingsDialog, SynaTray
```
