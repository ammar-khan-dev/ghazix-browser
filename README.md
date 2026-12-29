# GhaziX Browser

https://github.com/user-attachments/assets/68746971-8a60-4119-bd26-9bef689e3401


**Your Privacy. Your Power.**

## Vibe Coded with AI, Guided by Human Creativity

This browser was built with the help of AI through vibe coding, guided by
human creativity and critical thinking. It is made **only for educational
purposes**.

Almost all websites work in GhaziX. A few websites may not open, because
this browser blocks ads, blocks trackers, filters hosts, and has a shield
(Ghazi Shield) built into it. That protection is the reason some sites do
not load here.

GhaziX is a Windows desktop browser built with Python, PySide6 and Chromium
(Qt WebEngine). It has a dark red falcon theme, a built-in local AI
assistant, ad and tracker blocking, a password vault, and a cyber security
learning lab — all in one browser.

## Features

- **Startup animation** — a Raven intro plays when the browser starts
  (can be turned off in Settings → Appearance)
- **Animated new tab page** — a falcon flies in and lands on the GhaziX
  logo, with flying bird flocks and red particles
- **Ghazi AI** — a local AI assistant in the sidebar or a full tab,
  powered by Ollama on your own PC, with an animated falcon. No cloud
  account is needed to browse
- **Ghazi Shield** — blocks ad and tracker requests with bundled hostname
  rules, with a privacy dashboard and per-site controls
- **Ghazi Vault** — encrypted password vault with a master password
- **Ghazi CyberLab** — offline security lessons, challenges and quizzes
  with XP and achievements
- **Tabs and browsing** — multiple tabs, bookmarks, history (off by
  default), downloads, Ghost Mode private windows, profiles, split
  browsing, reading mode and a command center
- **Performance controls** — Balanced, Gaming, Battery and Memory saver
  modes, tab freezing and a task manager
- **Google Sign-In (optional)** — sign in with your own Google account
  using your own OAuth client file, kept private on your PC
- **Settings** — appearance, animation switches, search engine, privacy,
  website permissions and more

## Screenshots

![Homepage](assets/screenshots/screenshot-01-homepage.png)
*Animated new tab page*

![Tabs](assets/screenshots/screenshot-02-tabs.png)
*Tabs and browsing*

![Ghazi Shield](assets/screenshots/screenshot-03-shield.png)
*Ghazi Shield ad and tracker blocking*

![CyberLab](assets/screenshots/screenshot-04-cyberlab.png)
*Ghazi CyberLab learning lab*

![Ghazi AI](assets/screenshots/screenshot-05-ghazi-ai.png)
*Ghazi AI local assistant*

![Command Center](assets/screenshots/screenshot-06-command-center.png)
*Command Center and performance modes*

![Appearance](assets/screenshots/screenshot-07-appearance.png)
*Appearance and animation settings*

## Tech Stack

- Python 3.11 / 3.12 (64-bit)
- PySide6 with Qt WebEngine (Chromium)
- QSS for the desktop shell styling
- HTML, CSS and JavaScript for the local new tab page
- SQLite for links and optional history
- QSettings for preferences
- Ollama (optional, local) for Ghazi AI

## Run on Windows 10 or 11

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt --timeout 240
.\.venv\Scripts\python.exe main.py
```

Only one instance can use the normal profile at a time.

Ghazi AI needs Ollama installed separately with a local model
(recommended: `qwen3:1.7b`). No model is required to browse.
Test the connection under Settings → Ghazi AI.

Google Sign-In is optional. It needs your own Google OAuth desktop
client JSON file stored privately on your PC — never commit that file
to Git.

## Tests

```powershell
python -m pytest -q
```

## Developer

Developed by Muhammad Ammar Khan
