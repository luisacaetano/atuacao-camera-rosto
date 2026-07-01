# Atuação de câmera — rosto centralizado

Exercício feito no mesmo estilo do DMS (OpenCV + MediaPipe FaceLandmarker + HUD via Pillow).

## O que faz
Detecta o rosto, calcula o **centro do rosto** e o compara com o **centro do quadro** usando duas zonas concêntricas:

| Zona | Situação | Indicação |
|------|----------|-----------|
| 🟢 Área estável (`ZONA_ESTAVEL`) | rosto centralizado | câmera parada |
| 🟡 Escape nível 1 (`ZONA_LEVE`) | saiu da estável | **MOVIMENTO LEVE** + direção |
| 🔴 Escape nível 2 (além do nível 1) | mais distante | **MOVIMENTO FORTE** + direção |

A direção (`cima/baixo/esquerda/direita` e combinações) aponta para onde o rosto está — ou seja, para onde a câmera deveria se mover para recentralizar. Uma seta é desenhada do centro do quadro até o rosto e há um "toque" sonoro escalonado (leve → forte), como no DMS.

## Como rodar
A venv do DMS já tem `cv2`, `mediapipe` e `PIL`:

```bash
cd ~/Desktop/atuacao-camera-rosto
~/Desktop/dms-monitoramento-motorista/venv/bin/python atuacao_camera.py
```

Saia com **ESC** ou **Q**.

## Ajustes
No topo de `atuacao_camera.py`:
- `ZONA_ESTAVEL` — meia-caixa da área estável (fração da metade do quadro).
- `ZONA_LEVE` — meia-caixa do escape nível 1; além dela é nível 2 (forte).
- `COOLDOWN_SOM` — intervalo mínimo entre toques sonoros.
