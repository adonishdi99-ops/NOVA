"""H5: speech heard while NOVA is busy is dropped, not queued as a command;
muted confirmation doesn't open the mic; a dead mic doesn't spin the loop.
The loop's broadcasts must stay exactly as before (M4 waits for server.py)."""
import threading


def queued(main_mod):
    q, items = main_mod.server.COMMAND_QUEUE, []
    while not q.empty():
        items.append(q.get_nowait())
    return items


def test_idle_speech_is_queued_as_command(main_mod):
    busy = threading.Event()
    main_mod.listen = lambda: "open spotify"
    main_mod._voice_step(busy)
    assert queued(main_mod) == ["open spotify"]
    assert main_mod._test_calls["broadcasts"] == [("LISTENING",)]


def test_speech_overlapping_a_typed_command_is_dropped(main_mod, capsys):
    """A typed command arrives while the mic is open; the mic then records
    NOVA's own reply. That must not come back as a new command."""
    busy = threading.Event()

    def mic_hears_nova():
        main_mod._begin_busy(busy)                       # main loop starts the typed command
        return "are you sure you want to shut down your pc"
    main_mod.listen = mic_hears_nova
    main_mod._voice_step(busy)
    assert queued(main_mod) == []
    assert "Dropped speech heard while NOVA was busy" in capsys.readouterr().out


def test_speech_from_before_a_finished_command_is_still_dropped(main_mod):
    """busy was set and cleared again during one long listen: still stale."""
    busy = threading.Event()

    def long_listen():
        main_mod._begin_busy(busy)
        busy.clear()
        return "nova online"
    main_mod.listen = long_listen
    main_mod._voice_step(busy)
    assert queued(main_mod) == []


def test_no_listening_while_busy(main_mod, monkeypatch):
    busy = threading.Event()
    main_mod._begin_busy(busy)
    called = []
    main_mod.listen = lambda: called.append(1) or "x"
    monkeypatch.setattr(main_mod.time, "sleep", lambda s: None)
    main_mod._voice_step(busy)
    assert called == [] and main_mod._test_calls["broadcasts"] == []


def test_muted_step_broadcasts_muted_and_never_listens(main_mod, monkeypatch):
    main_mod._test_calls["muted"] = True
    main_mod.listen = lambda: (_ for _ in ()).throw(AssertionError("mic opened while muted"))
    monkeypatch.setattr(main_mod.time, "sleep", lambda s: None)
    main_mod._voice_step(threading.Event())
    assert main_mod._test_calls["broadcasts"] == [("MUTED",)]


def test_dead_mic_backs_off_instead_of_spinning(main_mod, monkeypatch):
    slept = []
    monkeypatch.setattr(main_mod.time, "sleep", slept.append)
    main_mod.listen = lambda: ""                          # returns instantly: mic never opened
    main_mod._voice_step(threading.Event())
    assert slept == [main_mod.MIC_RETRY_S]


def test_normal_silence_does_not_back_off(main_mod, monkeypatch):
    slept, clock = [], iter([100.0, 110.5])               # a real 10s silence timeout
    monkeypatch.setattr(main_mod.time, "sleep", slept.append)
    monkeypatch.setattr(main_mod.time, "monotonic", lambda: next(clock))
    main_mod.listen = lambda: ""
    main_mod._voice_step(threading.Event())
    assert slept == [] and queued(main_mod) == []


def test_muted_confirmation_cancels_without_opening_mic(main_mod):
    main_mod._test_calls["muted"] = True
    main_mod.listen = lambda: (_ for _ in ()).throw(AssertionError("mic opened while muted"))
    assert main_mod.ask_confirm("Are you sure you want to restart your PC?") is False
    assert main_mod._test_calls["spoken"] == ["The mic is muted, so I can't hear a yes. Cancelled."]
