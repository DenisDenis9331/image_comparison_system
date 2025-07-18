# Система сравнения изображений

Небольшая система для извлечения признаков из изображений, хранения их в Milvus и быстрого поиска похожих картинок с опциональным гибридным анализом.

## Быстрый старт

**1. В одной вкладке терминала — запуск всех сервисов:**
```bash
git clone <repo_url>
cd image_comparison_system
docker-compose up --build -d
```

**2. Во второй вкладке терминала — работа с клиентом:**
```bash
cd image_comparison_system
python3 -m venv venv
source venv/bin/activate
pip install -r python-service/requirements.txt
python3 test_client.py
```

## Рекомендуемый порядок работы (последние эксперименты были здесь)

1. **Сначала загрузите все изображения в систему:**
   ```bash
   batch <папка_с_изображениями>
   ```
   Это проиндексирует все изображения в Milvus и подготовит их к поиску.

2. **Затем запускайте гибридный анализ для сравнения:**
   ```bash
   hybrid_batch <папка_с_изображениями> [имя_отчёта.csv]
   ```
   Гибридный анализ сначала ищет похожие изображения через Milvus, а затем для лучших пар выполняет детальное сравнение с помощью Python-сервиса. Итоговый отчёт сохраняется в CSV.

## Доступные команды в клиенте

- upload `<путь>`  
  Загрузить одно изображение и проиндексировать в Milvus.

- batch `<папка>`  
  Пакетно загрузить все изображения из папки.

- search `<путь>`  
  Найти N наиболее похожих изображений.

- compare `<путь1>` `<путь2>`  
  Сравнить две картинки и получить коэффициент сходства.

- stats  
  Вывести статистику по коллекции в Milvus.

- report_csv `<папка>` `[out.csv]`  
  Сохранить отчёт о похожести всех пар в CSV.

- report `<папка>`  
  Краткий отчёт в консоль.

- hybrid_batch `<папка>` `[out.csv]`  
  Гибридный анализ: Milvus + детальное сравнение.

- drop_collection  
  Удалить коллекцию в Milvus (например, при смене размерности векторов).

- exit  
  Выход из клиента.

## Переменные окружения

- `VECTOR_DIMENSION` (по умолчанию `2048`)  
  Размерность векторов признаков.

- `MILVUS_HOST` / `MILVUS_PORT`  
  Адрес Milvus (по умолчанию `localhost:19530`).

- `GRPC_PORT`  
  Порт Go-сервиса (по умолчанию `8080`).

- `PYTHON_SERVICE_ADDR`  
  Адрес Python-сервиса (по умолчанию `localhost:8081`).

## Регенерация protobuf

Если меняете `.proto`:

```bash
# Go-стабы
cd go-service
protoc --go_out=. --go-grpc_out=. proto/image_service.proto

# Python-клиент
cd ../
rm -rf client_proto
mkdir client_proto
python -m grpc_tools.protoc \
  --proto_path=go-service/proto \
  --python_out=client_proto \
  --grpc_python_out=client_proto \
  go-service/proto/image_service.proto
python -m grpc_tools.protoc \
  --proto_path=python-service/proto \
  --python_out=client_proto \
  --grpc_python_out=client_proto \
  python-service/proto/feature_service.proto
```

После перегенерации перезапустите сервисы:
```bash
docker-compose down && docker-compose up --

---
## TODO

- Перейти на ONNX для извлечения признаков прямо в Go-сервисе
- Избавиться от отдельного Python-сервиса для ускорения и упрощения архитектуры