# Per-container GPU exporter: needs nvidia-smi (NVIDIA runtime) and host PID + Docker socket.
FROM nvidia/cuda:12.0.0-runtime-ubuntu22.04

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-pip \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip3 install --no-cache-dir -r requirements.txt
COPY exporter.py .

ENV EXPORTER_PORT=9450
EXPOSE 9450
ENTRYPOINT ["python3", "exporter.py"]
