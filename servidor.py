# -*- coding: utf-8 -*-
"""
Chat multi-IA estilo WhatsApp  (PC + movil)
===========================================
Una conversacion a pantalla completa donde hablas con los TRES cerebros:
  - Claude (Bob)   via CLI  claude -p
  - Grok   (Croc)  via CLI  grok -p
  - Ollama         local    qwen2.5vl (texto e imagen)

Abajo, barra estilo WhatsApp: boton (+) para adjuntar foto / audio mp3,
campo de texto, boton de microfono (grabar) y boton enviar.
El audio se transcribe con Whisper (local) y se convierte en tu mensaje.

Conexion movil por USB:  adb reverse tcp:5000 tcp:5000  ->  http://localhost:5000
(localhost = contexto seguro, asi el microfono del navegador SI funciona).
"""

import os
import io
import base64
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

import requests
from faster_whisper import WhisperModel
from flask import Flask, request, jsonify, Response

MODEL_SIZE   = os.environ.get("DICTADO_MODEL", "small")
LANGUAGE     = os.environ.get("DICTADO_LANG", "es")
DEVICE       = os.environ.get("DICTADO_DEVICE", "cpu")
COMPUTE_TYPE = os.environ.get("DICTADO_COMPUTE", "int8")
PORT         = int(os.environ.get("DICTADO_PORT", "5000"))
OLLAMA_URL   = os.environ.get("VISION_URL", "http://localhost:11434/v1/chat/completions")
OLLAMA_MODEL = os.environ.get("VISION_MODEL", "qwen2.5vl:3b")
GROK_BIN     = os.environ.get("GROK_BIN", r"C:\Users\hp\.grok\bin\grok.exe")
CLI_TIMEOUT  = int(os.environ.get("CLI_TIMEOUT", "240"))
WORKDIR      = os.environ.get(
    "CHAT_WORKDIR",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "workspace"),
)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024
app.config["MAX_FORM_MEMORY_SIZE"] = 64 * 1024 * 1024
app.config["MAX_FORM_PARTS"] = 10000
_model = None
_model_lock = threading.Lock()

# Contador de tokens consumidos en la sesion (estimado: ~4 chars = 1 token).
# Ollama es local => no cuenta (gratis e ilimitado).
TOKENS = {"claude": 0, "grok": 0, "ollama": 0}

def estim_tokens(s):
    return max(1, len(s or "") // 4)


def get_model():
    global _model
    with _model_lock:
        if _model is None:
            print("Cargando Whisper (1a vez tarda)...", flush=True)
            _model = WhisperModel(MODEL_SIZE, device=DEVICE, compute_type=COMPUTE_TYPE)
            print("Whisper listo.", flush=True)
    return _model


# ---------------- Cerebros ----------------
def call_ollama(prompt, image_b64=None):
    content = [{"type": "text", "text": prompt}]
    if image_b64:
        content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}})
    payload = {"model": OLLAMA_MODEL, "messages": [{"role": "user", "content": content}],
               "stream": False, "temperature": 0.2}
    r = requests.post(OLLAMA_URL, json=payload, timeout=600)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"].strip()


def call_grok(prompt):
    r = subprocess.run([GROK_BIN, "-p", prompt], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=CLI_TIMEOUT, cwd=WORKDIR,
                       stdin=subprocess.DEVNULL)
    return (r.stdout or r.stderr or "(sin respuesta)").strip()


def call_claude(prompt):
    # claude se instala via npm (claude.cmd en Windows); shell=True para resolverlo
    r = subprocess.run(f'claude -p "{prompt}"', capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=CLI_TIMEOUT, shell=True, cwd=WORKDIR)
    return (r.stdout or r.stderr or "(sin respuesta)").strip()


BRAINS = {
    "claude": {"name": "Claude", "emoji": "&#x1F7E0;", "fn": call_claude},   # naranja
    "grok":   {"name": "Grok",   "emoji": "&#x1F996;", "fn": call_grok},     # dino
    "ollama": {"name": "Ollama", "emoji": "&#x1F7E2;", "fn": call_ollama},   # verde
}


def run_targets(target, prompt, image_b64=None):
    targets = ["claude", "grok", "ollama"] if target == "todos" else [target]
    replies = []

    def one(key):
        b = BRAINS[key]
        try:
            if key == "ollama":
                txt = call_ollama(prompt, image_b64)
            elif image_b64 and key != "ollama":
                txt = "(Por ahora solo Ollama analiza imagenes en local. Manda la foto a Ollama.)"
            else:
                txt = b["fn"](prompt)
        except Exception as e:
            txt = f"ERROR: {e}"
        tk = estim_tokens(prompt) + estim_tokens(txt)
        if key != "ollama":           # ollama es local: no gasta tokens de pago
            TOKENS[key] = TOKENS.get(key, 0) + tk
        return {"key": key, "name": b["name"], "emoji": b["emoji"], "text": txt,
                "tokens": tk, "total": TOKENS.get(key, 0)}

    with ThreadPoolExecutor(max_workers=3) as ex:
        replies = list(ex.map(one, targets))
    return replies


# ---------------- Web (estilo WhatsApp) ----------------
PAGE = r"""<!doctype html><html lang=es><head>
<meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1,maximum-scale=1">
<title>Chat IA</title>
<style>
 *{box-sizing:border-box;margin:0;padding:0;font-family:system-ui,-apple-system,sans-serif;-webkit-tap-highlight-color:transparent}
 html,body{height:100%}
 body{display:flex;flex-direction:column;background:#0b141a;color:#e9edef}
 header{background:#202c33;padding:10px 14px;display:flex;align-items:center;gap:10px;box-shadow:0 1px 3px #0008}
 header .t{font-weight:700;font-size:1.05rem}
 header .s{font-size:.72rem;color:#8696a0}
 .chips{display:flex;gap:6px;padding:8px 12px;background:#0b141a;overflow-x:auto}
 .chip{flex:0 0 auto;padding:6px 12px;border-radius:16px;background:#202c33;color:#8696a0;font-size:.82rem;border:1px solid transparent}
 .chip.on{background:#005c4b;color:#fff;border-color:#0a7}
 #chat{flex:1;overflow-y:auto;padding:14px;display:flex;flex-direction:column;gap:8px;
   background:#0b141a}
 .msg{max-width:82%;padding:8px 11px;border-radius:10px;font-size:.95rem;line-height:1.35;white-space:pre-wrap;word-wrap:break-word}
 .me{align-self:flex-end;background:#005c4b}
 .ai{align-self:flex-start;background:#202c33}
 .ai .who{font-size:.74rem;font-weight:700;margin-bottom:3px}
 .ai pre{background:#0b141a;padding:8px;border-radius:6px;overflow-x:auto;margin-top:5px;font-size:.82rem}
 .typing{align-self:flex-start;color:#8696a0;font-size:.85rem;font-style:italic}
 footer{background:#202c33;padding:8px;display:flex;align-items:flex-end;gap:6px}
 .icon{flex:0 0 auto;width:42px;height:42px;border-radius:50%;border:0;background:#2a3942;color:#aebac1;font-size:1.3rem;display:flex;align-items:center;justify-content:center}
 .send{background:#00a884;color:#fff}
 .rec .icon.mic{background:#ff3b30;color:#fff}
 #box{flex:1;min-height:42px;max-height:120px;border:0;border-radius:21px;background:#2a3942;color:#e9edef;padding:11px 14px;font-size:.95rem;resize:none;outline:none}
 #menu{position:fixed;bottom:64px;left:8px;background:#233138;border-radius:12px;padding:6px;display:none;flex-direction:column;gap:2px;box-shadow:0 4px 16px #000a}
 #menu button{background:none;border:0;color:#e9edef;text-align:left;padding:11px 16px;font-size:.95rem;border-radius:8px}
 #menu button:active{background:#2a3942}
 .prev{align-self:flex-end;max-width:60%;border-radius:10px;border:2px solid #005c4b}
 #status{font-size:.7rem;color:#8696a0;padding:2px 14px}
 #callscr{position:fixed;inset:0;background:#0b141a;z-index:50;display:none;flex-direction:column;align-items:center;justify-content:center;gap:22px;padding:24px;text-align:center}
 #callwho{font-size:1.3rem;color:#FFCC00;font-weight:700}
 #callstate{color:#e9edef;font-size:1rem;max-width:92%;min-height:4em;white-space:pre-wrap}
 #callscr .big{width:92px;height:92px;border-radius:50%;font-size:2rem}
 #callmic{background:#00a884;color:#fff}
 #callscr.listening #callmic{background:#ff3b30}
 #callend{background:#ff3b30;color:#fff;border-radius:24px;padding:14px 32px;border:0;font-size:1rem;font-weight:700}
</style></head><body>
<header>
  <div style="flex:1">
    <div class=t>Asistentes IA</div>
    <div class=s id=meter title="tokens consumidos en la sesion">&#x1F7E0; 0 &nbsp; &#x1F996; 0 &nbsp; &#x1F7E2; local (gratis)</div>
  </div>
  <button class=icon id=call style="background:#00a884" title="Llamada de voz">&#x1F4DE;</button>
</header>
<div class=chips id=chips>
  <div class=chip data-k=todos>Los 3</div>
  <div class=chip data-k=claude>&#x1F7E0; Claude</div>
  <div class=chip data-k=grok>&#x1F996; Grok</div>
  <div class="chip on" data-k=ollama>&#x1F7E2; Ollama</div>
</div>
<div id=chat></div>
<div id=status></div>

<div id=menu>
  <button id=mFoto>&#x1F4F7; Tomar foto (camara)</button>
  <button id=mGaleria>&#x1F5BC; Elegir de galeria</button>
  <button id=mAudio>&#x1F3B5; Enviar audio (mp3)</button>
  <button id=mDoc>&#x1F4C4; Enviar documento</button>
</div>

<footer>
  <button class=icon id=plus>+</button>
  <button class="icon mic" id=mic>&#x1F3A4;</button>
  <textarea id=box rows=1 placeholder="Escribe un mensaje"></textarea>
  <button class="icon send" id=send>➤</button>
</footer>

<div id=callscr>
  <div id=callwho>Llamada</div>
  <div id=callstate>Toca el microfono y habla. Vuelve a tocarlo al terminar.</div>
  <button class="icon big" id=callmic>&#x1F3A4;</button>
  <button id=callend>Colgar</button>
</div>

<input type=file id=fFoto accept="image/*" capture="environment" hidden>
<input type=file id=fGaleria accept="image/*" hidden>
<input type=file id=fAudio accept="audio/*" hidden>
<input type=file id=fDoc accept=".pdf,.docx,.xlsx,.md,.txt,.csv,.doc,.xls" hidden>

<script>
const $=id=>document.getElementById(id);
let target="ollama", pendingImage=null;

$('chips').onclick=e=>{const c=e.target.closest('.chip');if(!c)return;
  target=c.dataset.k;[...document.querySelectorAll('.chip')].forEach(x=>x.classList.toggle('on',x===c));};

function bubble(cls,html){const d=document.createElement('div');d.className='msg '+cls;d.innerHTML=html;
  $('chat').appendChild(d);$('chat').scrollTop=$('chat').scrollHeight;return d;}
function esc(s){return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
function fmt(t){t=esc(t);t=t.replace(/```([\s\S]*?)```/g,(m,c)=>'<pre>'+c.trim()+'</pre>');return t;}

async function send(){
  const t=$('box').value.trim();
  if(!t && !pendingImage)return;
  if(pendingImage){const im=document.createElement('img');im.src=pendingImage;im.className='prev';$('chat').appendChild(im);}
  if(t)bubble('me',esc(t));
  $('box').value='';
  const typ=bubble('typing','escribiendo...');
  try{
    let j;
    if(pendingImage){
      const fd=new FormData();fd.append('text',t||'Describe o convierte en codigo esta imagen.');fd.append('target',target);
      fd.append('image_b64',pendingImage.split(',')[1]);
      j=await (await fetch('/api/image',{method:'POST',body:fd})).json();
      pendingImage=null;
    }else{
      j=await (await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({text:t,target:target})})).json();
    }
    typ.remove();
    if(j.ok){j.replies.forEach(r=>bubble('ai','<div class=who>'+r.emoji+' '+r.name+'</div>'+fmt(r.text)));}
    else bubble('ai','Error: '+j.error);
  }catch(e){typ.remove();bubble('ai','Error de red: '+e);}
}
$('send').onclick=send;
$('box').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send();}});
$('box').addEventListener('input',()=>{$('box').style.height='auto';$('box').style.height=Math.min($('box').scrollHeight,120)+'px';});

// menu +
$('plus').onclick=()=>{const m=$('menu');m.style.display=m.style.display==='flex'?'none':'flex';};
$('mFoto').onclick=()=>{$('menu').style.display='none';$('fFoto').click();};
$('mGaleria').onclick=()=>{$('menu').style.display='none';$('fGaleria').click();};
$('mAudio').onclick=()=>{$('menu').style.display='none';$('fAudio').click();};
$('mDoc').onclick=()=>{$('menu').style.display='none';$('fDoc').click();};
function loadImage(f){
  const r=new FileReader();
  r.onload=()=>{const img=new Image();
    img.onload=()=>{const max=1280;let w=img.width,h=img.height;
      if(w>max||h>max){if(w>h){h=Math.round(h*max/w);w=max;}else{w=Math.round(w*max/h);h=max;}}
      const c=document.createElement('canvas');c.width=w;c.height=h;
      c.getContext('2d').drawImage(img,0,0,w,h);
      pendingImage=c.toDataURL('image/jpeg',0.8);
      $('status').textContent='Foto lista (comprimida). Escribe algo (opcional) y envia.';};
    img.src=r.result;};
  r.readAsDataURL(f);}
$('fFoto').onchange=e=>{if(e.target.files[0])loadImage(e.target.files[0]);};
$('fGaleria').onchange=e=>{if(e.target.files[0])loadImage(e.target.files[0]);};
$('fAudio').onchange=e=>{const f=e.target.files[0];if(f)transcribe(f);};
$('fDoc').onchange=async e=>{const f=e.target.files[0];if(!f)return;
  bubble('me','&#x1F4C4; '+esc(f.name));
  const typ=bubble('typing','leyendo documento...');
  const fd=new FormData();fd.append('doc',f);fd.append('text',$('box').value.trim());fd.append('target',target);
  $('box').value='';
  try{const j=await (await fetch('/api/doc',{method:'POST',body:fd})).json();typ.remove();
    if(j.ok)j.replies.forEach(r=>bubble('ai','<div class=who>'+r.emoji+' '+r.name+'</div>'+fmt(r.text)));
    else bubble('ai','Error: '+j.error);
  }catch(err){typ.remove();bubble('ai','Error: '+err);}
};

// microfono
let rec,chunks=[],on=false;
$('mic').onclick=async()=>{
 if(!on){
   try{
     const s=await navigator.mediaDevices.getUserMedia({audio:true});
     rec=new MediaRecorder(s);chunks=[];
     rec.ondataavailable=ev=>chunks.push(ev.data);
     rec.onstop=()=>{transcribe(new Blob(chunks,{type:'audio/webm'}));s.getTracks().forEach(t=>t.stop());};
     rec.start();on=true;document.body.classList.add('rec');$('status').textContent='Grabando... toca el microfono para parar.';
   }catch(err){$('status').textContent='Microfono bloqueado: '+err.name+'. Abre por http://localhost:5000 (USB).';}
 }else{rec.stop();on=false;document.body.classList.remove('rec');$('status').textContent='Transcribiendo...';}
};
async function transcribe(blob){
  $('status').textContent='Transcribiendo audio...';
  const fd=new FormData();fd.append('audio',blob,'a.webm');
  try{const j=await (await fetch('/api/transcribe',{method:'POST',body:fd})).json();
    if(j.ok){$('box').value=(($('box').value+' '+j.text).trim());$('status').textContent='Listo: revisa y envia.';}
    else $('status').textContent='Error: '+j.error;
  }catch(e){$('status').textContent='Error: '+e;}
}

// ----- medidor de tokens -----
function fmtk(n){return n>999?(n/1000).toFixed(1)+'k':(''+n);}
async function updateMeter(){try{const j=await(await fetch('/api/stats')).json();
  if(j.ok)$('meter').innerHTML='&#x1F7E0; '+fmtk(j.tokens.claude)+' &nbsp; &#x1F996; '+fmtk(j.tokens.grok)+' &nbsp; &#x1F7E2; local (gratis)';}catch(e){}}
updateMeter();setInterval(updateMeter,5000);

// ----- modo llamada de voz -----
let callRec,callChunks=[],callBusy=false;
function setCallState(t){$('callstate').textContent=t;}
$('call').onclick=()=>{$('callscr').style.display='flex';$('callwho').textContent='Llamada con '+target;
  setCallState('Toca el microfono y habla. Vuelve a tocarlo al terminar.');};
$('callend').onclick=()=>{$('callscr').style.display='none';try{speechSynthesis.cancel();}catch(e){}
  try{if(callRec&&callRec.state==='recording')callRec.stop();}catch(e){}$('callscr').classList.remove('listening');};
$('callmic').onclick=async()=>{
  if(callBusy)return;
  if(!callRec||callRec.state==='inactive'){
    try{const s=await navigator.mediaDevices.getUserMedia({audio:true});
      callRec=new MediaRecorder(s);callChunks=[];
      callRec.ondataavailable=e=>callChunks.push(e.data);
      callRec.onstop=async()=>{s.getTracks().forEach(t=>t.stop());$('callscr').classList.remove('listening');await callTurn(new Blob(callChunks,{type:'audio/webm'}));};
      callRec.start();$('callscr').classList.add('listening');setCallState('Escuchando... toca el microfono al terminar.');
    }catch(e){setCallState('Microfono bloqueado. Conecta por USB y abre http://localhost:5000');}
  }else{callRec.stop();setCallState('Procesando...');}
};
async function callTurn(blob){
  callBusy=true;
  try{
    const fd=new FormData();fd.append('audio',blob,'a.webm');
    const jt=await(await fetch('/api/transcribe',{method:'POST',body:fd})).json();
    const text=(jt.text||'').trim();
    if(!text){setCallState('No te entendi, toca y repite.');callBusy=false;return;}
    setCallState('Tu: '+text+'\n\nPensando...');
    const jr=await(await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:text,target:target})})).json();
    updateMeter();
    if(jr.ok&&jr.replies[0]){const ans=jr.replies[0].text;
      setCallState(jr.replies[0].name+':\n'+ans);
      try{const u=new SpeechSynthesisUtterance(ans);u.lang='es-ES';u.onend=()=>setCallState('Toca el microfono para responder.');speechSynthesis.cancel();speechSynthesis.speak(u);}catch(e){}
    }else setCallState('Error: '+(jr.error||'sin respuesta'));
  }catch(e){setCallState('Error: '+e);}
  callBusy=false;
}
</script></body></html>"""


@app.get("/")
def index():
    return Response(PAGE, mimetype="text/html")


@app.post("/api/chat")
def api_chat():
    d = request.get_json(silent=True) or {}
    text = (d.get("text") or "").strip()
    target = d.get("target", "claude")
    if not text:
        return jsonify(ok=False, error="mensaje vacio"), 400
    try:
        return jsonify(ok=True, replies=run_targets(target, text))
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 500


@app.post("/api/image")
def api_image():
    text = (request.form.get("text") or "Describe o convierte en codigo esta imagen.").strip()
    target = request.form.get("target", "ollama")
    b64 = request.form.get("image_b64")
    if not b64:
        return jsonify(ok=False, error="sin imagen"), 400
    try:
        # imagen -> siempre la ve Ollama (vision local). Si pidio otro, igual la analiza Ollama.
        out = call_ollama(text, b64)
        return jsonify(ok=True, replies=[{"key": "ollama", "name": "Ollama", "emoji": "&#x1F7E2;", "text": out}])
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 500


def extract_doc_text(filename, data):
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if ext in ("md", "txt", "csv"):
        return data.decode("utf-8", "replace")
    if ext == "pdf":
        from pypdf import PdfReader
        rd = PdfReader(io.BytesIO(data))
        return "\n".join((p.extract_text() or "") for p in rd.pages)
    if ext == "docx":
        import docx
        d = docx.Document(io.BytesIO(data))
        return "\n".join(p.text for p in d.paragraphs)
    if ext == "xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        out = []
        for ws in wb.worksheets:
            out.append(f"# Hoja: {ws.title}")
            for row in ws.iter_rows(values_only=True):
                out.append("\t".join("" if c is None else str(c) for c in row))
        return "\n".join(out)
    if ext in ("doc", "xls"):
        return f"(El formato .{ext} antiguo no se puede leer; guarda como .{ext}x)"
    return data.decode("utf-8", "replace")


@app.post("/api/doc")
def api_doc():
    f = request.files.get("doc")
    if not f:
        return jsonify(ok=False, error="sin documento"), 400
    target = request.form.get("target", "claude")
    pregunta = (request.form.get("text") or "").strip()
    try:
        texto = extract_doc_text(f.filename, f.read())
        if not texto.strip():
            return jsonify(ok=False, error="no se pudo extraer texto del documento"), 400
        texto = texto[:20000]
        prompt = (f"Te adjunto el documento '{f.filename}'. Contenido:\n\"\"\"\n{texto}\n\"\"\"\n\n"
                  + (pregunta or "Resume el documento y dime lo mas importante."))
        return jsonify(ok=True, replies=run_targets(target, prompt))
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 500


@app.post("/api/transcribe")
def api_transcribe():
    f = request.files.get("audio")
    if not f:
        return jsonify(ok=False, error="sin audio"), 400
    tmp = os.path.join(tempfile.gettempdir(), f"a_{int(time.time()*1000)}.webm")
    f.save(tmp)
    try:
        model = get_model()
        segs, _ = model.transcribe(tmp, language=LANGUAGE, beam_size=5, vad_filter=True)
        text = "".join(s.text for s in segs).strip()
        return jsonify(ok=True, text=text)
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 500
    finally:
        try: os.remove(tmp)
        except Exception: pass


@app.get("/api/stats")
def api_stats():
    return jsonify(ok=True, tokens=TOKENS)


if __name__ == "__main__":
    print("=" * 60)
    print(" Chat multi-IA (WhatsApp style) - Claude + Grok + Ollama")
    print("=" * 60)
    print(f" Puerto {PORT}.  USB: adb reverse tcp:{PORT} tcp:{PORT} -> http://localhost:{PORT}")
    threading.Thread(target=get_model, daemon=True).start()
    app.run(host="0.0.0.0", port=PORT, threaded=True)
