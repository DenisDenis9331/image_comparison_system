import argparse
import grpc
import sys
import os
from pathlib import Path

# Импортируем protobuf классы
import feature_service_pb2
import feature_service_pb2_grpc

def connect_to_service(host='localhost', port=8081):
    """Подключение к gRPC сервису"""
    channel = grpc.insecure_channel(f'{host}:{port}')
    return feature_service_pb2_grpc.FeatureServiceStub(channel)

def extract_features(client, image_path):
    """Извлечение признаков из изображения"""
    if not os.path.exists(image_path):
        print(f"Файл {image_path} не найден")
        return
    
    with open(image_path, 'rb') as f:
        image_data = f.read()
    
    request = feature_service_pb2.ImageRequest(
        image_data=image_data,
        filename=os.path.basename(image_path)
    )
    
    try:
        response = client.ExtractFeatures(request)
        if response.success:
            print(f"Признаки извлечены: {response.feature_dim} измерений")
            print(f"Первые 5 значений: {response.features[:5]}")
        else:
            print(f"Ошибка: {response.error}")
    except Exception as e:
        print(f"Ошибка соединения: {e}")

def compare_images(client, image1_path, image2_path):
    """Сравнение двух изображений"""
    if not os.path.exists(image1_path) or not os.path.exists(image2_path):
        print("Один из файлов не найден")
        return
    
    with open(image1_path, 'rb') as f1, open(image2_path, 'rb') as f2:
        image1_data = f1.read()
        image2_data = f2.read()
    
    request = feature_service_pb2.CompositeCompareRequest(
        image_data1=image1_data,
        image_data2=image2_data,
        filename1=os.path.basename(image1_path),
        filename2=os.path.basename(image2_path)
    )
    
    try:
        response = client.CompareComposite(request)
        if response.success:
            print(f"Общее сходство: {response.overall_similarity:.3f}")
            print("Детальные оценки:")
            for method, score in response.detailed_scores.items():
                print(f"  {method}: {score:.3f}")
        else:
            print(f"Ошибка: {response.error}")
    except Exception as e:
        print(f"Ошибка соединения: {e}")

def health_check(client):
    """Проверка состояния сервиса"""
    try:
        request = feature_service_pb2.HealthRequest()
        response = client.HealthCheck(request)
        print(f"Статус сервиса: {response.status}")
    except Exception as e:
        print(f"Сервис недоступен: {e}")

def main():
    parser = argparse.ArgumentParser(description='CLI для работы с системой сравнения изображений')
    parser.add_argument('--host', default='localhost', help='Хост gRPC сервиса')
    parser.add_argument('--port', type=int, default=8081, help='Порт gRPC сервиса')
    
    subparsers = parser.add_subparsers(dest='command', help='Доступные команды')
    
    # Команда для извлечения признаков
    extract_parser = subparsers.add_parser('extract', help='Извлечь признаки из изображения')
    extract_parser.add_argument('image', help='Путь к изображению')
    
    # Команда для сравнения изображений
    compare_parser = subparsers.add_parser('compare', help='Сравнить два изображения')
    compare_parser.add_argument('image1', help='Путь к первому изображению')
    compare_parser.add_argument('image2', help='Путь ко второму изображению')
    
    # Команда для проверки здоровья
    health_parser = subparsers.add_parser('health', help='Проверить состояние сервиса')
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return
    
    # Подключаемся к сервису
    client = connect_to_service(args.host, args.port)
    
    # Выполняем команду
    if args.command == 'extract':
        extract_features(client, args.image)
    elif args.command == 'compare':
        compare_images(client, args.image1, args.image2)
    elif args.command == 'health':
        health_check(client)

if __name__ == '__main__':
    main()