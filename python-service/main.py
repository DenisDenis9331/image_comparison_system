import grpc
from concurrent import futures
import logging
import os
import time
from feature_extractor import FeatureExtractor

# Импортируем сгенерированные классы
import feature_service_pb2
import feature_service_pb2_grpc

class FeatureServiceServicer(feature_service_pb2_grpc.FeatureServiceServicer):
    def __init__(self):
        self.extractor = FeatureExtractor()
        self.max_image_size = int(os.getenv('MAX_IMAGE_SIZE', 50 * 1024 * 1024))  # 50MB по умолчанию
        logging.info(f"Initialized with max image size: {self.max_image_size} bytes")
        
    def HealthCheck(self, request, context):
        return feature_service_pb2.HealthResponse(status="healthy")
    
    def _validate_image_data(self, image_data):
        """Валидация входных данных изображения"""
        if not image_data:
            raise ValueError("Image data is empty")
        
        if len(image_data) > self.max_image_size:
            raise ValueError(f"Image size {len(image_data)} bytes exceeds maximum allowed size {self.max_image_size} bytes")
        
        # Проверяем, что это действительно изображение
        try:
            from PIL import Image
            import io
            img = Image.open(io.BytesIO(image_data))
            img.verify()  # Проверяем целостность изображения
            
            # Дополнительные проверки
            if img.width > 8192 or img.height > 8192:
                raise ValueError(f"Image dimensions too large: {img.width}x{img.height}, max 8192x8192")
                
        except Exception as e:
            raise ValueError(f"Invalid image format: {str(e)}")
    
    def ExtractFeatures(self, request, context):
        start_time = time.time()
        try:
            # Валидируем входные данные
            self._validate_image_data(request.image_data)
            
            logging.info(f"Extracting features for {request.filename}, size: {len(request.image_data)} bytes")
            
            features = self.extractor.extract_features(request.image_data)
            
            duration = time.time() - start_time
            logging.info(f"Feature extraction completed for {request.filename} in {duration:.2f}s")
            
            return feature_service_pb2.FeatureResponse(
                success=True,
                features=features,
                feature_dim=len(features)
            )
        except ValueError as e:
            logging.warning(f"Validation error in ExtractFeatures for {request.filename}: {e}")
            return feature_service_pb2.FeatureResponse(
                success=False,
                error=f"Validation error: {str(e)}"
            )
        except Exception as e:
            logging.error(f"ExtractFeatures error for {request.filename}: {e}")
            return feature_service_pb2.FeatureResponse(
                success=False,
                error=f"Internal error: {str(e)}"
            )
    
    def CompareComposite(self, request, context):
        start_time = time.time()
        try:
            # Валидируем оба изображения
            self._validate_image_data(request.image_data1)
            self._validate_image_data(request.image_data2)
            
            logging.info(f"Comparing images {request.filename1} vs {request.filename2}")
            
            result = self.extractor.compare_composite(
                request.image_data1,
                request.image_data2
            )
            
            duration = time.time() - start_time
            logging.info(f"Image comparison completed for {request.filename1} vs {request.filename2} in {duration:.2f}s")
            
            return feature_service_pb2.CompositeCompareResponse(
                success=True,
                overall_similarity=result['overall_similarity'],
                detailed_scores=result['detailed_scores']
            )
        except ValueError as e:
            logging.warning(f"Validation error in CompareComposite: {e}")
            return feature_service_pb2.CompositeCompareResponse(
                success=False,
                error=f"Validation error: {str(e)}"
            )
        except Exception as e:
            logging.error(f"CompareComposite error: {e}")
            return feature_service_pb2.CompositeCompareResponse(
                success=False,
                error=f"Internal error: {str(e)}"
            )

def serve():
    # Настраиваем сервер с ограничениями
    max_workers = int(os.getenv('MAX_WORKERS', 10))
    max_message_size = 50 * 1024 * 1024  # 50MB
    
    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=max_workers),
        options=[
            ('grpc.max_send_message_length', max_message_size),
            ('grpc.max_receive_message_length', max_message_size),
            ('grpc.keepalive_time_ms', 30000),  # 30 секунд (увеличено)
            ('grpc.keepalive_timeout_ms', 10000),  # 10 секунд (увеличено)
            ('grpc.keepalive_permit_without_calls', False),  # НЕ разрешать ping без активных стримов
            ('grpc.http2.max_pings_without_data', 2),  # Максимум 2 ping без данных
            ('grpc.http2.min_time_between_pings_ms', 30000),  # Минимум 30 секунд между ping
            ('grpc.http2.min_ping_interval_without_data_ms', 300000),  # 5 минут без данных
        ]
    )
    
    feature_service_pb2_grpc.add_FeatureServiceServicer_to_server(
        FeatureServiceServicer(), server
    )
    
    port = os.getenv('GRPC_PORT', '8081')
    listen_addr = f'[::]:{port}'
    server.add_insecure_port(listen_addr)
    
    logging.info(f"Starting gRPC server on {listen_addr} with {max_workers} workers")
    server.start()
    server.wait_for_termination()

if __name__ == '__main__':
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    serve()