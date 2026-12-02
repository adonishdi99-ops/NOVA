# NOVA

A voice assistant for Windows, written in Python. You talk to NOVA (or type into its UI), a Groq-hosted LLM decides what you want, and NOVA carries it out: opening apps and websites, controlling volume and power, reading your email and managing your Google Calendar.

> Formerly known as Jarvis / LAM.

## What it can do

| Area | Examples | Notes |
|---|---|---|
| Apps | "open Spotify", "close calculator" | Finds apps from the Start Menu (exact or fuzzy match), a few built-ins, and programs on your PATH |
| Web | "open reddit.com", "search Google for Python tutorials", "search YouTube for Burna Boy" | Opens your default browser |
| Volume | "volume up", "set volume to 40%", "mute" | |
| Screenshots | "take a screenshot" | Opens the Windows snipping overlay (Win+Shift+S) |
| Power | "put my PC to sleep", "restart", "shut down my PC" | Always asks for confirmation first |
| Email (Gmail) | "check my emails", "read my latest email", "email ada@example.com about lunch" | Lists up to 5 unread emails; reading one marks it as read; sending asks for confirmation |
| Calendar | "what's on my calendar today", "what's coming up", "remind me to call mum tomorrow at 9am", "delete gym", "delete everything on Friday" | Uses your PC's timezone; deletes always ask for confirmation |
| Questions | "what is 245 times 18?", "who wrote Things Fall Apart?" | Answered by the LLM (there is no separate calculator tool) |

To close NOVA itself, say "goodbye Nova" or "shut down Nova".

## Safety

- **Confirmation:** restart, shut down, sleep, email sending and calendar deletions all ask "Are you sure…?" first. Only a clear yes counts. Anything containing "no", "not", "don't", "stop", "cancel" or "wait", silence, or a muted mic cancels.
- **Calendar deletes** read back the real event title and date before deleting. "Delete everything on Friday" only removes events that *start* that day.
- **App launching** never goes through a shell. Names with shell characters are refused, as are system tools such as `shutdown`, `format`, `diskpart`, `reg` and `regedit`.
- **Websites** must be real `http(s)` addresses.

## How it works

```
 Microphone ─► speech-to-text ─┐
                               ├─► command queue ─► brain.py (Groq LLM) ─► ##ACTION:name:param## tag
 UI.html (typed) ─► WebSocket ─┘                                                    │
                                                                                    ▼
          spoken reply (edge-tts) ◄── main.py: confirmation gates ◄── actions.py / gmail_agent.py / calendar_agent.py
                     │
                     └─► state updates over WebSocket ─► UI.html
```

1. `voice.py` listens on the microphone and turns speech into text (Google Speech Recognition). Typed commands from the UI arrive over the WebSocket server (`server.py`, `ws://localhost:8765`). Both go into one queue.
2. `brain.py` sends the command and the last few turns of conversation to Groq (`openai/gpt-oss-120b`). The model replies with a short spoken sentence and, when an action is needed, a tag such as `##ACTION:open_app:spotify##`.
3. `main.py` checks the action, asks for confirmation when needed, and runs it through `actions.py` or the Gmail/Calendar agents.
4. NOVA speaks the result with edge-tts and broadcasts its state (listening, processing, speaking) to every connected UI.

The NOVA World TypeScript client also talks to NOVA over the same WebSocket. Its code isn't in this repository.

## Requirements

- Windows 11
- Python 3.11 or 3.12
- A microphone. Speakers are optional; without them, replies are only printed.
- Internet access: Groq, Google speech recognition and edge-tts are all online services.
- A [Groq API key](https://console.groq.com/keys)
- For email and calendar only: a Google Cloud OAuth client (see below)

## Installation

```bash
# 1. Clone the repository
git clone https://github.com/adonishdi99-ops/NOVA.git
cd NOVA

# 2. Create and activate a virtual environment
python -m venv venv
venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Create your .env file
copy .env.example .env
# then open .env and set GROQ_API_KEY
```

## Configuration

### `.env`

```env
GROQ_API_KEY=your_groq_api_key_here   # required
USER_NAME=Boss                        # optional: what NOVA calls you
```

If `GROQ_API_KEY` is missing (or still the placeholder), NOVA refuses to start and tells you how to fix it. Never commit `.env`; it is already in `.gitignore`.

### Gmail and Google Calendar (optional)

1. In the [Google Cloud Console](https://console.cloud.google.com/), create a project and enable the **Gmail API** and **Google Calendar API**.
2. Set up the OAuth consent screen. If the app stays in *Testing*, add your own Google account as a test user.
3. Create an **OAuth client ID** of type **Desktop app**, download its JSON, and save it as `credentials.json` in the NOVA folder.
4. The first email or calendar command opens your browser to sign in. NOVA then saves `token.json` next to `credentials.json`.

Both files are in `.gitignore`. While the OAuth app is in *Testing* mode, Google expires the sign-in after about 7 days. NOVA will then tell you to delete `token.json` and restart to sign in again.

## Usage

```bash
python main.py
```

NOVA opens `UI.html` in your browser and says "Nova online". Then either speak, or type into the UI. The mic button in the UI mutes the microphone.

## Troubleshooting

| Message or symptom | Fix |
|---|---|
| `Cannot start NOVA: GROQ_API_KEY is not set` | Add your key to `.env` (see Configuration) |
| `Microphone unavailable; retrying in 2s` | Check a microphone is connected and allowed in Windows privacy settings, and that PyAudio is installed (`pip install -r requirements.txt`) |
| `Audio output unavailable` | No speaker or headphone device was found. NOVA keeps working and prints its replies |
| `WARNING: could not detect your local timezone` | Run `pip install -r requirements.txt` (needs `tzlocal` and `tzdata`); otherwise calendar times are in UTC |
| "My Google sign-in has expired…" | Delete `token.json` and restart NOVA |
| "I'm being rate limited by Groq…" | Wait a minute; the free Groq tier has request limits |

## Running the tests

```bash
pip install -r requirements.txt -r requirements-dev.txt
pytest
```

The tests replace the microphone, speakers, Groq, Google and Windows APIs with stand-ins, so they also run on macOS and Linux. They cover confirmation and exit phrases, app-name validation, action-tag parsing, Groq error handling, calendar logic (including timezones and all-day events), and Google sign-in handling.

## Project structure

```
NOVA/
├── main.py              # Entry point: command loop, voice thread, confirmation gates
├── server.py            # WebSocket server (ws://localhost:8765) and the shared command queue
├── brain.py             # Groq LLM calls, system prompt, ##ACTION## tag parsing
├── actions.py           # Apps, web, volume, screenshot, power; email/calendar dispatch
├── voice.py             # Speech-to-text (microphone) and text-to-speech (edge-tts + pygame)
├── memory.py            # In-memory conversation history (cleared when NOVA exits)
├── gmail_agent.py       # Gmail: unread summary, read latest, send
├── calendar_agent.py    # Google Calendar: list, create, delete by name or date
├── google_auth.py       # Google OAuth sign-in and token refresh
├── UI.html              # Browser UI (state display, typed commands, mute)
├── requirements.txt     # Runtime dependencies (pinned)
├── requirements-dev.txt # Test dependencies
├── pytest.ini
├── tests/               # Unit tests
├── legacy/              # Old manual scripts, not used or supported
├── .env.example
└── LICENCE
```

## Limitations

- Windows only: app launching, volume, screenshots and power control use Windows APIs.
- Confirmations must be spoken; typing "yes" in the UI doesn't confirm yet.
- Conversation memory lasts only for the current session.
- Email and calendar results are read out to you but aren't passed back to the LLM, so follow-ups like "reply to that" don't work.
- Delete-by-name only looks at your next 20 events.

## Roadmap

- [ ] Confirm actions by typing in the UI
- [ ] Persistent memory
- [ ] Follow-up questions about emails and events
- [ ] Cancel a pending shutdown or restart
- [ ] Persistent, refreshable app index

## Contributing

Issues and pull requests are welcome. For major changes, please open an issue first to discuss what you would like to change.

## License

Released under the [MIT License](LICENCE).

## Author

**Adonis**, Software Engineering student at FUNAAB, Nigeria.
