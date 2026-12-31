"""Logica pura do agente (sem camera, sem rede, sem modelo): placas, trilhas, consenso e sentido.

Tudo aqui e testavel offline (tests/test_logic.py).
"""
from __future__ import annotations

import re
import statistics
import uuid
from collections import defaultdict
from dataclasses import dataclass, field

PLATE_RE = re.compile(r"^[A-Z]{3}[0-9][A-Z0-9][0-9]{2}$")
TO_LETTER = {"0": "O", "1": "I", "2": "Z", "4": "A", "5": "S", "6": "G", "7": "T", "8": "B"}
TO_DIGIT = {"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "Z": "2", "A": "4", "S": "5", "G": "6", "T": "7", "B": "8"}

ENTRADA_WHEN = ("approaching", "receding", "left_to_right", "right_to_left", "top_to_bottom", "bottom_to_top")


def norm(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(text or "").upper())


def fix_format(p: str) -> str:
    """Formato brasileiro LLL N A NN: corrige so os caracteres que violam o formato (O/0, I/1, B/8...)."""
    if len(p) != 7:
        return p
    out = []
    for i, c in enumerate(p):
        if i <= 2 and c.isdigit():
            c = TO_LETTER.get(c, c)
        elif (i == 3 or i >= 5) and c.isalpha():
            c = TO_DIGIT.get(c, c)
        out.append(c)
    return "".join(out)


def is_plate(text: str) -> bool:
    return bool(PLATE_RE.match(fix_format(norm(text))))


@dataclass
class Reading:
    t: float
    text: str  # normalizado e corrigido por formato
    conf: float
    cx: float  # centro da placa, 0..1 (largura/altura do quadro)
    cy: float
    w: float  # largura da placa, 0..1
    crop: object = None  # recorte (imagem) para o snapshot


@dataclass
class Track:
    id: str
    readings: list = field(default_factory=list)
    first_t: float = 0.0
    last_t: float = 0.0

    def add(self, r: Reading) -> None:
        if not self.readings:
            self.first_t = r.t
        self.readings.append(r)
        self.last_t = r.t

    @property
    def last(self) -> Reading:
        return self.readings[-1]

    def consensus(self):
        """Voto ponderado posicao a posicao entre as leituras de 7 caracteres.
        Devolve (placa, confianca_media, candidatos[{plate, conf}])."""
        lidas = [r for r in self.readings if len(r.text) == 7]
        if not lidas:
            return None, 0.0, []
        votos = [defaultdict(float) for _ in range(7)]
        for r in lidas:
            for i, ch in enumerate(r.text):
                votos[i][ch] += max(r.conf, 0.01)
        voto = fix_format("".join(max(v, key=v.get) for v in votos))
        soma = defaultdict(float)
        for r in lidas:
            soma[r.text] += r.conf
        cand = [{"plate": voto, "conf": round(min(1.0, sum(r.conf for r in lidas) / len(lidas)), 3)}]
        for texto, _ in sorted(soma.items(), key=lambda kv: -kv[1]):
            if texto != voto and len(cand) < 4:
                melhor = max(r.conf for r in lidas if r.text == texto)
                cand.append({"plate": texto, "conf": round(melhor, 3)})
        return voto, cand[0]["conf"], cand

    def best_crop(self):
        com = [r for r in self.readings if r.crop is not None]
        return max(com, key=lambda r: r.conf).crop if com else None

    def direction(self, entrada_when: str) -> str:
        """'entrada' | 'saida' | 'indef', comparando o inicio e o fim da trilha."""
        if len(self.readings) < 3:
            return "indef"
        k = max(1, min(3, len(self.readings) // 3))
        ini, fim = self.readings[:k], self.readings[-k:]
        med = statistics.median
        mov = None
        if entrada_when in ("approaching", "receding"):
            ratio = med([r.w for r in fim]) / max(med([r.w for r in ini]), 1e-6)
            if ratio >= 1.15:
                mov = "approaching"
            elif ratio <= 0.87:
                mov = "receding"
        else:
            dx = med([r.cx for r in fim]) - med([r.cx for r in ini])
            dy = med([r.cy for r in fim]) - med([r.cy for r in ini])
            if abs(dx) >= abs(dy) and abs(dx) >= 0.12:
                mov = "left_to_right" if dx > 0 else "right_to_left"
            elif abs(dy) > abs(dx) and abs(dy) >= 0.12:
                mov = "top_to_bottom" if dy > 0 else "bottom_to_top"
        if mov is None:
            return "indef"
        return "entrada" if mov == entrada_when else "saida"


def _same(a: str, b: str) -> bool:
    return len(a) == len(b) and sum(x == y for x, y in zip(a, b)) >= max(4, len(a) - 3)


class TrackManager:
    """Agrupa leituras em trilhas (um carro = uma trilha) e fecha a trilha quando o carro some do quadro."""

    def __init__(self, gap_s: float = 2.5, min_conf: float = 0.6, cooldown_s: float = 60.0, entrada_when: str = "approaching"):
        self.gap_s, self.min_conf, self.cooldown_s, self.entrada_when = gap_s, min_conf, cooldown_s, entrada_when
        self.open: list[Track] = []
        self._emitidos: dict[tuple, float] = {}

    def update(self, t: float, deteccoes: list) -> None:
        for r in deteccoes:
            r.text = fix_format(norm(r.text))
            alvo = None
            for tr in self.open:
                if t - tr.last_t > self.gap_s:
                    continue
                perto = abs(tr.last.cx - r.cx) < 0.2 and abs(tr.last.cy - r.cy) < 0.25
                if perto or _same(tr.last.text, r.text):
                    alvo = tr
                    break
            if alvo is None:
                alvo = Track(id=str(uuid.uuid4()))
                self.open.append(alvo)
            alvo.add(r)

    def finalize(self, t: float, force: bool = False) -> list:
        """Fecha trilhas paradas ha mais de gap_s e devolve os eventos prontos para enviar."""
        eventos, restantes = [], []
        for tr in self.open:
            if not force and t - tr.last_t <= self.gap_s:
                restantes.append(tr)
                continue
            ev = self._evento(tr, t)
            if ev:
                eventos.append(ev)
        self.open = restantes
        return eventos

    def _evento(self, tr: Track, t: float):
        placa, conf, cand = tr.consensus()
        if not placa or not PLATE_RE.match(placa):
            return None
        valid = [r for r in tr.readings if PLATE_RE.match(r.text)]
        if conf < self.min_conf or (len(valid) < 2 and conf < 0.85):
            return None
        sentido = tr.direction(self.entrada_when)
        chave = (placa, sentido)
        if t - self._emitidos.get(chave, -1e9) < self.cooldown_s:
            return None
        self._emitidos[chave] = t
        if len(self._emitidos) > 500:
            self._emitidos = {k: v for k, v in self._emitidos.items() if t - v < self.cooldown_s}
        return {
            "client_event_id": str(uuid.uuid4()),
            "detected_at_epoch": tr.last_t,
            "direction": sentido,
            "candidates": cand,
            "crop": tr.best_crop(),
        }
