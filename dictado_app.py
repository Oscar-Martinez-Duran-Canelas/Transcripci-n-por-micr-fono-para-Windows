# -*- coding: utf-8 -*-
"""
Dictado por voz + Imagen->Codigo (app de escritorio Tkinter)
============================================================
- DICTADO (Whisper local): manten F9, al soltar escribe en la ventana con foco.
  Doble toque F9 = Enter. Selector de microfono en la UI.
- IMAGEN -> CODIGO: pega captura o archivo; Ollama (qwen2.5vl) genera codigo.

Autor: Oscar Adan Martinez Duran Canela — skycode-ia.com
"""

import os
import io
import sys
import time
import base64
import threading
import queue

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

import keyboard
import requests
from PIL import Image, ImageGrab, ImageTk
from faster_whisper import WhisperModel

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import mic_audio as mic

_cfg = mic.apply_mic_cli_flags(sys.argv)

MODEL_SIZE   = os.environ.get("DICTADO_MODEL", _cfg.get("model", "small"))
LANGUAGE     = os.environ.get("DICTADO_LANG", _cfg.get("lang", "es"))
DEVICE       = os.environ.get("DICTADO_DEVICE", _cfg.get("device", "cpu"))
COMPUTE_TYPE = os.environ.get("DICTADO_COMPUTE", _cfg.get("compute", "int8"))
KEY          = os.environ.get("DICTADO_KEY", _cfg.get("key", "f9")).lower()
KEY_QUIT     = os.environ.get("DICTADO_QUIT", _cfg.get("key_quit", "f10")).lower()
MIN_HOLD     = float(os.environ.get("DICTADO_MINHOLD", "0.35"))
DOUBLE_TAP   = float(os.environ.get("DICTADO_DBLTAP", "0.45"))

OLLAMA_URL    = os.environ.get("VISION_URL", "http://localhost:11434/v1/chat/completions")
VISION_MODEL  = os.environ.get("VISION_MODEL", "qwen2.5vl:3b")
COLOR_BG = "#0f1115"; COLOR_FG = "#e8e8e8"; COLOR_ACCENT = "#FFCC00"; COLOR_BTN = "#1f6feb"

_busy = False
_press_t = 0.0
_last_tap_t = 0.0


class App:
    def __init__(self, root):
        self.root = root
        self.model = None
        self.ui_q = queue.Queue()
        self.cfg = mic.load_config()
        root.title("Dictado + Imagen->Codigo | skycode-ia.com")
        root.configure(bg=COLOR_BG)
        root.geometry("720x700")

        self._build_ui()
        threading.Thread(target=self._load_model, daemon=True).start()
        threading.Thread(target=self._init_audio, daemon=True).start()
        root.after(80, self._drain_ui_queue)

    def _build_ui(self):
        head = tk.Frame(self.root, bg=COLOR_BG)
        head.pack(fill="x", padx=14, pady=(12, 6))
        tk.Label(head, text="Dictado por voz", bg=COLOR_BG, fg=COLOR_ACCENT,
                 font=("Segoe UI", 16, "bold")).pack(side="left")
        self.status = tk.Label(head, text="Cargando modelo...", bg=COLOR_BG,
                               fg="#ffae57", font=("Segoe UI", 10))
        self.status.pack(side="right")

        tk.Label(
            self.root,
            text=f"Manten {KEY.upper()} y habla -> escribe en la ventana con foco.  "
                 f"Doble toque {KEY.upper()} = Enter.",
            bg=COLOR_BG, fg="#9aa0a6", font=("Segoe UI", 9),
        ).pack(anchor="w", padx=14)

        # --- Selector de microfono ---
        mic_fr = tk.Frame(self.root, bg=COLOR_BG)
        mic_fr.pack(fill="x", padx=14, pady=(8, 4))
        tk.Label(mic_fr, text="Microfono:", bg=COLOR_BG, fg=COLOR_FG,
                 font=("Segoe UI", 9, "bold")).pack(side="left")

        host_fr = tk.Frame(self.root, bg=COLOR_BG)
        host_fr.pack(fill="x", padx=14, pady=(0, 4))
        tk.Label(host_fr, text="Host API:", bg=COLOR_BG, fg=COLOR_FG,
                 font=("Segoe UI", 9)).pack(side="left")
        hosts = ["auto"] + mic.list_hostapis()
        self.host_var = tk.StringVar(value=self.cfg.get("mic", {}).get("hostapi") or "auto")
        self.host_cb = ttk.Combobox(host_fr, textvariable=self.host_var, values=hosts,
                                    state="readonly", width=36)
        self.host_cb.pack(side="left", padx=6)
        self.host_cb.bind("<<ComboboxSelected>>", lambda e: self._on_host_change())

        row_m = tk.Frame(self.root, bg=COLOR_BG)
        row_m.pack(fill="x", padx=14, pady=(0, 4))
        self.mic_var = tk.StringVar(value="(detectando...)")
        self.mic_cb = ttk.Combobox(row_m, textvariable=self.mic_var, state="readonly", width=62)
        self.mic_cb.pack(side="left", fill="x", expand=True)
        self._btn(row_m, "Aplicar", self.apply_mic).pack(side="left", padx=6)
        self._btn(row_m, "Auto", self.set_mic_auto).pack(side="left")
        self._btn(row_m, "Refrescar", self.refresh_mics).pack(side="left", padx=4)

        self.mic_lbl = tk.Label(self.root, text="Mic activo: —", bg=COLOR_BG, fg="#7ee787",
                                font=("Consolas", 9))
        self.mic_lbl.pack(anchor="w", padx=14)

        self.rec_lbl = tk.Label(self.root, text="* en reposo", bg=COLOR_BG, fg="#5c6370",
                                font=("Consolas", 11, "bold"))
        self.rec_lbl.pack(anchor="w", padx=14, pady=(4, 2))

        tk.Label(self.root, text="Ultima transcripcion:", bg=COLOR_BG, fg=COLOR_FG,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=14)
        self.txt = tk.Text(self.root, height=4, bg="#15181d", fg=COLOR_FG,
                           insertbackground=COLOR_FG, relief="flat", font=("Consolas", 10))
        self.txt.pack(fill="x", padx=14, pady=(2, 8))

        ttk.Separator(self.root).pack(fill="x", padx=14, pady=4)

        tk.Label(self.root, text="Imagen  ->  Codigo", bg=COLOR_BG, fg=COLOR_ACCENT,
                 font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=14, pady=(6, 2))

        row = tk.Frame(self.root, bg=COLOR_BG)
        row.pack(fill="x", padx=14)
        self._btn(row, "Pegar imagen (Ctrl+V)", self.paste_image).pack(side="left")
        self._btn(row, "Examinar archivo...", self.browse_image).pack(side="left", padx=6)
        self.preview = tk.Label(self.root, text="(sin imagen)", bg="#15181d", fg="#5c6370",
                                width=40, height=6)
        self.preview.pack(padx=14, pady=8)

        instr = tk.Frame(self.root, bg=COLOR_BG)
        instr.pack(fill="x", padx=14)
        tk.Label(instr, text="Instruccion:", bg=COLOR_BG, fg=COLOR_FG,
                 font=("Segoe UI", 9)).pack(side="left")
        self.instr_var = tk.StringVar(
            value="Convierte esta imagen en codigo limpio y completo. Devuelve SOLO el codigo."
        )
        tk.Entry(instr, textvariable=self.instr_var, bg="#15181d", fg=COLOR_FG,
                 insertbackground=COLOR_FG, relief="flat").pack(
            side="left", fill="x", expand=True, padx=6
        )

        row2 = tk.Frame(self.root, bg=COLOR_BG)
        row2.pack(fill="x", padx=14, pady=6)
        self.gen_btn = self._btn(row2, "Generar codigo", self.generate_code)
        self.gen_btn.pack(side="left")
        self._btn(row2, "Escribir en la terminal", self.write_code).pack(side="left", padx=6)

        self.code = tk.Text(self.root, height=8, bg="#15181d", fg="#b9f18d",
                            insertbackground=COLOR_FG, relief="flat", font=("Consolas", 10))
        self.code.pack(fill="both", expand=True, padx=14, pady=(2, 4))

        tk.Label(
            self.root,
            text="© Oscar Adan Martinez Duran Canela · skycode-ia.com",
            bg=COLOR_BG, fg="#5c6370", font=("Segoe UI", 8),
        ).pack(pady=(0, 8))

        self._image = None
        self._mic_items = []
        self.refresh_mics()

    def _btn(self, parent, text, cmd):
        return tk.Button(
            parent, text=text, command=cmd, bg=COLOR_BTN, fg="white",
            relief="flat", font=("Segoe UI", 9, "bold"), padx=10, pady=5,
            activebackground="#2a7fff", cursor="hand2",
        )

    def post(self, fn):
        self.ui_q.put(fn)

    def _drain_ui_queue(self):
        try:
            while True:
                self.ui_q.get_nowait()()
        except queue.Empty:
            pass
        self.root.after(80, self._drain_ui_queue)

    def refresh_mics(self):
        host = self.host_var.get() if hasattr(self, "host_var") else "auto"
        try:
            self._mic_items = mic.list_input_devices(host)
        except Exception:
            self._mic_items = []
        labels = ["[auto] Deteccion automatica"] + [d["label"] for d in self._mic_items]
        self.mic_cb["values"] = labels
        m = self.cfg.get("mic") or {}
        if (m.get("mode") or "auto") == "auto" and m.get("device_index") is None and not m.get("device_name"):
            self.mic_var.set(labels[0])
        else:
            idx = m.get("device_index")
            found = None
            if idx is not None:
                for lab in labels[1:]:
                    if lab.startswith("[%d]" % int(idx)):
                        found = lab
                        break
            self.mic_var.set(found or labels[0])

    def _on_host_change(self):
        self.refresh_mics()

    def set_mic_auto(self):
        self.cfg.setdefault("mic", {})["mode"] = "auto"
        self.cfg["mic"]["device_index"] = None
        self.cfg["mic"]["device_name"] = ""
        self.cfg["mic"]["hostapi"] = self.host_var.get() or "auto"
        mic.save_config(self.cfg)
        self.mic_var.set("[auto] Deteccion automatica")
        self._reopen_audio()

    def apply_mic(self):
        choice = self.mic_var.get() or ""
        self.cfg.setdefault("mic", {})
        self.cfg["mic"]["hostapi"] = self.host_var.get() or "auto"
        if choice.startswith("[auto]") or not choice:
            self.cfg["mic"]["mode"] = "auto"
            self.cfg["mic"]["device_index"] = None
            self.cfg["mic"]["device_name"] = ""
        else:
            # Parse "[39] Name..."
            try:
                idx = int(choice.split("]")[0].strip("["))
                self.cfg["mic"]["mode"] = "fixed"
                self.cfg["mic"]["device_index"] = idx
                self.cfg["mic"]["device_name"] = ""
            except Exception:
                self.cfg["mic"]["mode"] = "fixed"
                self.cfg["mic"]["device_index"] = None
                self.cfg["mic"]["device_name"] = choice
        mic.save_config(self.cfg)
        self._reopen_audio()

    def _reopen_audio(self):
        self.post(lambda: self.status.config(text="Reabriendo mic...", fg="#ffae57"))

        def work():
            try:
                info = mic.open_stream(self.cfg, verbose=False)
                self.post(lambda: (
                    self.mic_lbl.config(text="Mic activo: %s @ %d Hz" % (info["label"], info["rate"])),
                    self.status.config(text="Listo (offline)", fg="#7ee787"),
                ))
            except Exception as e:
                self.post(lambda: self.status.config(text=f"Error microfono: {e}", fg="#ff7b72"))

        threading.Thread(target=work, daemon=True).start()

    def _load_model(self):
        try:
            m = WhisperModel(MODEL_SIZE, device=DEVICE, compute_type=COMPUTE_TYPE)
            self.model = m
            self.post(lambda: self.status.config(text="Listo (offline)", fg="#7ee787"))
        except Exception as e:
            self.post(lambda: self.status.config(text=f"Error modelo: {e}", fg="#ff7b72"))

    def _init_audio(self):
        try:
            info = mic.open_stream(self.cfg, verbose=False)
            self.post(lambda: self.mic_lbl.config(
                text="Mic activo: %s @ %d Hz" % (info["label"], info["rate"])
            ))
            self._bind_keys()
        except Exception as e:
            self.post(lambda: self.status.config(text=f"Error microfono: {e}", fg="#ff7b72"))

    def _bind_keys(self):
        def on_down(_e):
            global _press_t
            if not _busy and self.model is not None and not mic.is_recording():
                _press_t = time.monotonic()
                if mic.start_recording():
                    self.post(lambda: self.rec_lbl.config(text="* GRABANDO...", fg="#ff5c5c"))

        def on_up(_e):
            global _last_tap_t
            if not mic.is_recording():
                return
            frames = mic.stop_recording()
            if frames is None:
                return
            self.post(lambda: self.rec_lbl.config(text="* en reposo", fg="#5c6370"))
            held = time.monotonic() - _press_t
            if held >= MIN_HOLD:
                _last_tap_t = 0.0
                threading.Thread(target=self._transcribe, args=(frames,), daemon=True).start()
            else:
                now = time.monotonic()
                if _last_tap_t and (now - _last_tap_t) <= DOUBLE_TAP:
                    _last_tap_t = 0.0
                    time.sleep(0.05)
                    keyboard.send("enter")
                else:
                    _last_tap_t = now

        keyboard.on_press_key(KEY, on_down)
        keyboard.on_release_key(KEY, on_up)
        keyboard.add_hotkey(KEY_QUIT, lambda: os._exit(0))

    def _transcribe(self, frames):
        global _busy
        if _busy or not frames or self.model is None:
            return
        _busy = True
        try:
            audio = mic.frames_to_audio_16k(frames)
            if len(audio) / float(mic.SAMPLE_RATE) < 0.3:
                return
            segs, _ = self.model.transcribe(
                audio, language=LANGUAGE, beam_size=5, vad_filter=True
            )
            text = "".join(s.text for s in segs).strip()
            if not text:
                return
            self.post(lambda: (self.txt.delete("1.0", "end"), self.txt.insert("1.0", text)))
            time.sleep(0.15)
            keyboard.write(text, delay=0.005)
        finally:
            _busy = False

    def _show_image(self, img):
        self._image = img.convert("RGB")
        thumb = self._image.copy()
        thumb.thumbnail((260, 150))
        self._tkimg = ImageTk.PhotoImage(thumb)
        self.preview.config(image=self._tkimg, text="", width=260, height=150)

    def paste_image(self):
        try:
            img = ImageGrab.grabclipboard()
            if isinstance(img, Image.Image):
                self._show_image(img)
            elif isinstance(img, list) and img:
                self._show_image(Image.open(img[0]))
            else:
                messagebox.showinfo(
                    "Pegar",
                    "No hay imagen en el portapapeles. Usa Win+Shift+S para capturar.",
                )
        except Exception as e:
            messagebox.showerror("Pegar", str(e))

    def browse_image(self):
        path = filedialog.askopenfilename(
            filetypes=[("Imagenes", "*.png;*.jpg;*.jpeg;*.bmp;*.webp")]
        )
        if path:
            self._show_image(Image.open(path))

    def generate_code(self):
        if self._image is None:
            messagebox.showinfo("Imagen", "Pega o carga una imagen primero.")
            return
        self.gen_btn.config(state="disabled")
        self.status.config(text="Generando codigo...", fg="#ffae57")
        instr = self.instr_var.get()

        def work():
            try:
                buf = io.BytesIO()
                self._image.save(buf, format="PNG")
                b64 = base64.b64encode(buf.getvalue()).decode("ascii")
                payload = {
                    "model": VISION_MODEL,
                    "messages": [{
                        "role": "user",
                        "content": [
                            {"type": "text", "text": instr},
                            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                        ],
                    }],
                    "stream": False,
                    "temperature": 0.2,
                }
                r = requests.post(OLLAMA_URL, json=payload, timeout=180)
                r.raise_for_status()
                text = r.json()["choices"][0]["message"]["content"]
                self.post(lambda: (
                    self.code.delete("1.0", "end"),
                    self.code.insert("1.0", text),
                    self.status.config(text="Codigo listo", fg="#7ee787"),
                    self.gen_btn.config(state="normal"),
                ))
            except Exception as e:
                self.post(lambda: (
                    messagebox.showerror("Vision", str(e)),
                    self.status.config(text="Error vision", fg="#ff7b72"),
                    self.gen_btn.config(state="normal"),
                ))

        threading.Thread(target=work, daemon=True).start()

    def write_code(self):
        text = self.code.get("1.0", "end").strip()
        if not text:
            return
        time.sleep(0.2)
        keyboard.write(text, delay=0.003)


def main():
    root = tk.Tk()
    App(root)
    try:
        root.mainloop()
    finally:
        mic.close_stream()


if __name__ == "__main__":
    main()
