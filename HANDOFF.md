# Handoff: Phase 5 and the server work (delete this file in the last commit)

Written by the cloud Claude Code session at the end of the re-audit of
`nova-cleanup-phase1` (head `f6ee9bf` before this file). Read it fully before
touching code.

## Ground rules (from the owner, still in force)

- Work on branch `nova-cleanup-phase1`. Don't commit to `main`, don't merge, don't open a PR. Push the branch when done.
- One commit per sub-phase. Stop after each and report:
  - files changed and what each change does
  - real `pytest` and `pyflakes` output
  - what's unverified (mic, Windows behaviour, real Google)
- Minimal, targeted changes. No rewrite of the Python core.
- Never say something "works" or is "secure" without evidence. Keep improvement ideas separate from bugs.
- `handle_email_calendar(action_name, param)` in `actions.py` must keep its exact signature and `(bool, str|None)` return shape.
- The WebSocket contract the ts-client depends on must not break:
  - structured task message (`task_id`, `from`, `priority`, `payload.command`)
  - `TASK_ACCEPTED` sent before queuing
  - state broadcasts
  - `TASK_RESULT`
  - an empty command returns an immediate failure `TASK_RESULT`
- `nova-agent-client.ts`, `test-client.ts` and the ts-client test suite are regression tests. Keep them, and they must pass.
- The owner's **real `server.py` is the local one**; the GitHub copy is out of date. Never overwrite the local `server.py` with the branch version. `UI.html`: change only if a server fix requires it, and say so.
- The owner approved **all of Phase 5 (5a–5e)** and is moving the work here so the server items can be done too. Use sub-agents for the fixes, then review every diff yourself before committing.

## Phase 5 (approved)

Line numbers are from `f6ee9bf`.

### 5a: safety and robustness
1. **Voice thread can die** (`main.py:182-202`). Only `listen()` is in a try. Any exception from `is_muted()`, `broadcast()` or `sleep` ends the thread for the session.
   - Wrap `_voice_step` in try/except with a backoff, and log it.
   - Make `nova_speak` and the voice-loop broadcasts tolerate a broadcast failure.
   - Also: the repo `server.py` fails silently when port 8765 is taken, then every `broadcast` raises "Event loop is closed". Check whether the real server does the same; if so, `run()` should exit with a clear "is NOVA already running?" message.
2. **`close_app` is never confirmed and uses `/f`** (`actions.py:223-270`). `close_app explorer` kills the taskbar; `close_app cmd` can kill NOVA's own console. The window-title fallback matches substrings: "close calc" could kill "Calculus.docx - Word". Fix:
   - Gate `close_app` with a confirmation.
   - Drop the title-substring kill, or require an exact match.
   - Exclude explorer and terminal hosts.
3. **App opening gets around the blocklist** (`actions.py:149-217`):
   - Fuzzy match (cutoff 75) can pick "Uninstall Zoom.lnk" for "zoom".
   - "registry editor", "regedt32" and "registry" open the registry editor.
   - Fix:
     - Check `is_blocked_app` against the matched target (shortcut stem, `which` result), not only the spoken name.
     - Skip APP_DB keys starting with "uninstall".
     - Add `regedt32`.
     - Strip trailing dots and spaces in `is_blocked_app`.
   - Ask the owner before blocking `cmd` or `powershell`; `cmd` is a deliberate builtin.
4. **Speech heard while Mute is pressed still runs** (`main.py:188` vs `214-217`). Re-check `server.is_muted()` after `listen()` returns before queuing, and the same in `ask_confirm`.
5. **Two mics open at once.** A typed command needing confirmation can call `listen()` while the voice thread is already in `listen()`. Add one mic lock shared by `_voice_step` and `ask_confirm`.
6. The LLM's hidden `shutdown` action (`main.py:46,246`) quits NOVA. It's not in the prompt; route it through the same path as the exit phrases, or drop it.
7. Wrap the launch calls in `_open_app` (`os.startfile`, `Popen`) in `try/except OSError` and return False.

### 5b: tests
- `tests/conftest.py` stubs its own `DANGEROUS_ACTIONS` and a 4-key `SIMPLE_ACTIONS` (the real one has 8). Use the real sets, or assert they're equal. Proof of the gap: changing `actions.DANGEROUS_ACTIONS` to `{"system_sleep"}` still passes everything.
- Add tests for:
  - every gate (`system_restart`, `system_shutdown`, `calendar_delete_date`, `close_app`)
  - one `run()` loop test: a queued command, then "goodbye nova"; busy is cleared and the loop exits
  - success paths with fakes for `send_email` (to/subject/body land in the right headers), `read_latest_email` (mark-as-read `.execute()` called) and `create_event` (end = start + duration, local tz)
  - the fuzzy-match path (fixtures currently force `RAPIDFUZZ_OK=False`)
- Confirm the new tests fail when the matching code is broken (mutation check), and say which.

### 5c: Google and calendar
1. **`create_event` fails on "9:00"** (`calendar_agent.py:107-108,200`). `datetime.fromisoformat('2026-12-11T9:00:00')` raises. Parse with `strptime('%H:%M')`. Also:
   - validate that the date is real
   - check duration is 0–24h
   - refuse past dates or say they're past
   - say the day without the zero padding ("December 4", not "December 04")
2. **Email bodies are decoded wrongly** (`gmail_agent.py:30-39`):
   - Walk the MIME tree recursively, so multipart/mixed with an attachment no longer gives an empty body.
   - Use the part's charset; Latin-1 currently loses characters.
   - Strip tags for HTML-only mail.
   - Cap the length read aloud.
3. **Sign-in errors** (`google_auth.py:37-52`):
   - Treat a corrupt `token.json` as re-auth, and give a clear message for a missing `credentials.json`.
   - Write `token.json` atomically (temp file, then `os.replace`).
   - Detect a scope mismatch: `from_authorized_user_file(path, SCOPES)` hides it, so compare the stored scopes.
4. Say "and N more" when results are cut off:
   - unread count (use `resultSizeEstimate`)
   - upcoming (10)
   - range (20)
   - find-by-name (20, or use `q=`)
5. A failed mark-as-read shouldn't throw away an email that was fetched fine (`gmail_agent.py:91-96`).
6. An overnight event from yesterday is listed as today's at "10:00 PM". Mark it as started yesterday.
7. `calendar_range` with one date says "between X and None"; treat it as a single day.

### 5d: email, prompt, history
1. **`email_send` param** (`actions.py:377`, `main.py:288-293`):
   - A `|` in the subject shifts text into the body, and `##` in the body truncates it.
   - The confirmation must read the body, or a short version, as well as the recipient and subject.
   - Consider a safer split (e.g. split the recipient on the first `|` and the body on the last `|`), and tell the prompt not to use `|` or `##` in text and not to invent addresses.
2. **History records actions that didn't happen** (`brain.py:212-214`). A cancelled restart is stored as "Restarting your PC." Fix: record the outcome ("[cancelled]", "[failed]"). If any tool output goes back to the model, mark it as untrusted data, because email and calendar text is attacker-controlled.
3. **Prompt** (`brain.py`):
   - "calendar tomorrow" should be `calendar_range:{tomorrow}|{tomorrow}`, not `calendar_upcoming`.
   - Add "plain speech, no markdown, no quotes".
   - Strip `*` and backticks from spoken text, and surrounding quotes from params.
   - Add a 7-day date table and the IANA zone from `calendar_agent.LOCAL_ZONE`.
   - "set alarm" only creates a calendar event; say so or remove it.
4. `_percent` (`actions.py:337-340`): `0.5` becomes 0, which mutes the volume. Parse as a float (≤1 means a fraction) and reject negatives.
5. Groq errors: give separate messages for `AuthenticationError` (bad key) and `NotFoundError`/`BadRequestError` (model). Today they say "couldn't reach my brain".

### 5e: dependencies and docs
- Add `; sys_platform == "win32"` to `PyAudio`, `pycaw` and `comtypes` in `requirements.txt`. Today the README's test install fails on Linux and macOS (no portaudio).
- Pin `requests` (imported via `google.auth.transport.requests`) and add `httpx` to `requirements-dev.txt` (used in `tests/test_brain.py`).
- Fix the stale comment in `pytest.ini`.
- Update the README for every behaviour change above.

## Server items (need the real local `server.py`)
Do these after reading the real `server.py` and the ts-client code, as their own commits:
- **C3:** the WebSocket accepts any browser Origin, so any open website can send commands. Add an Origin allow-list (the UI's origin, `null` for file://) and a token for the ts-client. Keep the contract.
- **M4:** repeated, untagged `LISTENING`/`MUTED` broadcasts flood the UI: send only on state change.
- **M11:** validate messages; a JSON array or non-dict crashed the handler. Return an error reply instead of dropping the connection.
- **M8:** typed confirmation through the server, so a dangerous typed command can be confirmed while muted.
- New: the repo `server.py:44` lower-cases typed commands (`text.lower()`), so typed emails are sent all lowercase. Check the real one.
- Then run `nova-agent-client.ts`, `test-client.ts` and the ts-client suite, show the output, and document the WebSocket protocol in the README.

## Not to redo
Phases 1–4 are done and approved:
- confirmations, exit phrases, sleep gate, email_send gate
- no `shell=True`, the blocklist, PATH launch
- local-day calendar logic, tzlocal, all-day events, delete-by-name matching, delete-by-date reporting
- Groq timeout, 429 message, rollback, strict tags
- real success flags, RefreshError handling, the UI path
- the mic fail-fast backoff, the memory cap, requirements cleanup, `legacy/`

Tests: `python -m pytest` (242 passing at `f6ee9bf`) and `python -m pyflakes *.py tests`.
