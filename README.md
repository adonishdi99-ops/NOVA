# NOVA

A Python-based, voice-controlled AI assistant for Windows. NOVA listens to your voice, turns speech into text, uses an LLM "brain" to work out what you want, and carries it out through a fixed set of actions.

> Formerly known as Jarvis / LAM.

## Features

- **Voice and text**: talk to your PC, or type in the UI
- **LLM brain**: turns plain language into one action from a fixed list, and ignores anything that isn't on it
- **Apps**: opens and closes apps by name, using an index of your Start menu
- **Web**: opens websites and searches Google and YouTube in your browser
- **System control**: volume, screenshots, settings, sleep, restart, shutdown
- **Email (Gmail)**: reads unread and latest emails, and sends new ones
- **Calendar (Google Calendar)**: reads, creates and deletes events, by name or by date
- **Confirmation**: asks before it restarts or shuts down the PC, or deletes calendar events
- **UI**: a page that shows what NOVA is doing, with a mute button

## Architecture

```
Microphone -> Speech to text --+
                               +-> LLM brain -> Action tag -> Check -> Action
Typed in the UI ---------------+
```

1. **Speech to text** uses Google's speech recognition, through the SpeechRecognition package.
2. **The LLM brain** (`openai/gpt-oss-120b` on Groq) replies with a short sentence and, when needed, an action tag such as `##ACTION:open_app:spotify##`.
3. **The check** drops unknown actions and asks you to confirm risky ones.
4. **The action** runs, and NOVA speaks with a Microsoft Edge voice (edge-tts).

NOVA remembers the conversation until you close it.

## Requirements

- Windows
- Python 3.13 or newer
- A working microphone
- A [Groq](https://console.groq.com/keys) API key
- For email and calendar: a Google Cloud OAuth client with the Gmail and Calendar APIs turned on

## Installation

```bash
# 1. Clone the repository
git clone https://github.com/adonishdi99-ops/nova.git
cd nova

# 2. Create and activate a virtual environment
python -m venv venv
venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt
pip install PyAudio pycaw rapidfuzz tzlocal

# 4. Set up your environment variables
copy .env.example .env
# then open .env and add your Groq key
```

The second `pip` line adds microphone access (PyAudio), exact volume control (pycaw), app names that are close but not exact (rapidfuzz) and your local time zone (tzlocal).

## Configuration

Create a `.env` file in the project root (see `.env.example`):

```env
GROQ_API_KEY=your_key_here
USER_NAME=what_nova_should_call_you
```

For email and calendar, download your Google OAuth client file, name it `credentials.json` and put it in the project root. The first time you use them, your browser opens so you can sign in, and NOVA saves the result in `token.json`.

Never commit `.env`, `credentials.json` or `token.json`. They are already listed in `.gitignore`.

## Usage

```bash
python main.py
```

Then try saying things like:

- "Open YouTube"
- "Search Google for Python tutorials"
- "Take a screenshot"
- "Turn the volume up"
- "What's on my calendar today?"
- "Remind me to call Mum tomorrow at 9am"
- "Goodbye Nova"

## Project Structure

```
nova/
├── main.py              # Entry point: listens, asks to confirm, runs actions
├── brain.py             # The prompt and the LLM call
├── actions.py           # Apps, web, volume and system actions
├── gmail_agent.py       # Email
├── calendar_agent.py    # Calendar
├── google_auth.py       # Google sign-in
├── voice.py             # Listening and speaking
├── memory.py            # The current conversation
├── server.py            # Connects the UI to NOVA
├── UI.html              # The interface
├── search_agent.py      # Web search answers (not connected yet)
├── requirements.txt
├── .env.example
└── LICENCE
```

## Safety Notes

NOVA can restart or shut down your PC and delete calendar events. It asks first, and only goes ahead if you say yes. It does not ask before it sends an email or closes an app, so save your work and check the address you give it.

## Roadmap

- [ ] Full AI-agent architecture with autonomous task handling
- [ ] Memory that lasts between sessions
- [ ] RAG capabilities
- [ ] More tools and integrations

## Contributing

Issues and pull requests are welcome. For major changes, please open an issue first to discuss what you would like to change.

## License

Released under the [MIT License](LICENCE).

## Author

**Adonis**, Software Engineering student at FUNAAB, Nigeria.