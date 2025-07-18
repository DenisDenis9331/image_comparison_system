from pymilvus import connections, Collection, CollectionSchema, FieldSchema, DataType, utility
import logging

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def create_image_collection():
    """Создает коллекцию для хранения векторов изображений"""
    
    # Подключаемся к Milvus
    connections.connect("default", host="localhost", port="19530")
    
    collection_name = "image_features"
    
    # Удаляем коллекцию если существует
    if utility.has_collection(collection_name):
        utility.drop_collection(collection_name)
        logger.info(f"Dropped existing collection: {collection_name}")
    
    # Определяем схему коллекции
    fields = [
        FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
        FieldSchema(name="image_path", dtype=DataType.VARCHAR, max_length=512),
        FieldSchema(name="filename", dtype=DataType.VARCHAR, max_length=256),
        FieldSchema(name="features", dtype=DataType.FLOAT_VECTOR, dim=2048),  # ResNet50 feature dimension
        FieldSchema(name="hash_features", dtype=DataType.VARCHAR, max_length=128),  # Для хэшей
        FieldSchema(name="created_at", dtype=DataType.INT64)  # Timestamp
    ]
    
    schema = CollectionSchema(fields, "Image similarity collection")
    
    # Создаем коллекцию
    collection = Collection(collection_name, schema)
    logger.info(f"Created collection: {collection_name}")
    
    # Создаем индекс для векторного поиска
    index_params = {
        "metric_type": "COSINE",  # Косинусное сходство
        "index_type": "IVF_FLAT",
        "params": {"nlist": 128}
    }
    
    collection.create_index("features", index_params)
    logger.info("Created vector index")
    
    # Загружаем коллекцию в память
    collection.load()
    logger.info("Collection loaded into memory")
    
    return collection

def create_similarity_collection():
    """Создает коллекцию для хранения результатов сравнений"""
    
    collection_name = "similarity_results"
    
    if utility.has_collection(collection_name):
        utility.drop_collection(collection_name)
        logger.info(f"Dropped existing collection: {collection_name}")
    
    fields = [
        FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
        FieldSchema(name="image1_id", dtype=DataType.INT64),
        FieldSchema(name="image2_id", dtype=DataType.INT64),
        FieldSchema(name="overall_similarity", dtype=DataType.DOUBLE),
        FieldSchema(name="hash_similarity", dtype=DataType.DOUBLE),
        FieldSchema(name="perceptual_similarity", dtype=DataType.DOUBLE),
        FieldSchema(name="feature_similarity", dtype=DataType.DOUBLE),
        FieldSchema(name="neural_similarity", dtype=DataType.DOUBLE),
        FieldSchema(name="created_at", dtype=DataType.INT64)
    ]
    
    schema = CollectionSchema(fields, "Image similarity results")
    collection = Collection(collection_name, schema)
    
    # Создаем индексы для быстрого поиска
    collection.create_index("image1_id")
    collection.create_index("image2_id")
    collection.create_index("overall_similarity")
    
    collection.load()
    logger.info(f"Created and loaded collection: {collection_name}")
    
    return collection

if __name__ == "__main__":
    try:
        image_collection = create_image_collection()
        similarity_collection = create_similarity_collection()
        logger.info("Milvus initialization completed successfully!")
    except Exception as e:
        logger.error(f"Error initializing Milvus: {e}")