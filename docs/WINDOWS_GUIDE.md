# Windows Setup Guide

Follow these steps to run **Koe-no-Kage** cleanly on Windows.

## Prerequisites

1. **Python 3.10+**: Install from [python.org](https://www.python.org/) and enable **"Add Python to PATH"**.
2. **Node.js 20+**: Install from [nodejs.org](https://nodejs.org/) (needed to build/run the web stage).
3. **FFmpeg**: Download a Windows build from [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) and add its `bin` folder to your system `PATH`.
4. **Git**: Install from [git-scm.com](https://git-scm.com/).

## Installation

1. Open PowerShell or Command Prompt in the `Koe-no-Kage` folder.
2. Run:
   ```cmd
   install_reqs.bat
   ```
3. Configure your provider API key via environment variables (or run `python scripts\connect_account.py <google|chatgpt|claude>`).

## Running

- **Web API:** run `run_web.bat` (or `python main.py --web`).
- **Web Stage:** in a second terminal, run `cd client && npm install && npm run dev`, then open `http://localhost:5173`.
- **Terminal Mode:** run `python main.py --chat` (voice) or `python main.py --text` (keyboard-only).

## Troubleshooting

- **`python` not recognized:** Re-run the Python installer with "Add to PATH" checked, or add Python manually in Environment Variables.
- **Microphone not captured:** Verify your default input device in Windows Sound Settings.
- **Host screen capture scaling:** Set display scaling to 100% if using optional `pyautogui` capture, or prefer browser screen sharing in the web stage.
