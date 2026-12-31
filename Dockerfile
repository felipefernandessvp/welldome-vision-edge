FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    OPENCV_FFMPEG_CAPTURE_OPTIONS="rtsp_transport;tcp|stimeout;8000000"

RUN apt-get update \
    && apt-get install -y --no-install-recommends libglib2.0-0 libgl1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# baixa os modelos (gratuitos, ONNX) na construcao: depois disso o agente nao depende de nenhum site externo
ARG ALPR_DETECTOR=yolo-v9-t-384-license-plate-end2end
ARG ALPR_OCR=cct-xs-v1-global-model
RUN python -c "from fast_alpr import ALPR; ALPR(detector_model='${ALPR_DETECTOR}', ocr_model='${ALPR_OCR}')"

ARG VISION_VERSION=1.1.0
ENV VISION_VERSION=$VISION_VERSION

COPY agent ./agent
COPY tests ./tests
COPY tools ./tools

VOLUME /data
CMD ["python", "-m", "agent.main"]
