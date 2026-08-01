# -*- coding: utf-8 -*-
"""
Dictado por voz local (offline) con Whisper.

DOS FORMAS DE GRABAR (modo walkie-talkie, por defecto):
  - MANTEN PULSADA  F9   mientras hablas, suelta al terminar. (tecla 1)
  - MANTEN PULSADO  ENTER mientras hablas, suelta al terminar. (tecla 2)
    -> Al soltar se transcribe y el texto se ESCRIBE en la ventana con foco.
    -> Un TOQUE CORTO de ENTER funciona como Enter normal.
    -> DOBLE TOQUE rapido de F9 tambien = ENTER.
  - Pulsa  F10  para salir.

Microfono:
  python list_mics.py
  python dictado.py --select-mic
  python dictado.py --mic 39 --hostapi "Windows WDM-KS"
  (o edita config.json)

Autor: Oscar Adan Martinez Duran Canela — skycode-ia.com
"""

import os
import sys
import time
import threading

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

import keyboard
from faster_whisper import WhisperModel

import mic_audio as mic

# --- Config ---
_cfg = mic.apply_mic_cli_flags(sys.argv)
MODEL_SIZE   = os.environ.get("DICTADO_MODEL", _cfg.get("model", "small"))
LANGUAGE     = os.environ.get("DICTADO_LANG", _cfg.get("lang", "es"))
DEVICE       = os.environ.get("DICTADO_DEVICE", _cfg.get("device", "cpu"))
COMPUTE_TYPE = os.environ.get("DICTADO_COMPUTE", _cfg.get("compute", "int8"))
KEY          = os.environ.get("DICTADO_KEY", _cfg.get("key", "f9")).lower()
KEY2         = os.environ.get("DICTADO_KEY2", _cfg.get("key2", "enter")).lower()
KEY_QUIT     = os.environ.get("DICTADO_QUIT", _cfg.get("key_quit", "f10")).lower()
MODE         = os.environ.get("DICTADO_MODE", _cfg.get("mode", "hold")).lower()
AUTO_ENTER   = os.environ.get("DICTADO_AUTOENTER", "0") == "1"
MIN_HOLD     = float(os.environ.get("DICTADO_MINHOLD", "0.35"))
DOUBLE_TAP   = float(os.environ.get("DICTADO_DBLTAP", "0.45"))

_busy = False
_press_t = 0.0
_last_tap_t = 0.0
_k2_down = False
_k2_press_t = 0.0
_allow_synth = False


def _transcribe_and_type(model, frames):
    if not frames:
        print("[..] No se capturo audio.", flush=True)
        return

    audio = mic.frames_to_audio_16k(frames)
    dur = len(audio) / float(mic.SAMPLE_RATE)
    if dur < 0.3:
        print("[..] Audio demasiado corto, ignorado.", flush=True)
        return

    print(f"[...] Transcribiendo {dur:.1f}s ...", flush=True)
    segments, _info = model.transcribe(
        audio, language=LANGUAGE, beam_size=5, vad_filter=True
    )
    text = "".join(seg.text for seg in segments).strip()

    if not text:
        print("[..] No se reconocio texto.", flush=True)
        return

    print(f"[OK] {text}", flush=True)
    time.sleep(0.15)
    keyboard.write(text, delay=0.005)
    if AUTO_ENTER:
        keyboard.send("enter")


def main():
    global _busy
    cfg = mic.load_config()

    print("=" * 60)
    print(" Dictado por voz local (Whisper)")
    print(" skycode-ia.com | Oscar Adan Martinez Duran Canela")
    print("=" * 60)
    print(f" Modelo: {MODEL_SIZE} | Idioma: {LANGUAGE} | Dispositivo: {DEVICE}")
    print(
        " Mic config: mode=%s index=%s name=%r hostapi=%s"
        % (
            cfg.get("mic", {}).get("mode"),
            cfg.get("mic", {}).get("device_index"),
            cfg.get("mic", {}).get("device_name"),
            cfg.get("mic", {}).get("hostapi"),
        )
    )
    print(" Cambiar mic : python list_mics.py  |  dictado.py --select-mic")
    key2_on = MODE != "toggle" and KEY2 not in ("", "off", "none")
    if MODE == "toggle":
        print(f" Grabar/parar : pulsa {KEY.upper()} (toggle)")
    else:
        print(f" Grabar       : MANTEN PULSADA {KEY.upper()} mientras hablas")
        if key2_on:
            print(f"                o MANTENER {KEY2.upper()} (toque corto = Enter)")
    print(f" Confirmar    : DOBLE TOQUE de {KEY.upper()}")
    print(f" Salir        : {KEY_QUIT.upper()}")
    print(" Cargando modelo (la 1a vez lo descarga)...")
    model = WhisperModel(MODEL_SIZE, device=DEVICE, compute_type=COMPUTE_TYPE)
    mic.open_stream(cfg, verbose=True)
    print(" Listo. Pon el foco donde quieras escribir y usa la tecla.\n", flush=True)

    def transcribe(frames):
        global _busy
        if _busy:
            return
        _busy = True
        try:
            _transcribe_and_type(model, frames)
        finally:
            _busy = False

    def transcribe_async(frames):
        threading.Thread(target=lambda: transcribe(frames), daemon=True).start()

    def send_enter():
        time.sleep(0.05)
        keyboard.send("enter")
        print("[ENTER] Confirmado (doble toque).", flush=True)

    if MODE == "toggle":
        _rec_flag = {"on": False}

        def toggle():
            if _busy:
                return
            if not _rec_flag["on"]:
                _rec_flag["on"] = True
                mic.start_recording()
                print("\n[REC] Grabando... (habla)", flush=True)
            else:
                _rec_flag["on"] = False
                frames = mic.stop_recording()
                transcribe(frames)

        keyboard.add_hotkey(KEY, toggle)
    else:
        def on_down(_e):
            global _press_t
            if not _busy and not mic.is_recording():
                _press_t = time.monotonic()
                if mic.start_recording():
                    print("\n[REC] Grabando... (habla)", flush=True)

        def on_up(_e):
            global _last_tap_t
            if not mic.is_recording():
                return
            frames = mic.stop_recording()
            if frames is None:
                return
            held = time.monotonic() - _press_t
            if held >= MIN_HOLD:
                _last_tap_t = 0.0
                transcribe_async(frames)
            else:
                now = time.monotonic()
                if _last_tap_t and (now - _last_tap_t) <= DOUBLE_TAP:
                    _last_tap_t = 0.0
                    send_enter()
                else:
                    _last_tap_t = now

        keyboard.on_press_key(KEY, on_down)
        keyboard.on_release_key(KEY, on_up)

        if key2_on:
            def resend_enter():
                global _allow_synth
                _allow_synth = True
                keyboard.press_and_release("enter")
                time.sleep(0.03)
                _allow_synth = False

            def key2_handler(e):
                global _k2_down, _k2_press_t
                if _allow_synth:
                    return True
                if e.event_type == keyboard.KEY_DOWN:
                    if not _k2_down:
                        _k2_down = True
                        _k2_press_t = time.monotonic()
                        if not _busy and not mic.is_recording():
                            if mic.start_recording():
                                print("\n[REC] Grabando... (habla)", flush=True)
                    return False
                else:
                    if not _k2_down:
                        return False
                    _k2_down = False
                    held = time.monotonic() - _k2_press_t
                    frames = mic.stop_recording()
                    if held >= MIN_HOLD and not _busy:
                        transcribe_async(frames)
                    else:
                        threading.Thread(target=resend_enter, daemon=True).start()
                    return False

            keyboard.hook_key(KEY2, key2_handler, suppress=True)

    keyboard.add_hotkey(KEY_QUIT, lambda: os._exit(0))
    try:
        keyboard.wait()
    finally:
        mic.close_stream()


if __name__ == "__main__":
    main()
