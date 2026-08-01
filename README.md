# Transcripción por micrófono para Windows

[![GitHub](https://img.shields.io/badge/GitHub-Oscar--Martinez--Duran--Canelas-181717?logo=github)](https://github.com/Oscar-Martinez-Duran-Canelas/Transcripci-n-por-micr-fono-para-Windows)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![skycode-ia](https://img.shields.io/badge/skycode--ia.com-black)](https://skycode-ia.com)

**Dictado push-to-talk offline** en Windows: mantienes una tecla, hablas, y el texto se escribe solo en la ventana con foco.

Motor: [faster-whisper](https://github.com/SYSTRAN/faster-whisper) en tu PC (no envía el audio a la nube; solo la primera vez puede descargar el modelo).

**Repositorio:**  
https://github.com/Oscar-Martinez-Duran-Canelas/Transcripci-n-por-micr-fono-para-Windows

---

## Autor / propietario

**Oscar Adan Martínez Duran Canela**  
**[skycode-ia.com](https://skycode-ia.com)**

Todo este sistema pertenece a su creador. Ver [`AUTHORS.md`](AUTHORS.md) y [`LICENSE`](LICENSE) (MIT).

---

## Qué hace

1. Mantienes **F9** (o **ENTER**) y hablas al micrófono.
2. Al soltar, Whisper transcribe en local.
3. El texto se **escribe automáticamente** donde tengas el foco (Word, chat, terminal, etc.).

No hace falta copiar y pegar.

---

## Características

| Función | Descripción |
|--------|-------------|
| Dictado PTT | Mantener **F9** / **ENTER** → soltar = transcribir y escribir |
| Offline | Whisper local; acentos y `ñ` en español |
| Selector de mic | Lista mics de Windows; filtra por **Host API** (WDM-KS, WASAPI, MME…) |
| Config persistente | `config.json` (local; plantilla `config.example.json`) |
| App GUI | Ventana Tkinter + selector de mic + opcional imagen→código (Ollama) |
| Robusto en Windows | Si MME falla, prueba WDM-KS y re-muestrea a 16 kHz |

---

## Requisitos

- **Windows 10/11**
- **Python 3.10+** (probado con 3.12)
- Micrófono permitido en: *Configuración → Privacidad → Micrófono → Permitir apps de escritorio*
- Primera ejecución: descarga del modelo (internet una vez)

---

## Instalación rápida

```powershell
git clone https://github.com/Oscar-Martinez-Duran-Canelas/Transcripci-n-por-micr-fono-para-Windows.git
cd Transcripci-n-por-micr-fono-para-Windows
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy config.example.json config.json
```

O, tras clonar, ejecuta **`Instalar.bat`**.

---

## Uso

### 1) Elegir micrófono (recomendado la 1.ª vez)

```powershell
.\Elegir-Microfono.bat
# o
.\venv\Scripts\python.exe list_mics.py
```

También:

```powershell
.\venv\Scripts\python.exe dictado.py --select-mic
.\venv\Scripts\python.exe dictado.py --list-mics
.\venv\Scripts\python.exe dictado.py --mic 39 --hostapi "Windows WDM-KS"
```

En la app gráfica: combos **Host API** + **Micrófono** → **Aplicar**.

### 2) Dictado en terminal

```powershell
.\Dictado.bat
```

1. Pon el foco donde quieras escribir.  
2. **Mantén F9**, habla, **suelta**.  
3. Doble toque rápido de **F9** = Enter.  
4. **F10** = salir.

### 3) App con interfaz

```powershell
.\Dictado-App.bat
```

---

## Teclas por defecto

| Acción | Tecla |
|--------|-------|
| Grabar (mantener) | `F9` |
| Grabar alternativo | `ENTER` (mantener; toque corto = Enter real) |
| Confirmar | Doble toque `F9` |
| Salir | `F10` |

Variables: `DICTADO_KEY`, `DICTADO_KEY2`, `DICTADO_QUIT`, o campos en `config.json`.

---

## Configuración del micrófono

Plantilla: [`config.example.json`](config.example.json)

```json
{
  "mic": {
    "mode": "auto",
    "device_index": null,
    "device_name": "",
    "hostapi": "auto"
  },
  "model": "small",
  "lang": "es"
}
```

| Campo | Valores | Significado |
|-------|---------|-------------|
| `mic.mode` | `auto` / `fixed` | Auto prueba dispositivos; fixed usa índice o nombre |
| `mic.device_index` | `null` o número | Índice PortAudio (`list_mics.py`) |
| `mic.device_name` | texto | Subcadena del nombre del mic |
| `mic.hostapi` | `auto`, `Windows WDM-KS`, `Windows WASAPI`, `MME`… | Backend de audio de Windows |
| `model` | `tiny` / `base` / `small` / `medium` | Tamaño Whisper |
| `lang` | `es`, `en`, … | Idioma |

### Variables de entorno (prioridad sobre config)

| Variable | Ejemplo |
|----------|---------|
| `DICTADO_MIC` | `39` o `PD100X` |
| `DICTADO_HOSTAPI` | `Windows WDM-KS` |
| `DICTADO_MODEL` | `small` |
| `DICTADO_LANG` | `es` |
| `DICTADO_DEVICE` | `cpu` o `cuda` |
| `DICTADO_MODE` | `hold` o `toggle` |

---

## Estructura del proyecto

```
├── README.md
├── AUTHORS.md
├── LICENSE
├── requirements.txt
├── config.example.json
├── mic_audio.py           # captura + lista mics + config
├── list_mics.py           # menú CLI de micrófono
├── dictado.py             # dictado PTT (terminal)
├── dictado_app.py         # GUI + selector de mic
├── servidor.py            # opcional: chat web / móvil
├── Instalar.bat
├── Dictado.bat
├── Dictado-App.bat
├── Elegir-Microfono.bat
└── docs/
    └── MANUAL.md          # manual detallado
```

---

## Solución de problemas

| Síntoma | Qué hacer |
|---------|-----------|
| `PortAudioError` / MME error | `list_mics.py` → elige **Windows WDM-KS** o un mic USB concreto |
| No graba / silencio | Privacidad Windows → Micrófono; cierra Zoom/Teams/OBS |
| Primera vez lenta | Descarga del modelo; luego queda en caché |
| Teclas no responden | Prueba la terminal como administrador |

Más detalle: [`docs/MANUAL.md`](docs/MANUAL.md)

---

## Licencia

MIT © **Oscar Adan Martínez Duran Canela** — [skycode-ia.com](https://skycode-ia.com)

```
https://github.com/Oscar-Martinez-Duran-Canelas/Transcripci-n-por-micr-fono-para-Windows
```
