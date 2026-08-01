import io, base64, requests, numpy as np
from PIL import Image

# Imagen "pesada" (ruido) para superar el viejo limite de 500KB de formulario
arr = (np.random.rand(700, 500, 3) * 255).astype("uint8")
img = Image.fromarray(arr, "RGB")
buf = io.BytesIO(); img.save(buf, format="PNG")
b64 = base64.b64encode(buf.getvalue()).decode()
print("base64 bytes:", len(b64), "(antes daba 413 si > ~500000)")
try:
    r = requests.post("http://localhost:5000/api/image",
                      data={"text": "Responde solo: VISTO", "target": "ollama", "image_b64": b64},
                      timeout=180)
    print("status:", r.status_code)
    print("resp:", str(r.json())[:160])
except Exception as e:
    print("ERR:", e)
