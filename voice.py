# voice.py
import asyncio
import os
import tempfile
import speech_recognition as sr
import edge_tts
import pygame
import pygame.mixer

VOICE = "en-US-AriaNeural"

def _init_mixer() -> bool:
    try:
        pygame.mixer.init()
        return True
    except Exception as e:
        print(f"[voice] Audio output unavailable ({e}); NOVA's replies will only be printed.")
        return False


# No speakers/headphones must not stop NOVA from starting.
_MIXER_OK = _init_mixer()
_tmp_file = os.path.join(tempfile.gettempdir(), "nova_tts.mp3")


async def _generate(text: str):
    await edge_tts.Communicate(text, VOICE).save(_tmp_file)


def speak(text: str):
    global _MIXER_OK
    print("Nova:", text)
    if not _MIXER_OK:
        _MIXER_OK = _init_mixer()      # e.g. headphones plugged in since startup
        if not _MIXER_OK:
            return
    try:
        asyncio.run(_generate(text))
        pygame.mixer.music.load(_tmp_file)
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            pygame.time.Clock().tick(10)
        pygame.mixer.music.unload()
    except Exception as e:
        print("TTS ERROR:", e)


def listen() -> str:
    r = sr.Recognizer()
    r.pause_threshold       = 1.5
    r.non_speaking_duration = 0.6
    r.operation_timeout     = 10   # a stalled Google STT request must not hang the loop

    try:
        # Inside the try so a silent mic (WaitTimeoutError) returns "" instead
        # of escaping and killing the caller (e.g. ask_confirm in main.py).
        with sr.Microphone() as source:
            print("Listening...")
            r.adjust_for_ambient_noise(source, duration=0.5)
            audio = r.listen(source, timeout=10, phrase_time_limit=20)

        text = r.recognize_google(audio)
        print("You:", text)
        return text.lower()
    except sr.WaitTimeoutError:
        print("No speech detected")
        return ""
    except sr.UnknownValueError:
        print("Could not understand audio")
        return ""
    except Exception as e:
        print(f"[voice] Error: {e}")
        return ""
