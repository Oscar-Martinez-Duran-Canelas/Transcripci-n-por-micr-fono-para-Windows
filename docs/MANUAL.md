# Manual de uso — Dictado Whisper local

**Autor:** Oscar Adan Martínez Duran Canela  
**Web:** [skycode-ia.com](https://skycode-ia.com)

---

## 1. Que es este sistema

Programa de **dictado por voz en tu PC** usando el modelo **Whisper** de forma local:

1. Mantienes una tecla (por defecto **F9**).
2. Hablas al microfono.
3. Al soltar, se transcribe el audio y el texto se **escribe** en la ventana que tenga el foco (editor, terminal, navegador, etc.).

No hace falta copiar/pegar. No se envia tu voz a internet (solo la primera vez se puede descargar el modelo).

---

## 2. Instalacion paso a paso

### 2.1 Software base

1. Instala [Python 3.10+](https://www.python.org/downloads/) (marca *Add Python to PATH*).
2. Clona o descarga este repositorio.
3. Abre PowerShell en la carpeta del proyecto.

### 2.2 Entorno virtual

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy config.example.json config.json
```

Alternativa: doble clic en **`Instalar.bat`**.

### 2.3 Permisos de microfono (Windows)

1. **Configuracion → Privacidad y seguridad → Microfono**
2. Activa *Acceso al microfono*
3. Activa *Permitir que las aplicaciones de escritorio accedan al microfono*

---

## 3. Elegir el microfono

Windows expone el mismo mic por varios **Host API** (MME, WASAPI, WDM-KS…). Algunos fallan en ciertos PCs; por eso hay un selector.

### 3.1 Menu interactivo (CLI)

```powershell
.\venv\Scripts\python.exe list_mics.py
```

o **Elegir-Microfono.bat**.

Pasos del menu:

1. Elige **Host API** (`A` = auto, o el numero de la lista).
2. Se listan los microfonos detectados con su indice.
3. Elige:
   - `auto` → deteccion automatica (recomendado)
   - un **numero** → fija ese dispositivo
   - un **nombre** parcial (ej. `USB`, `PD100X`)
4. Se guarda en `config.json`.

### 3.2 Flags en la linea de comandos

```powershell
python dictado.py --list-mics
python dictado.py --select-mic
python dictado.py --mic 39
python dictado.py --mic PD100X --hostapi "Windows WDM-KS"
```

### 3.3 App grafica

En **Dictado-App**:

1. Combo **Host API** (auto / WDM-KS / WASAPI / …).
2. Combo **Microfono** con todos los detectados.
3. Boton **Aplicar** (guarda y reabre el stream).
4. Boton **Auto** vuelve a deteccion automatica.
5. **Refrescar** reescanea dispositivos (util al enchufar un USB).

### 3.4 Editar config.json a mano

```json
{
  "mic": {
    "mode": "fixed",
    "device_index": 39,
    "device_name": "",
    "hostapi": "Windows WDM-KS"
  }
}
```

| mode | efecto |
|------|--------|
| `auto` | Prueba mics en orden (prioriza WDM-KS y mics reales) |
| `fixed` | Usa `device_index` o busca `device_name` |

---

## 4. Usar el dictado (terminal)

1. Ejecuta **`Dictado.bat`** o `python dictado.py`.
2. Espera *Listo*.
3. Haz clic en el campo de texto destino.
4. **Mantén F9**, habla, **suelta**.
5. Lee la transcripcion en la consola y el texto pegado/escrito en el destino.

| Tecla | Accion |
|-------|--------|
| Mantener F9 | Grabar |
| Soltar F9 (hold largo) | Transcribir y escribir |
| Doble toque F9 | Enviar Enter |
| Mantener ENTER | Grabar (toque corto = Enter normal) |
| F10 | Salir |

### Modo toggle

```powershell
$env:DICTADO_MODE="toggle"
python dictado.py
```

Una pulsacion empieza, otra para y transcribe.

---

## 5. App de escritorio

`Dictado-App.bat` abre una ventana con:

- Estado del modelo y del mic activo
- Selector Host API + mic
- Ultima transcripcion
- Bloque opcional **Imagen → Codigo** (requiere [Ollama](https://ollama.com) con un modelo de vision, p. ej. `qwen2.5vl:3b`)

---

## 6. Modelos Whisper

| Modelo | Velocidad | Calidad | Uso tipico |
|--------|-----------|---------|------------|
| `tiny` | Muy rapido | Baja | Pruebas |
| `base` | Rapido | Media | Notas cortas |
| `small` | Equilibrado | Buena | **Por defecto** |
| `medium` | Lento en CPU | Alta | Textos largos / mejor precision |

```powershell
$env:DICTADO_MODEL="base"
python dictado.py
```

Con GPU NVIDIA y CUDA configurado: `DICTADO_DEVICE=cuda` y `DICTADO_COMPUTE=float16`.

---

## 7. Flujo interno (para desarrolladores)

```
Tecla abajo  →  mic.start_recording()  →  acumula frames en callback
Tecla arriba →  mic.stop_recording()   →  frames_to_audio_16k()
             →  WhisperModel.transcribe()
             →  keyboard.write(texto)
```

`mic_audio.py` es el nucleo de:

- listado de dispositivos PortAudio
- preferencias y `config.json`
- apertura con probe (si no hay callbacks, prueba el siguiente)
- re-muestreo a 16 kHz

---

## 8. Repositorio oficial

https://github.com/Oscar-Martinez-Duran-Canelas/Transcripci-n-por-micr-fono-para-Windows

```powershell
git clone https://github.com/Oscar-Martinez-Duran-Canelas/Transcripci-n-por-micr-fono-para-Windows.git
cd Transcripci-n-por-micr-fono-para-Windows
# luego Instalar.bat o pip install -r requirements.txt
```

© Oscar Adan Martinez Duran Canela · skycode-ia.com

---

## 9. Creditos

- **Creador del sistema:** Oscar Adan Martínez Duran Canela — [skycode-ia.com](https://skycode-ia.com)
- **Motor de reconocimiento:** OpenAI Whisper (via faster-whisper / CTranslate2)
- **Audio:** PortAudio / sounddevice
- **Teclas globales:** keyboard (Windows)

Licencia: **MIT** (archivo `LICENSE`).
