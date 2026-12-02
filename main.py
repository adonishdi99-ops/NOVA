# main.py
import re
import sys
import time
import threading
import traceback
import webbrowser
import server
from voice import speak, listen
from brain import think, groq_key_problem
from pathlib import Path
from actions import (execute, handle_email_calendar, is_blocked_app,
                     SIMPLE_ACTIONS, DANGEROUS_ACTIONS)
from calendar_agent import find_event_by_name, delete_event_by_id

SHUTDOWN_PHRASES = [
    "shut down nova", "shutdown nova",
    "goodbye nova",   "good bye nova",
    "bye nova",       "bye bye nova",
    "nova goodbye",   "nova bye",
    "nova off",       "nova shut down",
    "turn off nova",  "exit nova",
    "quit nova",      "stop nova",
    "farewell nova",
]

EMAIL_CALENDAR_ACTIONS = {
    "email_unread", "email_read", "email_send",
    "calendar_today", "calendar_upcoming", "calendar_range",
    "calendar_create", "calendar_delete", "calendar_delete_date",
}

DELETE_ACTIONS   = {"calendar_delete", "calendar_delete_date"}
DANGEROUS_LABELS = {
    "system_restart":  "restart your PC",
    "system_shutdown": "shut down your PC",
    "system_sleep":    "put your PC to sleep",
}

KNOWN_ACTIONS = (
    set(SIMPLE_ACTIONS.keys()) |
    {
        "open_app", "close_app",
        "open_website",
        "search_google", "search_youtube",
        "shutdown", "volume_up", "volume_down", "set_volume",
    } |
    EMAIL_CALENDAR_ACTIONS
)

# Gated actions go straight to their confirmation question: the LLM's own line
# ("Restarting your PC.") would announce something that hasn't been approved.
GATED_ACTIONS = set(DANGEROUS_ACTIONS) | DELETE_ACTIONS | {"email_send"}

# A listen() that returns "" faster than this never reached the microphone
# (a real silence timeout takes ~10s), so back off instead of spinning.
MIC_FAIL_FAST_S = 1.0
MIC_RETRY_S     = 2.0

CONFIRM_WORDS = {
    "yes", "yeah", "yep", "confirm", "do it",
    "go ahead", "sure", "correct", "right", "proceed", "okay",
}

# Any of these anywhere in a confirmation reply means "cancel".
NEGATIVE_WORDS = {
    "no", "not", "don't", "dont", "stop", "cancel", "wait",
    "nope", "nah", "never",
}

# Negations that stop an exit phrase from closing NOVA ("don't stop nova").
# "stop" is deliberately absent: "stop nova" is itself an exit phrase.
EXIT_NEGATIONS = {"no", "not", "don't", "dont", "never"}


def _words(text: str) -> list:
    """Lower-cased whole words; keeps apostrophes so "don't" stays one word."""
    text = (text or "").lower().replace("’", "'")
    return re.findall(r"[a-z0-9']+", text)


def _has_phrase(words: list, phrase: str) -> bool:
    """True if `phrase` appears in `words` as a run of whole words."""
    target = phrase.split()
    n = len(target)
    return any(words[i:i + n] == target for i in range(len(words) - n + 1))


def is_confirmed(response: str) -> bool:
    """Whole-word match. Any negative word cancels; anything unclear cancels."""
    words = _words(response)
    if not words or any(w in NEGATIVE_WORDS for w in words):
        return False
    return any(_has_phrase(words, phrase) for phrase in CONFIRM_WORDS)


def wants_shutdown(command: str) -> bool:
    """True only for a whole exit phrase ("goodbye nova") that isn't negated."""
    words = _words(command)
    if any(w in EXIT_NEGATIONS for w in words):
        return False
    return any(_has_phrase(words, phrase) for phrase in SHUTDOWN_PHRASES)


def nova_speak(text: str):
    server.broadcast("SPEAKING", text)
    speak(text)
    server.broadcast("IDLE")


def ask_confirm(prompt: str) -> bool:
    if server.is_muted():
        # Don't open a muted mic. (Typed confirmation needs the real server.py.)
        nova_speak("The mic is muted, so I can't hear a yes. Cancelled.")
        return False
    nova_speak(prompt)
    server.broadcast("LISTENING")
    response = listen()
    confirmed = is_confirmed(response)
    if not confirmed:
        nova_speak("Cancelled.")
    return confirmed


# Bumped every time NOVA starts handling a command. A listen() that began before
# the bump may have recorded NOVA's own voice (or overlapped a typed command),
# so whatever it heard is dropped instead of queued as a new command.
_busy_epoch = 0
_epoch_lock = threading.Lock()


def _begin_busy(busy: threading.Event):
    global _busy_epoch
    with _epoch_lock:
        _busy_epoch += 1
        busy.set()


def _ui_url() -> str:
    """file:// URL of UI.html next to this file, whatever folder NOVA is started from."""
    ui_path = Path(__file__).resolve().parent / "UI.html"
    if not ui_path.exists():
        print(f"[main] WARNING: UI not found at {ui_path}")
    return ui_path.as_uri()


def run():
    problem = groq_key_problem()
    if problem:
        print(f"[main] Cannot start NOVA: {problem}", file=sys.stderr)
        sys.exit(1)

    server.start()
    webbrowser.open(_ui_url())

    # True while a command is being processed/spoken, so the voice thread
    # doesn't pick NOVA's own speech back up (or fight with typed input).
    busy = threading.Event()
    threading.Thread(target=_voice_loop, args=(busy,), daemon=True).start()

    nova_speak("Nova online")

    while True:
        command = server.COMMAND_QUEUE.get()  # blocks until voice OR typed input arrives
        if not command:
            continue

        _begin_busy(busy)
        try:
            should_stop = _process_command(command)
        finally:
            busy.clear()

        if should_stop:
            break


def _voice_loop(busy: threading.Event):
    """Runs on a background thread. Keeps listening on the mic (unless muted
    or a command is currently being processed) and drops recognized speech
    onto the same queue typed commands go into."""
    while True:
        _voice_step(busy)


def _voice_step(busy: threading.Event):
    """One pass of the voice loop. The broadcasts are unchanged from before."""
    if server.is_muted():
        server.broadcast("MUTED")
        time.sleep(0.25)
        return

    with _epoch_lock:
        if busy.is_set():
            started_epoch = None
        else:
            started_epoch = _busy_epoch
    if started_epoch is None:
        time.sleep(0.1)
        return

    server.broadcast("LISTENING")
    started = time.monotonic()
    try:
        command = listen()
    except Exception:
        return

    if not command and time.monotonic() - started < MIC_FAIL_FAST_S:
        print(f"[main] Microphone unavailable; retrying in {MIC_RETRY_S:.0f}s")
        time.sleep(MIC_RETRY_S)
        return

    with _epoch_lock:
        stale = busy.is_set() or _busy_epoch != started_epoch
        if command and not stale:
            server.COMMAND_QUEUE.put(command)
    if command and stale:
        print(f"[main] Dropped speech heard while NOVA was busy: {command!r}")


def _process_command(command: str) -> bool:
    """Runs one command; an exception is logged and spoken, never fatal."""
    try:
        return _handle_command(command)
    except Exception:
        print(f"[main] Command failed: {command!r}")
        traceback.print_exc()
        try:
            nova_speak("Sorry, something went wrong with that.")
        except Exception:
            traceback.print_exc()
        return False


def _handle_command(command: str) -> bool:
    """Processes one command from either input source. Returns True if
    NOVA should shut down after this."""
    if wants_shutdown(command):
        nova_speak("Shutting down. Goodbye.")
        return True

    server.broadcast("PROCESSING", command)
    spoken, action, param = think(command)

    if action == "shutdown":
        nova_speak("Shutting down. Goodbye.")
        return True

    if not action:
        if spoken:
            nova_speak(spoken)
        return False

    if action not in KNOWN_ACTIONS:
        # Don't announce something that won't happen.
        print(f"[main] Ignoring unknown action: {action}")
        nova_speak("Sorry, I don't know how to do that yet.")
        return False

    if spoken and action not in GATED_ACTIONS:
        nova_speak(spoken)

    # ── Confirmation gates ──────────────────────────────────────────────
    if action in DANGEROUS_ACTIONS:
        label = DANGEROUS_LABELS.get(action, action)
        if not ask_confirm(f"Are you sure you want to {label}?"):
            return False

    elif action == "calendar_delete":
        # Find the real event first, confirm with its actual title and date,
        # then delete exactly that event (by id), not a fresh search.
        match, reason = find_event_by_name(param or "")
        if not match:
            nova_speak(reason)
            return False
        if not ask_confirm(f"Are you sure you want to delete '{match['title']}' on {match['when']}?"):
            return False
        server.broadcast("PROCESSING")
        _, result = delete_event_by_id(match["id"], match["title"])
        nova_speak(result)
        return False

    elif action in DELETE_ACTIONS:
        if not ask_confirm(f"Are you sure you want to delete all events on {param}?"):
            return False

    elif action == "email_send":
        parts = (param or "").split("|", 2)
        # Malformed params skip the prompt; handle_email_calendar refuses them.
        if len(parts) == 3:
            to, subject = parts[0].strip(), parts[1].strip()
            if not ask_confirm(f"Send an email to {to} with the subject '{subject}'?"):
                return False

    # ── Execute ─────────────────────────────────────────────────────────
    if action in EMAIL_CALENDAR_ACTIONS:
        server.broadcast("PROCESSING")
        success, result = handle_email_calendar(action, param)
        if result:
            nova_speak(result)
        elif not success:
            nova_speak("I wasn't able to complete that.")
    else:
        success = execute(action, param)
        if not success:
            if action == "open_app" and is_blocked_app(param or ""):
                nova_speak(f"I won't open {param}. It's a system tool I'm not allowed to launch.")
            elif action == "open_app":
                nova_speak(f"I couldn't find {param or 'that app'} on your computer.")
            elif action == "close_app":
                nova_speak(f"I couldn't close {param or 'that app'}.")
            else:
                nova_speak("I wasn't able to complete that action.")

    return False


if __name__ == "__main__":
    run()