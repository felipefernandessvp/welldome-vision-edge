"""Configuracao do agente (variaveis de ambiente)."""
import os

VERSION = os.getenv("VISION_VERSION", "1.1.0")
API_URL = os.getenv("WELLDOME_API", "https://api.welldome.pro").rstrip("/")
EDGE_API = f"{API_URL}/api/vision-edge"
DATA_DIR = os.getenv("DATA_DIR", "/data")
PAIR_CODE = os.getenv("PAIR_CODE", "").strip()
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
LOG_FILE = os.getenv("LOG_FILE", "").strip()  # instalador Windows: grava o log em arquivo (com rotacao)

# modelos (ONNX, gratuitos, licenca MIT/Apache) - baixados na construcao da imagem
DETECTOR_MODEL = os.getenv("ALPR_DETECTOR", "yolo-v9-t-384-license-plate-end2end")
OCR_MODEL = os.getenv("ALPR_OCR", "cct-xs-v1-global-model")

HTTP_TIMEOUT_S = 15
EVENT_MAX_AGE_S = 48 * 3600  # evento que nao conseguiu ser enviado em 48 h e descartado
SNAPSHOT_MAX_W = 360
