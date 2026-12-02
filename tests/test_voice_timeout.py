"""H1: voice.listen() must return "" on a mic timeout instead of raising."""
import sys
import types

import pytest
import speech_recognition as sr


@pytest.fixture
def voice_mod(monkeypatch):
    # voice.py initialises pygame's mixer and imports edge_tts at import time.
    mixer = types.ModuleType("pygame.mixer")
    mixer.init = lambda: None
    pygame = types.ModuleType("pygame")
    pygame.mixer = mixer
    monkeypatch.setitem(sys.modules, "pygame", pygame)
    monkeypatch.setitem(sys.modules, "pygame.mixer", mixer)
    monkeypatch.setitem(sys.modules, "edge_tts", types.ModuleType("edge_tts"))
    monkeypatch.delitem(sys.modules, "voice", raising=False)

    class FakeMic:
        def __enter__(self): return self
        def __exit__(self, *exc): return False

    monkeypatch.setattr(sr, "Microphone", FakeMic)
    monkeypatch.setattr(sr.Recognizer, "adjust_for_ambient_noise", lambda self, s, duration=1: None)
    import voice
    yield voice
    sys.modules.pop("voice", None)


def test_listen_timeout_returns_empty_string(voice_mod, monkeypatch):
    def timeout(self, source, timeout=None, phrase_time_limit=None):
        raise sr.WaitTimeoutError("listening timed out while waiting for phrase to start")
    monkeypatch.setattr(sr.Recognizer, "listen", timeout)
    assert voice_mod.listen() == ""


def test_listen_mic_open_failure_returns_empty_string(voice_mod, monkeypatch):
    class BrokenMic:
        def __enter__(self): raise OSError("No Default Input Device Available")
        def __exit__(self, *exc): return False
    monkeypatch.setattr(sr, "Microphone", BrokenMic)
    assert voice_mod.listen() == ""


def test_listen_returns_lowercased_text(voice_mod, monkeypatch):
    monkeypatch.setattr(sr.Recognizer, "listen", lambda self, s, timeout=None, phrase_time_limit=None: "audio")
    monkeypatch.setattr(sr.Recognizer, "recognize_google", lambda self, audio: "Open Spotify")
    assert voice_mod.listen() == "open spotify"


def test_stt_request_has_timeout(voice_mod, monkeypatch):
    seen = []
    monkeypatch.setattr(sr.Recognizer, "listen", lambda self, s, timeout=None, phrase_time_limit=None: "audio")
    monkeypatch.setattr(sr.Recognizer, "recognize_google",
                        lambda self, audio: seen.append(self.operation_timeout) or "hi")
    voice_mod.listen()
    assert seen == [10]


def test_no_audio_device_does_not_stop_import_or_speak(monkeypatch, capsys):
    def no_device():
        raise RuntimeError("No available audio device")
    mixer = types.ModuleType("pygame.mixer")
    mixer.init = no_device
    pygame = types.ModuleType("pygame")
    pygame.mixer = mixer
    monkeypatch.setitem(sys.modules, "pygame", pygame)
    monkeypatch.setitem(sys.modules, "pygame.mixer", mixer)
    monkeypatch.setitem(sys.modules, "edge_tts", types.ModuleType("edge_tts"))
    monkeypatch.delitem(sys.modules, "voice", raising=False)
    import voice                                   # used to raise here
    try:
        assert voice._MIXER_OK is False
        voice.speak("Nova online")                 # prints, doesn't crash
        out = capsys.readouterr().out
        assert "Audio output unavailable" in out and "Nova: Nova online" in out
    finally:
        sys.modules.pop("voice", None)
