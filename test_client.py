import grpc
import os
import sys
import time
import csv
import json
import logging
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import ThreadPoolExecutor, as_completed

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Протобуф импорты
project_root = Path(__file__).parent
proto_path = project_root / 'client_proto'
sys.path.append(str(proto_path))
try:
    import image_service_pb2
    import image_service_pb2_grpc
    import feature_service_pb2
    import feature_service_pb2_grpc
except ImportError:
    logger.error("❌ Протобуф файлы клиента не найдены!")
    logger.info("Сгенерируйте Python protobuf файлы для клиента:")
    logger.info("   mkdir -p client_proto")
    logger.info("   python -m grpc_tools.protoc --proto_path=go-service/proto --python_out=client_proto --grpc_python_out=client_proto go-service/proto/image_service.proto")
    logger.info("   python -m grpc_tools.protoc --proto_path=python-service --python_out=client_proto --grpc_python_out=client_proto python-service/feature_service.proto")
    sys.exit(1)

def get_grpc_channel(host='localhost', port='8080'):
    return grpc.insecure_channel(f'{host}:{port}', options=[
        ('grpc.max_send_message_length', 50 * 1024 * 1024),
        ('grpc.max_receive_message_length', 50 * 1024 * 1024),
        ('grpc.keepalive_time_ms', 30000),
        ('grpc.keepalive_timeout_ms', 10000),
        ('grpc.keepalive_permit_without_calls', False),
    ])

def test_connection(channel):
    logger.info("🔍 Проверяем подключение к Go сервису...")
    stub = image_service_pb2_grpc.ImageServiceStub(channel)
    request = image_service_pb2.HealthCheckRequest()
    try:
        response = stub.HealthCheck(request, timeout=10)
        logger.info(f"✅ Go сервис работает: {response.status}")
        for service, status in response.services_status.items():
            logger.info(f"  📊 {service}: {status}")
        return True
    except Exception as e:
        logger.error(f"❌ Ошибка при проверке подключения: {e}")
        return False

def upload_image(image_path, channel):
    if not os.path.exists(image_path):
        logger.error(f"❌ Файл {image_path} не найден")
        return None
    stub = image_service_pb2_grpc.ImageServiceStub(channel)
    with open(image_path, 'rb') as f:
        image_data = f.read()
    filename = os.path.basename(image_path)
    request = image_service_pb2.IndexImageRequest(
        image_data=image_data,
        filename=filename,
        image_path=str(image_path)
    )
    try:
        response = stub.IndexImage(request, timeout=60)
        if response.success:
            logger.info(f"✅ Изображение {filename} загружено с ID: {response.id}")
            logger.debug(f"   📐 Размерность вектора: {response.feature_dim}")
            return response.id
        else:
            logger.error(f"❌ Ошибка загрузки {filename}: {response.error}")
            return None
    except Exception as e:
        logger.error(f"❌ Ошибка загрузки: {e}")
        return None

def search_similar(query_image_path, channel, limit=5, threshold=0.5):
    if not os.path.exists(query_image_path):
        logger.error(f"❌ Файл {query_image_path} не найден")
        return
    stub = image_service_pb2_grpc.ImageServiceStub(channel)
    with open(query_image_path, 'rb') as f:
        image_data = f.read()
    request = image_service_pb2.SearchSimilarRequest(
        image_data=image_data,
        filename=os.path.basename(query_image_path),
        limit=limit,
        threshold=threshold
    )
    try:
        response = stub.SearchSimilar(request, timeout=60)
        if response.success:
            logger.info(f"🔍 Найдено {response.results_count} похожих изображений:")
            for result in response.results:
                logger.info(f"  📁 {result.filename} (similarity: {result.similarity:.3f})")
        else:
            logger.error(f"❌ Ошибка поиска: {response.error}")
    except Exception as e:
        logger.error(f"❌ Ошибка поиска: {e}")

def compare_images(image1_path, image2_path, channel):
    if not os.path.exists(image1_path) or not os.path.exists(image2_path):
        logger.error("❌ Один из файлов не найден")
        return
    stub = image_service_pb2_grpc.ImageServiceStub(channel)
    with open(image1_path, 'rb') as f:
        image1_data = f.read()
    with open(image2_path, 'rb') as f:
        image2_data = f.read()
    request = image_service_pb2.CompareImagesRequest(
        image_data1=image1_data,
        image_data2=image2_data,
        filename1=os.path.basename(image1_path),
        filename2=os.path.basename(image2_path)
    )
    try:
        response = stub.CompareImages(request, timeout=60)
        if response.success:
            logger.info(f"🔍 Сравнение {response.filename1} vs {response.filename2}:")
            logger.info(f"   📊 Общая схожесть: {response.overall_similarity:.3f}")
            logger.info("   📈 Детальные оценки:")
            for method, score in response.detailed_scores.items():
                logger.info(f"      {method}: {score:.3f}")
        else:
            logger.error(f"❌ Ошибка сравнения: {response.error}")
    except Exception as e:
        logger.error(f"❌ Ошибка сравнения: {e}")

def batch_upload(images_folder, channel):
    image_extensions = {'jpg', 'jpeg', 'png', 'bmp', 'gif', 'webp'}
    images_folder = Path(images_folder)
    if not images_folder.exists():
        logger.error(f"❌ Папка {images_folder} не найдена")
        return
    image_files = []
    for ext in image_extensions:
        image_files.extend(images_folder.glob(f'*.{ext}'))
        image_files.extend(images_folder.glob(f'*.{ext.upper()}'))
    if not image_files:
        logger.error(f"❌ Изображения не найдены в {images_folder}")
        return
    logger.info(f"📁 Найдено {len(image_files)} изображений")

    total_processed = 0
    total_success = 0

    def process_image(img_path):
        nonlocal total_processed, total_success
        try:
            with open(img_path, 'rb') as f:
                image_data = f.read()
            if len(image_data) > 10 * 1024 * 1024:
                logger.warning(f"⚠️  Файл {img_path.name} слишком большой ({len(image_data) / 1024 / 1024:.1f}MB), пропускаем")
                return
            stub = image_service_pb2_grpc.ImageServiceStub(channel)
            request = image_service_pb2.IndexImageRequest(
                image_data=image_data,
                filename=img_path.name,
                image_path=str(img_path)
            )
            response = stub.IndexImage(request, timeout=120)
            if response.success:
                logger.info(f"✅ {img_path.name} загружен с ID: {response.id}")
                total_success += 1
            else:
                logger.error(f"❌ {img_path.name}: {response.error}")
            total_processed += 1
        except Exception as e:
            logger.error(f"❌ Ошибка обработки {img_path.name}: {e}")
            total_processed += 1

    with ThreadPoolExecutor(max_workers=4) as executor:
        list(executor.map(process_image, image_files))

    logger.info(f"📊 Итоговая статистика:")
    logger.info(f"   📁 Всего файлов: {len(image_files)}")
    logger.info(f"   📤 Обработано: {total_processed}")
    logger.info(f"   ✅ Успешно загружено: {total_success}")
    logger.info(f"   ❌ Ошибки: {total_processed - total_success}")

def get_stats(channel):
    stub = image_service_pb2_grpc.ImageServiceStub(channel)
    try:
        request = image_service_pb2.GetStatsRequest()
        response = stub.GetStats(request, timeout=10)
        if response.success:
            logger.info(f"📊 Статистика коллекции:")
            logger.info(f"   📁 Коллекция: {response.collection_name}")
            logger.info(f"   📈 Количество записей: {response.row_count}")
            if response.additional_stats:
                logger.info(f"   📋 Дополнительная информация:")
                for key, value in response.additional_stats.items():
                    logger.info(f"      {key}: {value}")
        else:
            logger.error(f"❌ Ошибка получения статистики: {response.error}")
    except Exception as e:
        logger.error(f"❌ Ошибка получения статистики: {e}")

def report_similarities_to_csv(images_folder, channel, csv_path="similarity_report.csv", limit=5, threshold=0.0):
    image_extensions = {'jpg', 'jpeg', 'png', 'bmp', 'gif', 'webp'}
    images_folder = Path(images_folder)
    image_files = []
    for ext in image_extensions:
        image_files.extend(images_folder.glob(f'*.{ext}'))
        image_files.extend(images_folder.glob(f'*.{ext.upper()}'))
    if not image_files:
        logger.error(f"❌ Изображения не найдены в {images_folder}")
        return
    logger.info(f"📝 Генерируем отчёт для {len(image_files)} изображений...")

    with open(csv_path, "w", newline="") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(["query_image", "similar_image", "similarity"])
        for img_path in image_files:
            logger.info(f"🔍 Обрабатываем {img_path.name}...")
            with open(img_path, 'rb') as f:
                image_data = f.read()
            stub = image_service_pb2_grpc.ImageServiceStub(channel)
            request = image_service_pb2.SearchSimilarRequest(
                image_data=image_data,
                filename=img_path.name,
                limit=limit,
                threshold=threshold
            )
            try:
                response = stub.SearchSimilar(request, timeout=30)
                if response.success and response.results:
                    seen_files = set()
                    found_similar = False
                    for result in response.results:
                        if result.filename == img_path.name or result.filename in seen_files:
                            continue
                        seen_files.add(result.filename)
                        writer.writerow([img_path.name, result.filename, f"{result.similarity:.4f}"])
                        found_similar = True
                    if not found_similar:
                        writer.writerow([img_path.name, "NO_SIMILAR", "0.0000"])
                else:
                    writer.writerow([img_path.name, "ERROR", response.error if response.error else "No results"])
            except Exception as e:
                writer.writerow([img_path.name, "ERROR", str(e)])

    logger.info(f"✅ CSV-отчет сохранён: {csv_path}")

def report_similarities_console(images_folder, channel, limit=3, threshold=0.0):
    image_extensions = {'jpg', 'jpeg', 'png', 'bmp', 'gif', 'webp'}
    images_folder = Path(images_folder)
    image_files = []
    for ext in image_extensions:
        image_files.extend(images_folder.glob(f'*.{ext}'))
        image_files.extend(images_folder.glob(f'*.{ext.upper()}'))
    if not image_files:
        logger.error(f"❌ Изображения не найдены в {images_folder}")
        return
    logger.info(f"\n📊 Краткий отчёт по схожести для {len(image_files)} изображений:")
    logger.info("=" * 60)
    for img_path in image_files:
        with open(img_path, 'rb') as f:
            image_data = f.read()
        stub = image_service_pb2_grpc.ImageServiceStub(channel)
        request = image_service_pb2.SearchSimilarRequest(
            image_data=image_data,
            filename=img_path.name,
            limit=limit,
            threshold=threshold
        )
        try:
            response = stub.SearchSimilar(request, timeout=30)
            if response.success and response.results:
                logger.info(f"\n🔍 {img_path.name}:")
                seen_files = set()
                found_similar = False
                for result in response.results:
                    if result.filename == img_path.name or result.filename in seen_files:
                        continue
                    seen_files.add(result.filename)
                    logger.info(f"   ➡ {result.filename} (similarity: {result.similarity:.3f})")
                    found_similar = True
                if not found_similar:
                    logger.info("   ❌ Похожих изображений не найдено")
            else:
                logger.info(f"\n🔍 {img_path.name}: Ошибка поиска")
        except Exception as e:
            logger.error(f"\n❌ Ошибка для {img_path.name}: {e}")
    logger.info("\n" + "=" * 60)

try:
    from tqdm import tqdm
    TQDM_AVAILABLE = True
except ImportError:
    TQDM_AVAILABLE = False

# limit - максимальное количество похожих изображений, которые ищутся для каждого файла (уменьшите для ускорения, например 10)
# top_percent - доля (от 0 до 1), для какого процента лучших пар делать гибридный анализ (уменьшите для ускорения, например 0.01 для 1%)
# max_workers - количество потоков для параллельной обработки (уменьшите если мало ресурсов, увеличьте для ускорения на мощных машинах)
# accuracy_mode - режим точности: fast, balanced, precise (больше нейронки), neural_only
def hybrid_batch_report(
    images_folder, channel_go, channel_py, limit=10, top_percent=0.01, csv_path="hybrid_similarity_report.csv", max_workers=8, accuracy_mode="balanced"
):
    image_extensions = {'jpg', 'jpeg', 'png', 'bmp', 'gif', 'webp'}
    images_folder = Path(images_folder)
    image_files = sorted([f for ext in image_extensions for f in images_folder.glob(f'*.{ext}')])
    if not image_files:
        logger.error(f"❌ Изображения не найдены в {images_folder}")
        return

    stub_go = image_service_pb2_grpc.ImageServiceStub(channel_go)
    stub_py = feature_service_pb2_grpc.FeatureServiceStub(channel_py)

    logger.info("Чтение файлов изображений в память...")
    start_time = time.time()
    name_to_data = {}
    if TQDM_AVAILABLE:
        for img_path in tqdm(image_files, desc="Чтение файлов", mininterval=2):
            try:
                name_to_data[img_path.name] = img_path.read_bytes()
            except Exception as e:
                logger.error(f"❌ Ошибка чтения {img_path.name}: {e}")
    else:
        for img_path in image_files:
            try:
                name_to_data[img_path.name] = img_path.read_bytes()
            except Exception as e:
                logger.error(f"❌ Ошибка чтения {img_path.name}: {e}")

    # --- ЭТАП 1: Параллельный векторный поиск ---
    logger.info(f"🚀 Запуск векторного поиска для {len(image_files)} изображений в {max_workers} потоков...")
    all_pairs = []
    def fetch_vector(img_path):
        img_name = img_path.name
        try:
            request = image_service_pb2.SearchSimilarRequest(
                image_data=name_to_data[img_name],
                filename=img_name,
                limit=limit,
                threshold=0.0
            )
            response = stub_go.SearchSimilar(request, timeout=60)
            if not (response.success and response.results):
                logger.error(f"❌ Ошибка поиска для {img_name}: {getattr(response, 'error', '')}")
                return []
            results = []
            for result in response.results:
                if result.filename != img_name:
                    pair = tuple(sorted([img_name, result.filename]))
                    results.append((pair[0], pair[1], result.similarity))
            return results
        except Exception as e:
            logger.error(f"❌ Критическая ошибка gRPC при поиске для {img_name}: {e}")
            return []

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        if TQDM_AVAILABLE:
            futures = [executor.submit(fetch_vector, img) for img in image_files]
            for fut in tqdm(as_completed(futures), total=len(futures), desc="Векторный поиск", mininterval=5):
                all_pairs.extend(fut.result())
        else:
            for img in image_files:
                all_pairs.extend(fetch_vector(img))

    # --- ЭТАП 2: Разделение пар ---
    unique_pairs = {}
    for a, b, sim in all_pairs:
        key = (a, b)
        if key not in unique_pairs or sim > unique_pairs[key]:
            unique_pairs[key] = sim
    sorted_pairs = sorted(unique_pairs.items(), key=lambda x: -x[1])
    top_n = max(1, int(len(sorted_pairs) * top_percent))
    top_pairs = sorted_pairs[:top_n]
    remaining_pairs = sorted_pairs[top_n:]

    logger.info(f"🔬 Гибридный анализ для топ-{top_n} пар из {len(sorted_pairs)}...")

    # --- ЭТАП 3: Параллельный гибридный анализ и запись в файл ---
    hybrid_count = 0
    with open(csv_path, "w", newline="", encoding="utf-8") as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(["image1", "image2", "milvus_similarity", "hybrid_similarity", "details"])

        def fetch_hybrid(pair, sim):
            a, b = pair
            try:
                grpc_request = feature_service_pb2.CompositeCompareRequest(
                    image_data1=name_to_data[a],
                    image_data2=name_to_data[b],
                    filename1=a,
                    filename2=b,
                    accuracy_mode=accuracy_mode
                )
                grpc_response = stub_py.CompareComposite(grpc_request, timeout=30)
                if grpc_response.success:
                    logger.info(f"   ➡ {a} vs {b}: Milvus={sim:.3f} | Hybrid={grpc_response.overall_similarity:.3f}")
                    return [a, b, f"{sim:.4f}", f"{grpc_response.overall_similarity:.4f}", json.dumps(dict(grpc_response.detailed_scores))]
                else:
                    logger.error(f"   ❌ Ошибка гибридного сравнения {a} vs {b}: {grpc_response.error}")
                    return [a, b, f"{sim:.4f}", "", grpc_response.error]
            except Exception as e:
                logger.error(f"   ❌ Критическая ошибка gRPC при гибридном сравнении {a} vs {b}: {e}")
                return [a, b, f"{sim:.4f}", "", str(e)]

        # 3.1 Обрабатываем и записываем топ-N% пар
        if TQDM_AVAILABLE:
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = [executor.submit(fetch_hybrid, pair, sim) for pair, sim in top_pairs]
                for fut in tqdm(as_completed(futures), total=len(futures), desc="Гибридный анализ", mininterval=5):
                    row = fut.result()
                    if row:
                        writer.writerow(row)
                        hybrid_count += 1
        else:
            for pair, sim in top_pairs:
                row = fetch_hybrid(pair, sim)
                if row:
                    writer.writerow(row)
                    hybrid_count += 1

        csvfile.flush()

        # 3.2 Быстро дописываем остальные пары
        logger.info(f"✍️ Запись остальных {len(remaining_pairs)} пар в отчет...")
        for (a, b), sim in tqdm(remaining_pairs, desc="Запись остальных пар", mininterval=5) if TQDM_AVAILABLE else remaining_pairs:
            writer.writerow([a, b, f"{sim:.4f}", "", ""])

    elapsed = time.time() - start_time
    logger.info(f"✅ Полный CSV-отчет сохранён: {csv_path}")
    logger.info(f"⏱️ Время работы: {elapsed/60:.1f} мин")
    logger.info(f"📦 Всего уникальных пар в отчете: {len(sorted_pairs)}")
    logger.info(f"🔬 Гибридных сравнений выполнено: {hybrid_count}")

def drop_collection(channel_go):
    """Удаляет коллекцию для пересоздания с новой размерностью"""
    stub = image_service_pb2_grpc.ImageServiceStub(channel_go)
    try:
        request = image_service_pb2.DropCollectionRequest()
        response = stub.DropCollection(request, timeout=30)
        if response.success:
            logger.info("✅ Коллекция удалена успешно")
        else:
            logger.error(f"❌ Ошибка удаления коллекции: {response.error}")
    except Exception as e:
        logger.error(f"❌ Ошибка удаления коллекции: {e}")

if __name__ == "__main__":
    logger.info("🚀 Тестовый клиент для системы сравнения изображений")
    logger.info("=" * 50)

    channel_go = get_grpc_channel('localhost', '8080')
    channel_py = get_grpc_channel('localhost', '8081')
    if not test_connection(channel_go):
        logger.error("💡 Убедитесь что система запущена:")
        logger.info("   docker-compose up --build")
        sys.exit(1)

    logger.info("\n📋 Доступные команды:")
    logger.info("   1. upload <путь_к_изображению>          - Загрузить одно изображение")
    logger.info("   2. search <путь_к_изображению>          - Найти похожие изображения")
    logger.info("   3. compare <путь1> <путь2>              - Сравнить два изображения")
    logger.info("   4. batch <папка_с_изображениями>        - Пакетная загрузка")
    logger.info("   5. stats                                -  Статистика системы")
    logger.info("   6. report_csv <папка_с_изображениями>   - Сохранить отчет по схожести в CSV")
    logger.info("   7. report <папка_с_изображениями>       - Краткий отчет по схожести в консоль")
    logger.info("   8. hybrid_batch <папка_с_изображениями> - Гибридный поиск с уточнением через Python gRPC")
    logger.info("   9. drop_collection                      - Удалить коллекцию для пересоздания")
    logger.info("   10. exit                                - Выход")

    while True:
        try:
            command = input("\n> ").strip().split()
            if not command:
                continue
            if command[0] == "exit":
                break
            elif command[0] == "upload" and len(command) == 2:
                upload_image(command[1], channel_go)
            elif command[0] == "search" and len(command) == 2:
                search_similar(command[1], channel_go)
            elif command[0] == "compare" and len(command) == 3:
                compare_images(command[1], command[2], channel_go)
            elif command[0] == "batch" and len(command) == 2:
                batch_upload(command[1], channel_go)
            elif command[0] == "stats":
                get_stats(channel_go)
            elif command[0] == "report_csv" and (len(command) == 2 or len(command) == 3):
                folder = command[1]
                csv_path = command[2] if len(command) == 3 else "similarity_report.csv"
                report_similarities_to_csv(folder, channel_go, csv_path=csv_path)
            elif command[0] == "report" and len(command) == 2:
                report_similarities_console(command[1], channel_go)
            elif command[0] == "hybrid_batch" and len(command) >= 2:
                folder = command[1]
                csv_path = command[2] if len(command) == 3 else "hybrid_similarity_report.csv"
                hybrid_batch_report(folder, channel_go, channel_py, csv_path=csv_path)
            elif command[0] == "drop_collection" or command[0] == "drop":
                drop_collection(channel_go)
            else:
                logger.error("❌ Неверная команда. Используйте: upload, search, compare, batch, stats, report_csv, report, hybrid_batch, drop_collection, exit")
        except KeyboardInterrupt:
            logger.info("\n👋 До свидания!")
            break
        except Exception as e:
            logger.error(f"❌ Ошибка: {e}")