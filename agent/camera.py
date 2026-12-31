"""Uma thread por camera: le o RTSP, detecta movimento, le placas e gera eventos (entrada/saida)."""
from __future__ import annotations

import base64
import logging
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

import cv2

from . import config
from .logic import Reading, TrackManager

log = logging.getLogger("camera")

MOTION_THRESHOLD = 2.5   # diferenca media de brilho (0-255) entre quadros reduzidos
MOTION_HOLD_S = 4.0      # depois do ultimo movimento, continua lendo placas por este tempo
IDLE_INTERVAL_S = 1.0    # sem movimento: so olha 1 quadro por segundo (CPU quase zero)


def mascarar(url: str) -> str:
    try:
        u = urlsplit(url)
        return f"{u.scheme}://{u.hostname}:{u.port or 554}"
    except Exception:  # noqa: BLE001
        return "rtsp://(endereco invalido)"


def sinal(cam: dict) -> str:
    """Muda quando a configuracao da camera muda (o gerenciador reinicia o worker)."""
    g = cam.get("gate", {})
    return repr((cam.get("rtsp_url"), cam.get("role"), sorted(g.items())))


class CameraWorker(threading.Thread):
    def __init__(self, cam: dict, engine, queue):
        super().__init__(daemon=True, name=f"cam-{cam['id'][:8]}")
        self.cam, self.engine, self.queue = cam, engine, queue
        self.stop_event = threading.Event()
        # arquivo de video (autoteste) e lido no ritmo normal; camera real (rtsp/http) ja chega em tempo real
        self.live = str(cam.get("rtsp_url", "")).lower().startswith(("rtsp://", "rtsps://", "http://", "https://"))
        self.status = {"online": False, "fps": 0.0, "error": "iniciando"}
        g = cam.get("gate", {})
        self.fps = max(1, int(g.get("fps", 4)))
        self.roi = g.get("roi")
        self.tm = TrackManager(min_conf=float(g.get("min_conf", 0.6)), cooldown_s=float(g.get("cooldown_s", 60)), entrada_when=g.get("entrada_when", "approaching"))

    def stop(self) -> None:
        self.stop_event.set()

    # -- laco principal com reconexao ------------------------------------------------------
    def run(self) -> None:
        espera = 2
        log.info("[%s] iniciando em %s", self.cam["name"], mascarar(self.cam["rtsp_url"]))
        while not self.stop_event.is_set():
            cap = cv2.VideoCapture(self.cam["rtsp_url"], cv2.CAP_FFMPEG)
            if not cap.isOpened():
                self.status = {"online": False, "fps": 0.0, "error": "nao foi possivel abrir o video (confira IP, usuario e chave)"}
                log.warning("[%s] %s", self.cam["name"], self.status["error"])
                cap.release()
                self.stop_event.wait(espera)
                espera = min(60, espera * 2)
                continue
            espera = 2
            try:
                self._laco(cap)
            except Exception as e:  # noqa: BLE001
                self.status = {"online": False, "fps": 0.0, "error": str(e)[:150]}
                log.warning("[%s] video interrompido: %s", self.cam["name"], e)
            finally:
                cap.release()
                self._emitir(self.tm.finalize(time.time(), force=True))
            self.stop_event.wait(2)

    def _laco(self, cap) -> None:
        ultimo_mov, anterior, ultimo_proc = 0.0, None, 0.0
        janela, processados = time.time(), 0
        while not self.stop_event.is_set():
            if not self.live:
                time.sleep(1.0 / (cap.get(cv2.CAP_PROP_FPS) or 10))
            if not cap.grab():
                raise RuntimeError("camera parou de enviar imagem")
            agora = time.time()
            ativo = agora - ultimo_mov < MOTION_HOLD_S
            if agora - ultimo_proc < (1.0 / self.fps if ativo else IDLE_INTERVAL_S):
                continue
            ok, quadro = cap.retrieve()
            if not ok or quadro is None:
                continue
            ultimo_proc = agora
            processados += 1

            pequeno = cv2.cvtColor(cv2.resize(quadro, (160, 90)), cv2.COLOR_BGR2GRAY)
            if anterior is not None and float(cv2.absdiff(pequeno, anterior).mean()) > MOTION_THRESHOLD:
                ultimo_mov, ativo = agora, True
            anterior = pequeno

            if ativo:
                self._ler(quadro, agora)
            self._emitir(self.tm.finalize(agora))

            if agora - janela >= 10:
                self.status = {"online": True, "fps": round(processados / (agora - janela), 2), "error": None}
                janela, processados = agora, 0
            elif not self.status.get("online"):
                self.status = {"online": True, "fps": 0.0, "error": None}

    # -- leitura de placas ------------------------------------------------------------------
    def _ler(self, quadro, t: float) -> None:
        h, w = quadro.shape[:2]
        x0 = y0 = 0
        area = quadro
        if self.roi:
            rx, ry, rw, rh = self.roi
            x0, y0 = int(rx * w), int(ry * h)
            area = quadro[y0:y0 + max(32, int(rh * h)), x0:x0 + max(32, int(rw * w))]
        leituras = []
        for texto, conf, (x1, y1, x2, y2) in self.engine.read(area):
            gx1, gy1, gx2, gy2 = x1 + x0, y1 + y0, x2 + x0, y2 + y0
            mx, my = int((gx2 - gx1) * 0.25), int((gy2 - gy1) * 0.4)
            recorte = quadro[max(0, gy1 - my):min(h, gy2 + my), max(0, gx1 - mx):min(w, gx2 + mx)].copy()
            leituras.append(Reading(t=t, text=texto, conf=conf, cx=(gx1 + gx2) / 2 / w, cy=(gy1 + gy2) / 2 / h, w=(gx2 - gx1) / w, crop=recorte))
        if leituras:
            self.tm.update(t, leituras)

    def _emitir(self, eventos: list) -> None:
        for ev in eventos:
            snap = None
            crop = ev.pop("crop", None)
            if crop is not None and crop.size:
                ch, cw = crop.shape[:2]
                if cw > config.SNAPSHOT_MAX_W:
                    crop = cv2.resize(crop, (config.SNAPSHOT_MAX_W, int(ch * config.SNAPSHOT_MAX_W / cw)))
                ok, buf = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 72])
                if ok and len(buf) < 140_000:
                    snap = base64.b64encode(buf.tobytes()).decode()
            payload = {
                "camera_id": self.cam["id"],
                "client_event_id": ev["client_event_id"],
                "detected_at": datetime.fromtimestamp(ev.pop("detected_at_epoch"), timezone.utc).isoformat(),
                "direction": ev["direction"],
                "candidates": ev["candidates"],
            }
            if snap:
                payload["snapshot_b64"] = snap
            self.queue.put(payload)
            log.info("[%s] %s %s (conf %.2f)", self.cam["name"], payload["direction"], ev["candidates"][0]["plate"], ev["candidates"][0]["conf"])
