"""Autoteste do agente, sem camera nem internet.

  python -m tools.selftest                 -> gera um video sintetico (placa se aproximando) e roda o CameraWorker real
  python -m tools.selftest --image foto.jpg -> le as placas de uma foto sua (para conferir o OCR com placas de verdade)
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import tempfile
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agent.camera import CameraWorker  # noqa: E402
from agent.engine import Engine  # noqa: E402


def desenhar_placa(texto: str, largura: int):
    h = int(largura * 0.32)
    img = np.full((h, largura, 3), 255, np.uint8)
    cv2.rectangle(img, (0, 0), (largura - 1, h - 1), (0, 0, 0), max(2, largura // 55))
    cv2.rectangle(img, (0, 0), (largura - 1, int(h * 0.2)), (150, 60, 0), -1)  # faixa azul (Mercosul)
    (tw, _), _ = cv2.getTextSize(texto, cv2.FONT_HERSHEY_DUPLEX, 1, 2)
    esc = largura * 0.84 / tw
    cv2.putText(img, texto, (int(largura * 0.08), int(h * 0.86)), cv2.FONT_HERSHEY_DUPLEX, esc, (20, 20, 20), max(2, int(esc * 2.2)), cv2.LINE_AA)
    return img


def gerar_video(caminho: str, texto: str, fps: int = 10) -> None:
    W, H = 1280, 720
    rng = np.random.default_rng(1)
    fundo = (rng.integers(90, 130, (H, W, 1)) * np.ones((1, 1, 3))).astype(np.uint8)
    cv2.rectangle(fundo, (0, int(H * 0.55)), (W, H), (70, 70, 70), -1)
    out = cv2.VideoWriter(caminho, cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
    for i in range(12):  # portao vazio (sem movimento)
        out.write(fundo)
    n = 36
    for i in range(n):  # carro (placa) se aproxima: 150 px -> 360 px de largura
        quadro = fundo.copy()
        lw = int(150 + 210 * i / (n - 1))
        placa = desenhar_placa(texto, lw)
        ph, pw = placa.shape[:2]
        x, y = W // 2 - pw // 2, int(H * 0.45 + i * 3)
        carro = (int(x - pw * 0.6), int(y - ph * 3), int(x + pw * 1.6), int(y + ph * 1.6))
        cv2.rectangle(quadro, carro[:2], carro[2:], (40, 40, 160), -1)
        quadro[y:y + ph, x:x + pw] = placa
        out.write(quadro)
    for i in range(30):  # carro parado
        out.write(quadro)
    for i in range(30):  # sai de cena
        out.write(fundo)
    out.release()


class FilaFalsa:
    def __init__(self):
        self.eventos = []

    def put(self, payload):
        self.eventos.append(payload)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image")
    ap.add_argument("--plate", default="ABC1D23")
    a = ap.parse_args()
    logging.basicConfig(level="INFO", format="%(levelname)s %(name)s: %(message)s")
    engine = Engine()

    if a.image:
        quadro = cv2.imread(a.image)
        if quadro is None:
            print("nao consegui abrir a imagem")
            return 2
        for texto, conf, bb in engine.read(quadro):
            print(f"placa lida: {texto}  confianca={conf:.2f}  caixa={bb}")
        return 0

    with tempfile.TemporaryDirectory() as d:
        caminho = os.path.join(d, "teste.mp4")
        gerar_video(caminho, a.plate)
        fila = FilaFalsa()
        cam = {"id": "00000000-0000-4000-8000-000000000001", "name": "autoteste", "rtsp_url": caminho,
               "gate": {"entrada_when": "approaching", "min_conf": 0.4, "cooldown_s": 60, "fps": 5}}
        w = CameraWorker(cam, engine, fila)
        w.start()
        fim = time.time() + 120
        while time.time() < fim and not fila.eventos:
            time.sleep(0.5)
        w.stop()
        w.join(timeout=5)
    if not fila.eventos:
        print("FALHA: nenhum evento gerado (o OCR nao conseguiu ler a placa sintetica)")
        return 1
    ev = fila.eventos[0]
    print("evento:", {k: v for k, v in ev.items() if k != "snapshot_b64"}, "| foto:", "sim" if ev.get("snapshot_b64") else "nao")
    lida = ev["candidates"][0]["plate"]
    print("OK placa lida =", lida, "| sentido =", ev["direction"])
    return 0 if (lida == a.plate and ev["direction"] == "entrada") else 1


if __name__ == "__main__":
    sys.exit(main())
