"""
Wake Word Service for HUNNY (ULTRON AI Engine)
==========================================
A lightweight background listener that waits for the phrase "wake up ultron"
and automatically launches ULTRON (main.py) if it is not already running.

Usage:
    python wake_service.py
    
Add to Windows Startup for always-on wake word detection:
    1. Press Win+R, type "shell:startup"
    2. Create a shortcut to: pythonw.exe "C:\\path\\to\\wake_service.py"
"""

import os
import sys
import time
import subprocess
import threading
from pathlib import Path

import psutil

# â”€â”€ Configuration â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
WAKE_PHRASES = [
    "wake up ultron",
    "ultron wake up",
    "hey ultron",
    "ultron",
    "wake up",
    "wakey wakey",
    "weak up ultron",
    "weak up",
]

# How many seconds of audio to capture per recognition attempt
LISTEN_TIMEOUT  = 3
PHRASE_TIMEOUT   = 5
CHECK_INTERVAL   = 1.0     # seconds between listen cycles
COOLDOWN_AFTER_LAUNCH = 15  # seconds to wait after launching before listening again

BASE_DIR = Path(__file__).resolve().parent
MAIN_SCRIPT = BASE_DIR / "main.py"

# â”€â”€ Helpers â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _is_ultron_running() -> bool:
    """Check if main.py is already running via socket probe to port 39152."""
    import socket
    try:
        with socket.create_connection(("127.0.0.1", 39152), timeout=0.1):
            return True
    except (socket.timeout, ConnectionRefusedError, OSError):
        return False


def _launch_ultron() -> bool:
    """Launch ULTRON main.py in a new detached process."""
    python = sys.executable
    # On Windows, use pythonw.exe to avoid console window
    pythonw = Path(python).parent / "pythonw.exe"
    if pythonw.exists():
        exe = str(pythonw)
    else:
        exe = python

    try:
        if sys.platform == "win32":
            # DETACHED_PROCESS = 0x00000008
            # CREATE_NEW_PROCESS_GROUP = 0x00000200
            subprocess.Popen(
                [exe, str(MAIN_SCRIPT), "--wake-word"],
                cwd=str(BASE_DIR),
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
                close_fds=True,
            )
        else:
            subprocess.Popen(
                [exe, str(MAIN_SCRIPT), "--wake-word"],
                cwd=str(BASE_DIR),
                start_new_session=True,
                close_fds=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        return True
    except Exception as e:
        print(f"[WakeService] âŒ Failed to launch ULTRON: {e}")
        return False


def _log(msg: str):
    ts = time.strftime("%H:%M:%S")
    print(f"[WakeService {ts}] {msg}")


# â”€â”€ Main Listener Loop â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def main():
    """
    Continuously listens for the wake phrase using SpeechRecognition
    with the Google Web Speech API (free, no key required).
    Falls back to offline Vosk if available.
    """
    try:
        import speech_recognition as sr
    except ImportError:
        print("=" * 60)
        print("  SpeechRecognition is required for the wake service.")
        print("  Install it with:  pip install SpeechRecognition PyAudio")
        print("=" * 60)
        sys.exit(1)

    recognizer = sr.Recognizer()
    recognizer.energy_threshold = 300       # sensitivity (lower = more sensitive)
    recognizer.dynamic_energy_threshold = True
    recognizer.pause_threshold = 0.8

    # Try to find a microphone
    try:
        mic = sr.Microphone()
    except Exception as e:
        print(f"[WakeService] âŒ No microphone found: {e}")
        print("[WakeService] Make sure PyAudio is installed: pip install PyAudio")
        sys.exit(1)

    _log("ðŸŽ™ï¸  Wake word service started")
    _log(f"ðŸ“‚ JARVIS script: {MAIN_SCRIPT}")
    _log(f"ðŸ”‘ Wake phrases: {', '.join(WAKE_PHRASES)}")
    _log("ðŸ‘‚ Listening...")

    # Initial calibration for ambient noise
    with mic as source:
        _log("ðŸ”§ Calibrating for ambient noise (2 seconds)...")
        recognizer.adjust_for_ambient_noise(source, duration=2)
        _log("âœ… Calibration complete. Listening for wake word...")

    while True:
        try:
            with mic as source:
                try:
                    audio = recognizer.listen(
                        source,
                        timeout=LISTEN_TIMEOUT,
                        phrase_time_limit=PHRASE_TIMEOUT,
                    )
                except sr.WaitTimeoutError:
                    # No speech detected in this window â€” loop again
                    continue

            # Optional VAD pre-filter
            try:
                import audioop
                rms = audioop.rms(audio.frame_data, audio.sample_width)
                if rms < recognizer.energy_threshold:
                    continue
            except Exception:
                pass

            # Try to recognize speech
            text = ""
            try:
                # Google Web Speech API (free, no API key)
                text = recognizer.recognize_google(audio, language="es-UY")
            except sr.UnknownValueError:
                # Could not understand audio
                continue
            except sr.RequestError:
                # API error â€” try offline Vosk if available
                try:
                    text = recognizer.recognize_vosk(audio)
                except Exception:
                    _log("âš ï¸  Speech API unavailable and no offline fallback")
                    time.sleep(5)
                    continue

            if not text:
                continue

            text_lower = text.lower().strip()
            _log(f"ðŸ—£ï¸  Heard: \"{text_lower}\"")

            # Check if any wake phrase is in the recognized text
            wake_detected = any(phrase in text_lower for phrase in WAKE_PHRASES)

            if wake_detected:
                _log("ðŸš€ Wake word detected!")

                if _is_ultron_running():
                    _log("âœ… ULTRON is already running â€” no action needed.")
                else:
                    _log("ðŸ”„ ULTRON is not running â€” launching now...")
                    success = _launch_ultron()
                    if success:
                        _log("âœ… ULTRON launched successfully!")
                        _log(f"â³ Cooling down for {COOLDOWN_AFTER_LAUNCH}s...")
                        time.sleep(COOLDOWN_AFTER_LAUNCH)
                    else:
                        _log("âŒ Failed to launch ULTRON.")

        except KeyboardInterrupt:
            _log("ðŸ›‘ Wake service stopped by user.")
            break
        except Exception as e:
            _log(f"âš ï¸  Error: {e}")
            time.sleep(2)


if __name__ == "__main__":
    main()

