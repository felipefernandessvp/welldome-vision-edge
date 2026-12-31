"""Agente Welldome Vision (roda na rede da oficina): pareia, busca as cameras no Welldome e envia so eventos."""
from __future__ import annotations

import argparse
import json
import logging
import logging.handlers
import os
import platform
import signal
import sys
import threading
import time

from . import config
from .camera import CameraWorker, sinal
from .cloud import Cloud, EventQueue, Unauthorized

log = logging.getLogger("agent")
TOKEN_FILE = os.path.join(config.DATA_DIR, "agent.json")


def host_info() -> dict:
    return {"os": f"{platform.system()} {platform.release()}", "python": platform.python_version(), "cpus": os.cpu_count()}


def carregar_token() -> str | None:
    try:
        with open(TOKEN_FILE, encoding="utf-8") as f:
            return json.load(f).get("token")
    except (OSError, ValueError):
        return None


def parear(cloud: Cloud) -> str:
    """Primeira execucao: troca o codigo gerado no painel por um token que fica guardado em /data."""
    while True:
        if config.PAIR_CODE:
            try:
                token = cloud.pair(config.PAIR_CODE, host_info())
                os.makedirs(config.DATA_DIR, exist_ok=True)
                with open(TOKEN_FILE, "w", encoding="utf-8") as f:
                    json.dump({"token": token}, f)
                try:
                    os.chmod(TOKEN_FILE, 0o600)
                except OSError:
                    pass
                log.info("agente pareado com sucesso")
                return token
            except Exception as e:  # noqa: BLE001
                log.error("pareamento falhou: %s", e)
        else:
            log.error("agente ainda nao pareado: gere um codigo no painel (Oficina > Cameras) e inicie com PAIR_CODE=<codigo>")
        time.sleep(30)


def configurar_log() -> None:
    handlers = [logging.StreamHandler()]
    if config.LOG_FILE:
        os.makedirs(os.path.dirname(config.LOG_FILE), exist_ok=True)
        handlers.append(logging.handlers.RotatingFileHandler(config.LOG_FILE, maxBytes=3_000_000, backupCount=3, encoding="utf-8"))
    logging.basicConfig(level=config.LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s", handlers=handlers)


def parear_agora(codigo: str) -> int:
    """Uso do instalador: troca o codigo por um token, guarda em DATA_DIR e sai (0 = ok). A mensagem fica em pair_result.txt."""
    resultado = os.path.join(config.DATA_DIR, "pair_result.txt")
    os.makedirs(config.DATA_DIR, exist_ok=True)
    try:
        token = Cloud().pair(codigo.strip(), host_info())
        with open(TOKEN_FILE, "w", encoding="utf-8") as f:
            json.dump({"token": token}, f)
        msg, rc = "ok", 0
    except Exception as e:  # noqa: BLE001
        msg, rc = str(e) or "falha ao conectar", 1
    with open(resultado, "w", encoding="utf-8") as f:
        f.write(msg)
    print(msg)
    return rc


def main() -> None:
    ap = argparse.ArgumentParser(prog="welldome-vision")
    ap.add_argument("--pair", metavar="CODIGO", help="parear com o codigo gerado no painel e sair")
    ap.add_argument("--version", action="store_true")
    args = ap.parse_args()
    if args.version:
        print(config.VERSION)
        sys.exit(0)
    if args.pair:
        sys.exit(parear_agora(args.pair))
    configurar_log()
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())

    cloud = Cloud(carregar_token())
    if not cloud.token:
        cloud.token = parear(cloud)
    fila = EventQueue(os.path.join(config.DATA_DIR, "fila.db"))

    from .engine import Engine  # carrega os modelos so depois do pareamento

    engine = Engine()
    workers: dict[str, tuple[CameraWorker, str]] = {}
    etag, proximo_cfg, proximo_hb = None, 0.0, 0.0
    log.info("agente %s iniciado | API %s", config.VERSION, config.EDGE_API)

    while not stop.is_set():
        agora = time.time()
        try:
            if agora >= proximo_cfg:
                cams, etag = cloud.config(etag)
                proximo_cfg = agora + 60
                if cams is not None:
                    novos = {c["id"]: c for c in cams if c.get("role") == "entrada"}
                    for cid in list(workers):
                        w, ass = workers[cid]
                        if cid not in novos or sinal(novos[cid]) != ass:
                            w.stop()
                            del workers[cid]
                    for cid, c in novos.items():
                        if cid not in workers:
                            w = CameraWorker(c, engine, fila)
                            w.start()
                            workers[cid] = (w, sinal(c))
                    log.info("%d camera(s) ativa(s)", len(workers))
            if agora >= proximo_hb:
                cloud.heartbeat({"version": config.VERSION, "host": host_info(),
                                 "cameras": [{"id": cid, **w.status} for cid, (w, _) in workers.items()]})
                proximo_hb = agora + 60
            fila.flush(cloud)
        except Unauthorized:
            log.error("token recusado (agente removido no painel?). Gere um novo codigo e reinicie com PAIR_CODE.")
            try:
                os.remove(TOKEN_FILE)
            except OSError:
                pass
            break
        except Exception as e:  # noqa: BLE001  (sem internet etc.: segue lendo placas e tenta de novo)
            log.warning("sem contato com o Welldome: %s", e)
            proximo_cfg = proximo_hb = time.time() + 15
        stop.wait(5)

    for w, _ in workers.values():
        w.stop()
    log.info("agente encerrado")
    sys.exit(0)


if __name__ == "__main__":
    main()
