# -*- coding: utf-8 -*-
"""
Captura de microfono robusta (Windows + multi-host PortAudio).

- Lista mics por host (WDM-KS, WASAPI, MME, DirectSound, ...)
- Preferencia auto o fija (indice / nombre / host)
- Config persistente en config.json
- Re-muestreo a 16 kHz para Whisper

Autor: Oscar Adan Martinez Duran Canela — skycode-ia.com
"""

from __future__ import annotations

import json
import os
import time
import threading
from pathlib import Path
from typing import Any, Callable, Optional

import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16000  # Whisper
ROOT = Path(__file__).resolve().parent
CONFIG_PATH = Path(os.environ.get("DICTADO_CONFIG", str(ROOT / "config.json")))

# Estado de grabacion compartido
_frames: list = []
_recording = False
_lock = threading.Lock()
_stream = None
_stream_rate = SAMPLE_RATE
_stream_info: dict = {}


def default_config() -> dict:
    return {
        "mic": {
            "mode": "auto",          # auto | fixed
            "device_index": None,    # int PortAudio o null
            "device_name": "",       # substring del nombre
            "hostapi": "auto",      # auto | WDM-KS | WASAPI | MME | DirectSound | ...
        },
        "model": os.environ.get("DICTADO_MODEL", "small"),
        "lang": os.environ.get("DICTADO_LANG", "es"),
        "device": os.environ.get("DICTADO_DEVICE", "cpu"),
        "compute": os.environ.get("DICTADO_COMPUTE", "int8"),
        "key": os.environ.get("DICTADO_KEY", "f9"),
        "key2": os.environ.get("DICTADO_KEY2", "enter"),
        "key_quit": os.environ.get("DICTADO_QUIT", "f10"),
        "mode": os.environ.get("DICTADO_MODE", "hold"),
    }


def load_config() -> dict:
    cfg = default_config()
    if CONFIG_PATH.is_file():
        try:
            raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg.update({k: v for k, v in raw.items() if k != "mic"})
                if isinstance(raw.get("mic"), dict):
                    cfg["mic"].update(raw["mic"])
        except Exception:
            pass
    # Env pisa config (prioridad operativa)
    env_mic = os.environ.get("DICTADO_MIC", "").strip()
    if env_mic:
        cfg["mic"]["mode"] = "fixed"
        if env_mic.isdigit():
            cfg["mic"]["device_index"] = int(env_mic)
            cfg["mic"]["device_name"] = ""
        else:
            cfg["mic"]["device_index"] = None
            cfg["mic"]["device_name"] = env_mic
    env_host = os.environ.get("DICTADO_HOSTAPI", "").strip()
    if env_host:
        cfg["mic"]["hostapi"] = env_host
    return cfg


def save_config(cfg: dict) -> None:
    out = {
        "mic": cfg.get("mic", default_config()["mic"]),
        "model": cfg.get("model", "small"),
        "lang": cfg.get("lang", "es"),
        "device": cfg.get("device", "cpu"),
        "compute": cfg.get("compute", "int8"),
        "key": cfg.get("key", "f9"),
        "key2": cfg.get("key2", "enter"),
        "key_quit": cfg.get("key_quit", "f10"),
        "mode": cfg.get("mode", "hold"),
    }
    CONFIG_PATH.write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def resample(audio: np.ndarray, orig_sr: int, target_sr: int = SAMPLE_RATE) -> np.ndarray:
    if orig_sr == target_sr or len(audio) == 0:
        return audio.astype(np.float32, copy=False)
    n = max(1, int(round(len(audio) * float(target_sr) / float(orig_sr))))
    x_old = np.linspace(0.0, 1.0, num=len(audio), endpoint=False)
    x_new = np.linspace(0.0, 1.0, num=n, endpoint=False)
    return np.interp(x_new, x_old, audio.astype(np.float32)).astype(np.float32)


def _hostapi_priority(name: str) -> int:
    n = (name or "").lower()
    if "wdm-ks" in n or "wdm" in n:
        return 0
    if "wasapi" in n:
        return 1
    if "directsound" in n:
        return 2
    if "mme" in n:
        return 3
    return 4


def _name_priority(name: str) -> int:
    n = (name or "").lower()
    if any(x in n for x in ("mezcla", "stereo mix", "what u hear", "loopback", "cable")):
        return 9
    if "hands-free" in n or "bthhfenum" in n:
        return 8
    if "pd100" in n or "podcast" in n:
        return 0
    if "usb" in n:
        return 1
    if "mic" in n or "micrófono" in n or "microfono" in n:
        return 2
    return 5


def list_input_devices(hostapi_filter: str = "auto") -> list[dict]:
    """Devuelve lista de mics detectados (dicts legibles)."""
    devices = sd.query_devices()
    hostapis = sd.query_hostapis()
    filt = (hostapi_filter or "auto").strip().lower()
    out = []
    for i, d in enumerate(devices):
        if d["max_input_channels"] < 1:
            continue
        ha = hostapis[d["hostapi"]]["name"]
        if filt not in ("", "auto", "*"):
            if filt not in ha.lower() and filt not in ha.lower().replace("windows ", ""):
                continue
        item = {
            "index": i,
            "name": d["name"],
            "hostapi": ha,
            "channels": int(d["max_input_channels"]),
            "default_samplerate": int(d["default_samplerate"] or 44100),
            "label": "[%d] %s  (%s, %d Hz)" % (
                i, d["name"], ha, int(d["default_samplerate"] or 44100)
            ),
        }
        out.append(item)
    out.sort(key=lambda x: (_hostapi_priority(x["hostapi"]), _name_priority(x["name"]), x["index"]))
    return out


def list_hostapis() -> list[str]:
    names = []
    for h in sd.query_hostapis():
        n = h.get("name") or ""
        if n and n not in names:
            names.append(n)
    return names


def _candidates(cfg: dict) -> list[tuple]:
    """(index, rate, channels, label, name, ha_prio, name_prio)"""
    mic = cfg.get("mic") or {}
    host_filt = (mic.get("hostapi") or "auto").strip()
    devices = list_input_devices(host_filt if host_filt.lower() != "auto" else "auto")
    items = []
    for d in devices:
        ch = 1 if d["channels"] >= 1 else d["channels"]
        items.append((
            d["index"],
            d["default_samplerate"],
            ch,
            d["label"],
            d["name"],
            _hostapi_priority(d["hostapi"]),
            _name_priority(d["name"]),
        ))

    mode = (mic.get("mode") or "auto").lower()
    idx = mic.get("device_index")
    name = (mic.get("device_name") or "").strip()

    if mode == "fixed" or idx is not None or name:
        if idx is not None:
            try:
                idx_i = int(idx)
            except (TypeError, ValueError):
                idx_i = None
            if idx_i is not None:
                items = [x for x in items if x[0] == idx_i] + [x for x in items if x[0] != idx_i]
                return items
        if name:
            pl = name.lower()
            items.sort(key=lambda x: (0 if pl in x[4].lower() else 1, x[5], x[6], x[0]))
            return items

    items.sort(key=lambda x: (x[5], x[6], x[0]))
    return items


def _make_callback(store_when: Callable[[], bool]):
    def cb(indata, frames, time_info, status):
        if store_when():
            with _lock:
                if indata.ndim > 1 and indata.shape[1] > 1:
                    mono = indata.mean(axis=1, keepdims=True)
                else:
                    mono = indata
                _frames.append(mono.copy())
    return cb


def _try_open_device(dev: int, rate: int, ch: int, record_cb: Callable) -> sd.InputStream:
    got = {"n": 0}

    def probe_cb(indata, frames, time_info, status):
        got["n"] += 1

    stream = sd.InputStream(
        device=dev, samplerate=rate, channels=ch, dtype="float32",
        callback=probe_cb, blocksize=512,
    )
    stream.start()
    deadline = time.monotonic() + 0.45
    while time.monotonic() < deadline and got["n"] < 1:
        time.sleep(0.02)
    stream.stop()
    stream.close()
    if got["n"] < 1:
        raise RuntimeError("sin callbacks de audio")

    stream = sd.InputStream(
        device=dev, samplerate=rate, channels=ch, dtype="float32",
        callback=record_cb, blocksize=512,
    )
    stream.start()
    return stream


def open_stream(cfg: Optional[dict] = None, verbose: bool = True) -> dict:
    """Abre stream persistente. Devuelve info del mic usado."""
    global _stream, _stream_rate, _stream_info
    close_stream()
    cfg = cfg or load_config()
    candidates = _candidates(cfg)
    if not candidates:
        raise RuntimeError(
            "No hay dispositivos de entrada. Revisa el microfono en Windows "
            "o ejecuta: python list_mics.py"
        )

    record_cb = _make_callback(lambda: _recording)
    errors = []
    for dev, rate, ch, label, _name, _ha, _np in candidates:
        for try_rate in (rate, 48000, 44100, 16000):
            try:
                stream = _try_open_device(dev, try_rate, ch, record_cb)
                _stream = stream
                _stream_rate = try_rate
                _stream_info = {
                    "index": dev,
                    "label": label,
                    "rate": try_rate,
                    "channels": ch,
                }
                if verbose:
                    print(" Microfono: %s @ %d Hz" % (label, try_rate), flush=True)
                return dict(_stream_info)
            except Exception as e:
                errors.append("[%d] %s @%d: %s" % (dev, label, try_rate, e))
                continue

    raise RuntimeError(
        "No se pudo abrir ningun microfono.\n"
        "  - Windows > Privacidad > Microfono (permitir apps de escritorio)\n"
        "  - Cierra Zoom/Teams/OBS si usan el mic en exclusiva\n"
        "  - Elige mic: python list_mics.py   o set DICTADO_MIC=<indice>\n"
        "Errores:\n  - " + "\n  - ".join(errors[:8])
    )


def close_stream() -> None:
    global _stream
    if _stream is not None:
        try:
            _stream.stop()
        except Exception:
            pass
        try:
            _stream.close()
        except Exception:
            pass
        _stream = None


def stream_rate() -> int:
    return _stream_rate


def stream_info() -> dict:
    return dict(_stream_info)


def is_recording() -> bool:
    with _lock:
        return _recording


def start_recording() -> bool:
    """Inicia grabacion. True si acaba de empezar; False si ya grababa."""
    global _recording, _frames
    with _lock:
        if _recording:
            return False
        _frames = []
        _recording = True
        return True


def stop_recording() -> Optional[list]:
    global _recording
    with _lock:
        if not _recording:
            return None
        _recording = False
        return list(_frames)


def frames_to_audio_16k(frames: list) -> np.ndarray:
    if not frames:
        return np.zeros(0, dtype=np.float32)
    audio = np.concatenate(frames, axis=0).flatten().astype(np.float32)
    if _stream_rate != SAMPLE_RATE:
        audio = resample(audio, _stream_rate, SAMPLE_RATE)
    return audio


def print_mic_table(hostapi_filter: str = "auto") -> list[dict]:
    print("")
    print(" Host APIs disponibles:", ", ".join(list_hostapis()) or "(ninguno)")
    print(" Filtro host:", hostapi_filter)
    print("-" * 72)
    devs = list_input_devices(hostapi_filter)
    if not devs:
        print(" (sin microfonos con ese filtro)")
        return []
    for d in devs:
        print("  " + d["label"])
    print("-" * 72)
    return devs


def interactive_select_mic(save: bool = True) -> dict:
    """Menu CLI para elegir microfono y host. Actualiza config.json."""
    cfg = load_config()
    mic = cfg.setdefault("mic", default_config()["mic"])

    print("=" * 60)
    print(" Selector de microfono — Dictado Whisper")
    print(" skycode-ia.com | Oscar Adan Martinez Duran Canela")
    print("=" * 60)
    print(" Config actual: mode=%s index=%s name=%r hostapi=%s" % (
        mic.get("mode"), mic.get("device_index"), mic.get("device_name"), mic.get("hostapi"),
    ))
    print("")
    print(" Host API (Enter = auto / dejar actual):")
    hosts = list_hostapis()
    for i, h in enumerate(hosts):
        print("   H%d) %s" % (i, h))
    print("   A) auto (recomendado: prueba WDM-KS primero en Windows)")
    choice_h = input(" Elige host [A/0..]: ").strip().lower()
    if choice_h in ("a", ""):
        if choice_h == "a":
            mic["hostapi"] = "auto"
    elif choice_h.isdigit() and 0 <= int(choice_h) < len(hosts):
        mic["hostapi"] = hosts[int(choice_h)]
    elif choice_h:
        mic["hostapi"] = choice_h

    print_mic_table(mic.get("hostapi") or "auto")
    print(" Opciones:")
    print("   numero  = fijar ese indice de dispositivo")
    print("   auto    = deteccion automatica (recomendado)")
    print("   nombre  = texto a buscar en el nombre del mic")
    print("   q       = cancelar sin guardar")
    choice = input(" Elige mic: ").strip()
    if choice.lower() in ("q", "quit", "salir"):
        print(" Cancelado.")
        return cfg
    if choice.lower() in ("", "auto", "a"):
        mic["mode"] = "auto"
        mic["device_index"] = None
        mic["device_name"] = ""
        print(" Modo: auto")
    elif choice.isdigit():
        mic["mode"] = "fixed"
        mic["device_index"] = int(choice)
        mic["device_name"] = ""
        print(" Mic fijo: indice %s" % choice)
    else:
        mic["mode"] = "fixed"
        mic["device_index"] = None
        mic["device_name"] = choice
        print(" Mic fijo por nombre: %r" % choice)

    cfg["mic"] = mic
    if save:
        save_config(cfg)
        print(" Guardado en %s" % CONFIG_PATH)
    return cfg


def apply_mic_cli_flags(argv: list[str]) -> dict:
    """
    Flags:
      --list-mics
      --select-mic
      --mic INDEX|nombre
      --hostapi NAME|auto
    """
    cfg = load_config()
    if "--list-mics" in argv:
        print_mic_table(cfg.get("mic", {}).get("hostapi") or "auto")
        raise SystemExit(0)
    if "--select-mic" in argv:
        interactive_select_mic(save=True)
        raise SystemExit(0)
    if "--mic" in argv:
        i = argv.index("--mic")
        if i + 1 < len(argv):
            val = argv[i + 1]
            mic = cfg.setdefault("mic", default_config()["mic"])
            mic["mode"] = "fixed"
            if val.isdigit():
                mic["device_index"] = int(val)
                mic["device_name"] = ""
            else:
                mic["device_index"] = None
                mic["device_name"] = val
            save_config(cfg)
    if "--hostapi" in argv:
        i = argv.index("--hostapi")
        if i + 1 < len(argv):
            mic = cfg.setdefault("mic", default_config()["mic"])
            mic["hostapi"] = argv[i + 1]
            save_config(cfg)
    return cfg
