"""Comunicacao com o Welldome: pareamento, configuracao, heartbeat e fila de eventos (offline-first)."""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time

import requests

from . import config

log = logging.getLogger("cloud")


class Unauthorized(Exception):
    """Token revogado ou invalido: o agente precisa ser pareado de novo."""


class Cloud:
    def __init__(self, token: str | None = None):
        self.token = token
        self.s = requests.Session()
        self.s.headers["User-Agent"] = f"welldome-vision-edge/{config.VERSION}"

    def _h(self):
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    def pair(self, code: str, host: dict) -> str:
        r = self.s.post(f"{config.EDGE_API}/pair", json={"code": code, "version": config.VERSION, "host": host}, timeout=config.HTTP_TIMEOUT_S)
        if r.status_code != 200:
            raise RuntimeError(r.json().get("message", f"HTTP {r.status_code}") if r.headers.get("content-type", "").startswith("application/json") else f"HTTP {r.status_code}")
        self.token = r.json()["token"]
        return self.token

    def config(self, etag: str | None):
        h = self._h()
        if etag:
            h["If-None-Match"] = etag
        r = self.s.get(f"{config.EDGE_API}/config", headers=h, timeout=config.HTTP_TIMEOUT_S)
        if r.status_code == 401:
            raise Unauthorized()
        if r.status_code == 304:
            return None, etag
        r.raise_for_status()
        return r.json().get("cameras", []), r.headers.get("ETag")

    def heartbeat(self, payload: dict) -> None:
        r = self.s.post(f"{config.EDGE_API}/heartbeat", json=payload, headers=self._h(), timeout=config.HTTP_TIMEOUT_S)
        if r.status_code == 401:
            raise Unauthorized()
        r.raise_for_status()

    def send_event(self, payload: dict) -> str:
        """'ok' | 'retry' (tentar depois) | 'drop' (evento invalido, nao adianta reenviar)."""
        try:
            r = self.s.post(f"{config.EDGE_API}/events", json=payload, headers=self._h(), timeout=config.HTTP_TIMEOUT_S)
        except requests.RequestException as e:
            log.warning("sem conexao para enviar evento: %s", e)
            return "retry"
        if r.status_code == 401:
            raise Unauthorized()
        if r.status_code == 200:
            return "ok"
        if r.status_code in (408, 425, 429) or r.status_code >= 500:
            return "retry"
        log.warning("evento recusado (%s): %s", r.status_code, r.text[:200])
        return "drop"


class EventQueue:
    """Fila em disco (SQLite): se a internet cair, os eventos esperam e sao enviados depois (idempotente)."""

    def __init__(self, path: str):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        with self.lock:
            self.db.execute("CREATE TABLE IF NOT EXISTS fila (id TEXT PRIMARY KEY, criado REAL, payload TEXT)")
            self.db.commit()

    def put(self, payload: dict) -> None:
        with self.lock:
            self.db.execute("INSERT OR IGNORE INTO fila (id, criado, payload) VALUES (?,?,?)", (payload["client_event_id"], time.time(), json.dumps(payload)))
            self.db.commit()

    def flush(self, cloud: Cloud, max_n: int = 20) -> int:
        enviados = 0
        with self.lock:
            linhas = self.db.execute("SELECT id, criado, payload FROM fila ORDER BY criado LIMIT ?", (max_n,)).fetchall()
        for id_, criado, payload in linhas:
            if time.time() - criado > config.EVENT_MAX_AGE_S:
                self._del(id_)
                continue
            res = cloud.send_event(json.loads(payload))
            if res in ("ok", "drop"):
                self._del(id_)
                enviados += res == "ok"
            else:
                break  # sem rede: tenta de novo no proximo ciclo, mantendo a ordem
        return enviados

    def _del(self, id_: str) -> None:
        with self.lock:
            self.db.execute("DELETE FROM fila WHERE id = ?", (id_,))
            self.db.commit()

    def pending(self) -> int:
        with self.lock:
            return self.db.execute("SELECT count(*) FROM fila").fetchone()[0]
