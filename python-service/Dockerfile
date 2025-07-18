FROM python:3.9.23-slim

WORKDIR /app

# Устанавливаем системные зависимости с повтором попыток
RUN apt-get clean && \
    apt-get update --fix-missing || true && \
    apt-get install -y --no-install-recommends gnupg && \
    apt-key adv --keyserver keyserver.ubuntu.com --recv-keys 605C66F00D6C9793 && \
    apt-get update --fix-missing && \
    apt-get install -y --no-install-recommends \
    gcc \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender-dev \
    libgomp1 \
    libgl1-mesa-glx \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# Копируем requirements и устанавливаем зависимости
COPY requirements.txt .
RUN pip install --no-cache-dir --timeout 300 -r requirements.txt

# Копируем протобуф файлы и генерируем код
COPY proto/ ./proto/
COPY generate_proto.py .
RUN python generate_proto.py

# Копируем остальной код
COPY . .

# Переменные окружения
ENV PYTHONPATH=/app
ENV GRPC_PORT=8081
ENV MAX_IMAGE_SIZE=52428800
ENV MAX_WORKERS=10

# Экспонируем порт
EXPOSE 8081

HEALTHCHECK --interval=30s --timeout=10s --start-period=30s --retries=3 \
    CMD python -c "import grpc; import feature_service_pb2_grpc; import feature_service_pb2; \
    try: \
        channel = grpc.insecure_channel('localhost:8081'); \
        stub = feature_service_pb2_grpc.FeatureServiceStub(channel); \
        response = stub.HealthCheck(feature_service_pb2.HealthRequest(), timeout=5); \
        exit(0 if response.status == 'healthy' else 1); \
    except Exception as e: \
        print(f'Health check failed: {e}'); \
        exit(1)"

# Запускаем gRPC сервер
CMD ["python", "main.py"]