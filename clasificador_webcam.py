# clasificador_webcam.py
import os, time, glob, cv2, serial
from ultralytics import YOLO

# ============== CONFIG =================
MODEL_PATH   = os.path.join("Modelos", "weights.pt")
FORCED_PORT  = "/dev/cu.usbmodem1301"   # cambia si tu Arduino usa otro puerto; "" para solo autodetectar
BAUD         = 9600
CONF_THRES   = 0.25
IOU_THRES    = 0.45
SEND_COOLDOWN_S = 1.2
DRAW_ALL_BOXES  = True
# =======================================

def list_ports():
    return sorted(glob.glob("/dev/cu.usbmodem*")) + sorted(glob.glob("/dev/cu.usbserial*"))

def open_arduino():
    """Intenta abrir FORCED_PORT y si falla prueba por autodetección."""
    ports_tried = []
    # 1) Intentar forzado (si viene)
    if FORCED_PORT:
        try:
            ser = serial.Serial(FORCED_PORT, BAUD, timeout=1)
            time.sleep(2)
            print(f"✅ Arduino conectado en {FORCED_PORT}")
            return ser, FORCED_PORT
        except Exception as e:
            print(f"⚠️ No se pudo abrir FORCED_PORT '{FORCED_PORT}': {e}")
            ports_tried.append(FORCED_PORT)

    # 2) Autodetectar
    ports = list_ports()
    print(f"🔎 Puertos detectados: {ports or 'ninguno'}")
    for p in ports:
        if p in ports_tried:  # ya se probó
            continue
        try:
            ser = serial.Serial(p, BAUD, timeout=1)
            time.sleep(2)
            print(f"✅ Arduino conectado en {p}")
            return ser, p
        except Exception as e:
            print(f"⚠️ Falló abrir '{p}': {e}")

    print("❌ No se pudo abrir ningún puerto. Cierra el Monitor Serie del IDE y vuelve a correr.")
    return None, None

arduino, port_used = open_arduino()

# ---- CARGAR MODELO ----
if not os.path.isfile(MODEL_PATH):
    raise FileNotFoundError(f"No se encontró el modelo: {MODEL_PATH}")
model = YOLO(MODEL_PATH)

# names puede ser dict o list
names = model.names if isinstance(model.names, dict) else {i: n for i, n in enumerate(model.names or [])}
print("🔤 Clases del modelo (idx -> name):")
for i, n in names.items():
    print(f"   {i} -> {n}")

def normalize_label(name: str) -> str:
    if not name: return ""
    n = name.strip().lower()
    for a,b in (("ó","o"),("í","i"),("á","a"),("é","e"),("ú","u")): n = n.replace(a,b)
    n = n.replace("_"," ").replace("-"," ")
    n = " ".join(n.split())
    if "no" in n and "recicl" in n: return "No_Reciclable"
    if "organ" in n:               return "Organico"
    if "recicl" in n:              return "Reciclable"
    return name

last_sent, last_time = "", 0.0
def send_to_arduino(label: str):
    global last_sent, last_time
    if not arduino:
        return
    now = time.time()
    if label == last_sent and (now - last_time) < SEND_COOLDOWN_S:
        return
    cmd = None
    if   label == "Organico":      cmd = b"ORGANICO\n"
    elif label == "Reciclable":    cmd = b"RECICLABLE\n"
    elif label == "No_Reciclable": cmd = b"NO_RECICLABLE\n"
    if cmd:
        try:
            arduino.write(cmd)
            last_sent, last_time = label, now
            print(f"[→ Arduino:{port_used}] {label}")
        except Exception as e:
            print(f"⚠️ Error enviando a Arduino: {e}")

def draw_status(frame, text, color=(255,255,255)):
    cv2.rectangle(frame, (0,0), (frame.shape[1], 40), (0,0,0), -1)
    cv2.putText(frame, text, (10,28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)

# ---- Cámara ----
cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
if not cap.isOpened():
    raise RuntimeError("No se pudo abrir la cámara (revisa permisos y que no esté en uso).")

print("🎥 Clasificador iniciado (ESC para salir | R/N/O para test)")
palette = [(0,255,0), (0,0,255), (255,255,0), (255,0,255), (0,255,255)]

while True:
    ok, frame = cap.read()
    if not ok:
        continue

    # Inferencia
    results = model(frame, stream=True, conf=CONF_THRES, iou=IOU_THRES)

    best = None  # (conf, label_norm, (x1,y1,x2,y2), cls)
    to_draw = []

    for r in results:
        if not hasattr(r, "boxes") or r.boxes is None:
            continue
        for b in r.boxes:
            conf = float(b.conf[0])
            cls  = int(b.cls[0])
            x1,y1,x2,y2 = map(int, b.xyxy[0])
            raw = names.get(cls, f"cls{cls}")
            label = normalize_label(raw)

            # Debug de mapeo/etiquetas
            print(f"[DET] idx={cls} raw='{raw}' -> '{label}'  conf={conf:.3f}")

            color = palette[cls % len(palette)]
            text  = f"{label} {conf*100:.1f}%"
            to_draw.append((conf, text, (x1,y1,x2,y2), color, label, cls))
            if best is None or conf > best[0]:
                best = (conf, label, (x1,y1,x2,y2), cls)

    # Dibujo
    if to_draw:
        if DRAW_ALL_BOXES:
            for conf, text, (x1,y1,x2,y2), color, label, cls in to_draw:
                cv2.rectangle(frame, (x1,y1), (x2,y2), color, 2)
                cv2.putText(frame, text, (x1, max(20, y1-8)), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
        else:
            conf, label, (x1,y1,x2,y2), cls = best
            color = palette[cls % len(palette)]
            text  = f"{label} {conf*100:.1f}%"
            cv2.rectangle(frame, (x1,y1), (x2,y2), color, 2)
            cv2.putText(frame, text, (x1, max(20, y1-8)), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)

        # Mandar SOLO la mejor
        if best:
            _, label, _, _ = best
            if label in ("Reciclable", "No_Reciclable", "Organico"):
                send_to_arduino(label)
                draw_status(frame, f"Detectado: {label}", (0,255,0))
            else:
                draw_status(frame, f"Detectado: {label}", (0,255,255))
    else:
        draw_status(frame, "Sin detecciones")

    cv2.imshow("Clasificador (YOLO + OpenCV)", frame)
    key = cv2.waitKey(1) & 0xFF
    if key == 27:                 # ESC
        break
    elif key in (ord('r'), ord('R')):
        send_to_arduino("Reciclable")
    elif key in (ord('n'), ord('N')):
        send_to_arduino("No_Reciclable")
    elif key in (ord('o'), ord('O')):
        send_to_arduino("Organico")

cap.release()
cv2.destroyAllWindows()