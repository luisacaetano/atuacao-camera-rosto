"""
Atuacao de camera - mantendo o rosto centralizado (exercicio).

Mesma abordagem do DMS (OpenCV + MediaPipe FaceLandmarker + HUD via Pillow):
  - Detecta o rosto e calcula o CENTRO do rosto.
  - Define zonas concentricas em torno do CENTRO DO QUADRO:
        * Area estavel ....... rosto centralizado  -> camera parada
        * Escape nivel 1 ..... fora da estavel      -> MOVIMENTO LEVE
        * Escape nivel 2 ..... alem do nivel 1       -> MOVIMENTO FORTE
  - Informa a intensidade (leve/forte) e a DIRECAO do rosto (para onde a
    camera deveria se mover para recentralizar), com um "toque" sonoro
    escalonado (leve -> forte), como no DMS.

Pre-requisito: face_landmarker.task nesta pasta.
Rode (usando a venv do DMS, que ja tem cv2/mediapipe/PIL):
    ~/Desktop/dms-monitoramento-motorista/venv/bin/python atuacao_camera.py
Saia com ESC ou Q.
"""

import platform
import subprocess
import time

import cv2
import numpy as np
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

# Pillow renderiza texto com acento (o OpenCV nao faz acento) - igual ao DMS.
try:
    from PIL import Image, ImageDraw, ImageFont
    _PIL_OK = True
except Exception:
    _PIL_OK = False

_FONTES = {}
_CAMINHOS_FONTE = [
    "/System/Library/Fonts/SFNSRounded.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
]


def _fonte(tam):
    f = _FONTES.get(tam)
    if f is None:
        for caminho in _CAMINHOS_FONTE:
            try:
                f = ImageFont.truetype(caminho, tam)
                break
            except Exception:
                continue
        _FONTES[tam] = f
    return f


def desenhar_textos(frame, itens):
    """itens: lista de (texto, x, y_topo, cor_bgr, tamanho_px[, stroke])."""
    if not itens:
        return frame
    if not _PIL_OK or _fonte(20) is None:
        for texto, x, y, cor, tam, *resto in itens:
            cv2.putText(frame, texto, (x, y + tam), cv2.FONT_HERSHEY_SIMPLEX,
                        tam / 32.0, cor, 2)
        return frame
    img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    d = ImageDraw.Draw(img)
    for texto, x, y, cor, tam, *resto in itens:
        sw = resto[0] if resto else 0
        d.text((x, y), texto, font=_fonte(tam),
               fill=(cor[2], cor[1], cor[0]),
               stroke_width=sw, stroke_fill=(0, 0, 0))
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)


# ============================================================
# Paleta (BGR)
# ============================================================
BRANCO = (244, 238, 232)
VERDE = (120, 224, 90)      # area estavel
AMARELO = (46, 200, 234)    # movimento leve
VERMELHO = (59, 59, 239)    # movimento forte
AZUL = (248, 189, 56)       # rosto

# ============================================================
# Parametros das zonas (ajustaveis)
# Fracao da METADE da largura/altura do quadro medida a partir do centro.
# ============================================================
ZONA_ESTAVEL = (0.14, 0.16)   # (x, y) meia-caixa da area estavel
ZONA_LEVE = (0.30, 0.34)      # (x, y) meia-caixa do escape nivel 1 (leve)
# Alem de ZONA_LEVE -> escape nivel 2 (movimento forte).

COOLDOWN_SOM = 0.9            # seg. minimos entre "toques" sonoros


def garantir_permissao_camera():
    """No macOS, pede a permissao da camera e espera o usuario responder."""
    try:
        from AVFoundation import AVCaptureDevice, AVMediaTypeVideo
        from Foundation import NSRunLoop, NSDate, NSDefaultRunLoopMode
    except Exception:
        return
    status = AVCaptureDevice.authorizationStatusForMediaType_(AVMediaTypeVideo)
    if status == 3:
        return
    if status in (1, 2):
        print("\n[!] Camera bloqueada. Ative o Terminal em Ajustes do Sistema > "
              "Privacidade e Seguranca > Camera, de Cmd+Q e rode de novo.\n")
        return
    box = {}
    AVCaptureDevice.requestAccessForMediaType_completionHandler_(
        AVMediaTypeVideo, lambda ok: box.__setitem__("ok", bool(ok)))
    print("\n[i] Clique em OK no pop-up para liberar a camera...\n")
    loop = NSRunLoop.currentRunLoop()
    while "ok" not in box:
        loop.runMode_beforeDate_(NSDefaultRunLoopMode,
                                 NSDate.dateWithTimeIntervalSinceNow_(0.1))


def criar_landmarker():
    base = python.BaseOptions(model_asset_path="face_landmarker.task")
    opts = vision.FaceLandmarkerOptions(
        base_options=base, running_mode=vision.RunningMode.VIDEO, num_faces=1)
    return vision.FaceLandmarker.create_from_options(opts)


_alerta = {"proc": None, "t": 0.0}


def tocar(tipo):
    """'leve' -> toque curto; 'forte' -> som mais chamativo (escalonado)."""
    agora = time.time()
    if agora - _alerta["t"] < COOLDOWN_SOM:
        return
    if _alerta["proc"] is not None and _alerta["proc"].poll() is None:
        return
    _alerta["t"] = agora
    if platform.system() != "Darwin":
        print("\a", end="", flush=True)
        return
    som = ("/System/Library/Sounds/Sosumi.aiff" if tipo == "forte"
           else "/System/Library/Sounds/Tink.aiff")
    _alerta["proc"] = subprocess.Popen(["afplay", som])


def centro_do_rosto(landmarks, w, h):
    """Centro do rosto (px) = centro da caixa envolvente dos landmarks."""
    xs = [p.x for p in landmarks]
    ys = [p.y for p in landmarks]
    x1, x2 = min(xs) * w, max(xs) * w
    y1, y2 = min(ys) * h, max(ys) * h
    return (x1 + x2) / 2, (y1 + y2) / 2, (x1, y1, x2, y2)


def caixa_zona(frame, cx, cy, fx, fy, w, h, cor):
    """Desenha uma caixa concentrica tracejada em torno do centro do quadro."""
    hw, hh = fx * (w / 2), fy * (h / 2)
    p1 = (int(cx - hw), int(cy - hh))
    p2 = (int(cx + hw), int(cy + hh))
    # retangulo tracejado
    for x in range(p1[0], p2[0], 16):
        cv2.line(frame, (x, p1[1]), (min(x + 9, p2[0]), p1[1]), cor, 2)
        cv2.line(frame, (x, p2[1]), (min(x + 9, p2[0]), p2[1]), cor, 2)
    for y in range(p1[1], p2[1], 16):
        cv2.line(frame, (p1[0], y), (p1[0], min(y + 9, p2[1])), cor, 2)
        cv2.line(frame, (p2[0], y), (p2[0], min(y + 9, p2[1])), cor, 2)


def seta(frame, x1, y1, x2, y2, cor):
    cv2.arrowedLine(frame, (int(x1), int(y1)), (int(x2), int(y2)),
                    cor, 4, tipLength=0.25)


def classificar(cx_rosto, cy_rosto, cx, cy, w, h):
    """Retorna (nivel, direcao, texto). nivel: 0 estavel, 1 leve, 2 forte."""
    dx = (cx_rosto - cx) / (w / 2)   # -1..1
    dy = (cy_rosto - cy) / (h / 2)
    adx, ady = abs(dx), abs(dy)
    ex, ey = ZONA_ESTAVEL
    lx, ly = ZONA_LEVE

    if adx <= ex and ady <= ey:
        nivel = 0
    elif adx <= lx and ady <= ly:
        nivel = 1
    else:
        nivel = 2

    # Direcao: so o eixo que saiu da area estavel entra na descricao.
    horiz = ("direita" if dx > 0 else "esquerda") if adx > ex else ""
    vert = ("baixo" if dy > 0 else "cima") if ady > ey else ""
    direcao = "-".join(t for t in (vert, horiz) if t) or "centro"

    if nivel == 0:
        texto = "ESTAVEL - rosto centralizado"
    elif nivel == 1:
        texto = f"MOVIMENTO LEVE  ->  {direcao}"
    else:
        texto = f"MOVIMENTO FORTE  ->  {direcao}"
    return nivel, direcao, texto


def main():
    garantir_permissao_camera()
    landmarker = criar_landmarker()

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("[!] Nao consegui abrir a camera.")
        return

    frame_id = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frame = cv2.flip(frame, 1)          # espelho (visao selfie)
        h, w = frame.shape[:2]
        cx, cy = w / 2, h / 2

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        res = landmarker.detect_for_video(mp_image, frame_id * 33)
        frame_id += 1

        # Zonas (desenha a maior por baixo).
        caixa_zona(frame, cx, cy, *ZONA_LEVE, w, h, AMARELO)
        caixa_zona(frame, cx, cy, *ZONA_ESTAVEL, w, h, VERDE)
        cv2.circle(frame, (int(cx), int(cy)), 4, BRANCO, -1)   # centro do quadro

        textos = [("Atuacao de camera - rosto centralizado", 16, 14, BRANCO, 22, 2)]

        if res.face_landmarks:
            lm = res.face_landmarks[0]
            fx, fy, (bx1, by1, bx2, by2) = centro_do_rosto(lm, w, h)
            cv2.rectangle(frame, (int(bx1), int(by1)), (int(bx2), int(by2)), AZUL, 2)
            cv2.circle(frame, (int(fx), int(fy)), 6, AZUL, -1)

            nivel, direcao, texto = classificar(fx, fy, cx, cy, w, h)
            cor = (VERDE, AMARELO, VERMELHO)[nivel]

            if nivel > 0:
                seta(frame, cx, cy, fx, fy, cor)
                tocar("forte" if nivel == 2 else "leve")

            # faixa de status embaixo
            cv2.rectangle(frame, (0, h - 60), (w, h), (20, 16, 12), -1)
            textos.append((texto, 20, h - 48, cor, 28, 2))
        else:
            cv2.rectangle(frame, (0, h - 60), (w, h), (20, 16, 12), -1)
            textos.append(("Nenhum rosto detectado", 20, h - 48, BRANCO, 26, 2))

        frame = desenhar_textos(frame, textos)
        cv2.imshow("Atuacao de camera", frame)
        if cv2.waitKey(1) & 0xFF in (27, ord("q")):
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
