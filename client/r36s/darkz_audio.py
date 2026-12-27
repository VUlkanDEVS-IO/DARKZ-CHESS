from __future__ import annotations

import array
import ctypes
import os
import wave
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
SOUND_DIR = APP_DIR / "assets" / "sounds"
AUDIO_S16LSB = 0x8010
AUDIO_RATE = 22050
AUDIO_SAMPLES = 512
SDL_INIT_AUDIO = 0x00000010

EVENT_FILES = {
    "menu": "menu.wav",
    "move": "move.wav",
    "capture": "capture.wav",
    "check": "check.wav",
    "castle": "castle.wav",
    "win": "win.wav",
    "loss": "loss.wav",
}


class SDL_AudioSpec(ctypes.Structure):
    _fields_ = [
        ("freq", ctypes.c_int),
        ("format", ctypes.c_uint16),
        ("channels", ctypes.c_uint8),
        ("silence", ctypes.c_uint8),
        ("samples", ctypes.c_uint16),
        ("padding", ctypes.c_uint16),
        ("size", ctypes.c_uint32),
        ("callback", ctypes.c_void_p),
        ("userdata", ctypes.c_void_p),
    ]


def scale_pcm16(pcm, volume):
    """Scale signed 16-bit little-endian PCM without changing its length."""
    value = max(0, min(100, int(volume)))
    if value == 0:
        return bytes(len(pcm))
    if value == 100:
        return bytes(pcm)
    if len(pcm) % 2:
        raise ValueError("16-bit PCM must contain complete samples.")
    samples = array.array("h")
    samples.frombytes(bytes(pcm))
    for index, sample in enumerate(samples):
        samples[index] = max(-32768, min(32767, int(sample * value / 100.0)))
    if samples.itemsize > 1 and os.sys.byteorder != "little":
        samples.byteswap()
    return samples.tobytes()


class AudioFeedback:
    """Optional queued SDL2 audio; every failure degrades to silent operation."""

    def __init__(self, sdl=None, settings=None, sound_dir=None):
        self.sdl = sdl
        self.settings = settings if isinstance(settings, dict) else {}
        self.sound_dir = Path(sound_dir) if sound_dir else SOUND_DIR
        self.device = 0
        self.available = False
        self._audio_subsystem_initialized = False
        self._cache = {}
        self._last_played = {}
        self.volume = max(0, min(100, int(self.settings.get("sound_volume", 70))))
        self.muted = bool(self.settings.get("sound_muted", False))
        self.enabled = bool(self.settings.get("sound", True))
        if sdl is not None:
            self._open()

    def _open(self):
        try:
            self.sdl.SDL_InitSubSystem.argtypes = [ctypes.c_uint32]
            self.sdl.SDL_InitSubSystem.restype = ctypes.c_int
            self.sdl.SDL_QuitSubSystem.argtypes = [ctypes.c_uint32]
            if self.sdl.SDL_InitSubSystem(SDL_INIT_AUDIO) != 0:
                return
            self._audio_subsystem_initialized = True
            desired = SDL_AudioSpec()
            obtained = SDL_AudioSpec()
            desired.freq = AUDIO_RATE
            desired.format = AUDIO_S16LSB
            desired.channels = 1
            desired.samples = AUDIO_SAMPLES
            desired.callback = None
            desired.userdata = None
            self.sdl.SDL_OpenAudioDevice.argtypes = [
                ctypes.c_char_p, ctypes.c_int, ctypes.POINTER(SDL_AudioSpec),
                ctypes.POINTER(SDL_AudioSpec), ctypes.c_int
            ]
            self.sdl.SDL_OpenAudioDevice.restype = ctypes.c_uint32
            self.sdl.SDL_QueueAudio.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
            self.sdl.SDL_GetQueuedAudioSize.argtypes = [ctypes.c_uint32]
            self.sdl.SDL_GetQueuedAudioSize.restype = ctypes.c_uint32
            self.sdl.SDL_ClearQueuedAudio.argtypes = [ctypes.c_uint32]
            self.sdl.SDL_PauseAudioDevice.argtypes = [ctypes.c_uint32, ctypes.c_int]
            self.sdl.SDL_CloseAudioDevice.argtypes = [ctypes.c_uint32]
            self.device = int(self.sdl.SDL_OpenAudioDevice(None, 0, ctypes.byref(desired), ctypes.byref(obtained), 0))
            self.available = bool(self.device)
            if self.available:
                self.sdl.SDL_PauseAudioDevice(self.device, 0)
        except Exception:
            self.device = 0
            self.available = False
            if self._audio_subsystem_initialized:
                try:
                    self.sdl.SDL_QuitSubSystem(SDL_INIT_AUDIO)
                except Exception:
                    pass
                self._audio_subsystem_initialized = False

    def set_volume(self, value):
        try:
            self.volume = max(0, min(100, int(value)))
        except (TypeError, ValueError):
            self.volume = 0
        self.settings["sound_volume"] = self.volume

    def set_muted(self, value):
        self.muted = bool(value)
        self.settings["sound_muted"] = self.muted

    def set_enabled(self, value):
        self.enabled = bool(value)
        self.settings["sound"] = self.enabled

    def _load(self, event):
        if event in self._cache:
            return self._cache[event]
        name = EVENT_FILES.get(str(event))
        if not name:
            return b""
        path = self.sound_dir / name
        try:
            with wave.open(str(path), "rb") as stream:
                if stream.getnchannels() != 1 or stream.getsampwidth() != 2 or stream.getframerate() != AUDIO_RATE:
                    return b""
                pcm = stream.readframes(stream.getnframes())
        except (OSError, EOFError, wave.Error):
            pcm = b""
        self._cache[event] = pcm
        return pcm

    def play(self, event):
        if not self.enabled or self.muted or self.volume <= 0 or not self.available:
            return False
        name = str(event)
        pcm = self._load(name)
        if not pcm:
            return False
        if self.sdl.SDL_GetQueuedAudioSize(self.device) > AUDIO_RATE * 2:
            self.sdl.SDL_ClearQueuedAudio(self.device)
        scaled = scale_pcm16(pcm, self.volume)
        buffer = ctypes.create_string_buffer(scaled)
        try:
            return self.sdl.SDL_QueueAudio(self.device, buffer, len(scaled)) == 0
        except Exception:
            return False

    def close(self):
        if self.available and self.device:
            try:
                self.sdl.SDL_ClearQueuedAudio(self.device)
                self.sdl.SDL_CloseAudioDevice(self.device)
            except Exception:
                pass
        self.device = 0
        self.available = False
        if self._audio_subsystem_initialized:
            try:
                self.sdl.SDL_QuitSubSystem(SDL_INIT_AUDIO)
            except Exception:
                pass
            self._audio_subsystem_initialized = False
