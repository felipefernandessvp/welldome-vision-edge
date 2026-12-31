"""Motor de leitura de placas (fast-alpr: detector de placa YOLOv9 + OCR, ambos ONNX e gratuitos)."""
from __future__ import annotations

import logging
import threading

from . import config

log = logging.getLogger("engine")


class Engine:
    """Carrega os modelos uma vez e atende todas as cameras do agente (uma leitura por vez)."""

    def __init__(self):
        from fast_alpr import ALPR  # import tardio: os testes de logica nao precisam dos modelos

        self._alpr = ALPR(detector_model=config.DETECTOR_MODEL, ocr_model=config.OCR_MODEL)
        self._lock = threading.Lock()
        log.info("modelos carregados (%s + %s)", config.DETECTOR_MODEL, config.OCR_MODEL)

    def read(self, frame_bgr):
        """Devolve [(texto, confianca 0..1, (x1, y1, x2, y2))] em pixels do quadro recebido."""
        with self._lock:
            resultados = self._alpr.predict(frame_bgr)
        saida = []
        for r in resultados:
            if r.ocr is None or not r.ocr.text:
                continue
            c = r.ocr.confidence
            if isinstance(c, (list, tuple)):
                c = sum(c) / len(c) if c else 0.0
            bb = r.detection.bounding_box
            det = float(getattr(r.detection, "confidence", 1.0) or 1.0)
            saida.append((r.ocr.text, float(c) * (0.5 + 0.5 * det), (int(bb.x1), int(bb.y1), int(bb.x2), int(bb.y2))))
        return saida
