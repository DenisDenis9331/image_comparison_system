import torch
import torchvision.transforms as transforms
import torchvision.models as models
import numpy as np
from PIL import Image
import io
import cv2
import imagehash
from sklearn.metrics.pairwise import cosine_similarity

class FeatureExtractor:
    def __init__(self):
        # Загружаем модель один раз при инициализации
        self.model = models.resnet50(weights=models.ResNet50_Weights.IMAGENET1K_V2)
        self.model.fc = torch.nn.Identity()  # Убираем последний слой
        self.model.eval()
        
        self.transform = transforms.Compose([
            transforms.Resize((224, 224)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], 
                               std=[0.229, 0.224, 0.225])
        ])
    
    def extract_features(self, image_bytes):
        """Извлекает признаки из изображения в байтах"""
        try:
            # Загружаем изображение из байтов
            img = Image.open(io.BytesIO(image_bytes)).convert('RGB')
            
            # Применяем трансформации
            img_tensor = self.transform(img).unsqueeze(0)
            
            # Извлекаем признаки
            with torch.no_grad():
                features = self.model(img_tensor)
            
            return features.numpy().flatten().tolist()
        except Exception as e:
            raise Exception(f"Error extracting features: {str(e)}")
    
    def compare_features(self, features1, features2):
        """Сравнивает два вектора признаков"""
        features1 = np.array(features1).reshape(1, -1)
        features2 = np.array(features2).reshape(1, -1)
        
        similarity = cosine_similarity(features1, features2)[0][0]
        return max(0.0, similarity)
    
    def get_accuracy_weights(self, mode="balanced"):
        """Возвращает веса компараторов в зависимости от режима точности"""
        if mode == "fast":
            return [0.5, 0.5, 0.0, 0.0]      # Только хэши
        elif mode == "balanced": 
            return [0.2, 0.3, 0.2, 0.3]      # Текущий
        elif mode == "precise":
            return [0.1, 0.1, 0.2, 0.6]      # Больше нейронного
        elif mode == "neural_only":
            return [0.0, 0.0, 0.0, 1.0]      # Только нейронный
        else:
            return [0.2, 0.3, 0.2, 0.3]      # По умолчанию
    
    def compare_composite(self, image_bytes1, image_bytes2, accuracy_mode="balanced"):
        """Комплексное сравнение изображений всеми методами"""
        try:
            # Загружаем изображения
            img1 = Image.open(io.BytesIO(image_bytes1)).convert('RGB')
            img2 = Image.open(io.BytesIO(image_bytes2)).convert('RGB')
            
            # Получаем оценки от всех компараторов
            scores = {}
            scores['HashComparator'] = self._compare_hash(img1, img2)
            scores['PerceptualHashComparator'] = self._compare_perceptual_hash(img1, img2)
            scores['FeatureComparator'] = self._compare_features_orb(img1, img2)
            scores['NeuralComparator'] = self._compare_neural(img1, img2)
            
            # Веса компараторов в зависимости от режима точности
            weights = self.get_accuracy_weights(accuracy_mode)
            comparator_names = ['HashComparator', 'PerceptualHashComparator', 'FeatureComparator', 'NeuralComparator']
            
            # Вычисляем взвешенное среднее
            weighted_scores = []
            for name, weight in zip(comparator_names, weights):
                score = scores.get(name, 0.0) * weight
                weighted_scores.append(score)
            
            overall_similarity = sum(weighted_scores) / sum(weights) if weighted_scores else 0.0
            
            return {
                'overall_similarity': overall_similarity,
                'detailed_scores': scores
            }
        except Exception as e:
            raise Exception(f"Error in composite comparison: {str(e)}")
        
    def compare_all(self, image_bytes1, image_bytes2):
        """Возвращает оценки по каждому компаратору (без итогового взвешивания)"""
        try:
            img1 = Image.open(io.BytesIO(image_bytes1)).convert('RGB')
            img2 = Image.open(io.BytesIO(image_bytes2)).convert('RGB')
            return {
                'HashComparator': self._compare_hash(img1, img2),
                'PerceptualHashComparator': self._compare_perceptual_hash(img1, img2),
                'FeatureComparator': self._compare_features_orb(img1, img2),
                'NeuralComparator': self._compare_neural(img1, img2),
            }
        except Exception as e:
            raise Exception(f"Error in compare_all: {str(e)}")
    
    def _compare_hash(self, img1, img2):
        """HashComparator из original-prototype"""
        try:
            hash1 = imagehash.average_hash(img1)
            hash2 = imagehash.average_hash(img2)
            max_distance = len(hash1.hash) ** 2
            distance = hash1 - hash2
            similarity = 1.0 - distance / max_distance
            return similarity
        except Exception:
            return 0.0
    
    def _compare_perceptual_hash(self, img1, img2):
        """PerceptualHashComparator из original-prototype"""
        try:
            hash_types = [
                imagehash.phash,      # Перцептивный хэш
                imagehash.dhash,      # Дифференциальный хэш
                imagehash.whash,      # Вейвлет хэш
            ]
            
            similarities = []
            for hash_func in hash_types:
                hash1 = hash_func(img1)
                hash2 = hash_func(img2)
                max_distance = len(hash1.hash) ** 2
                distance = hash1 - hash2
                similarity = 1.0 - distance / max_distance
                similarities.append(similarity)
            
            return np.mean(similarities)
        except Exception:
            return 0.0
    
    def _compare_features_orb(self, img1, img2):
        """FeatureComparator из original-prototype"""
        try:
            img1_array = np.array(img1)
            img2_array = np.array(img2)
            
            orb = cv2.ORB_create(nfeatures=5000)
            kp1, des1 = orb.detectAndCompute(img1_array, None)
            kp2, des2 = orb.detectAndCompute(img2_array, None)
            
            if des1 is None or des2 is None or not kp1 or not kp2:
                return 0.0
                
            bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
            matches = bf.match(des1, des2)
            
            if not matches:
                return 0.0
                
            good_matches = [m for m in matches if m.distance < 64]
            avg_kp = (len(kp1) + len(kp2)) / 2
            similarity = len(good_matches) / avg_kp if avg_kp > 0 else 0.0
            return min(similarity, 1.0)
        except Exception:
            return 0.0
    
    def _compare_neural(self, img1, img2):
        """NeuralComparator из original-prototype"""
        try:
            # Применяем трансформации
            img1_tensor = self.transform(img1).unsqueeze(0)
            img2_tensor = self.transform(img2).unsqueeze(0)
            
            # Извлекаем признаки
            with torch.no_grad():
                features1 = self.model(img1_tensor).numpy().flatten()
                features2 = self.model(img2_tensor).numpy().flatten()
            
            # Вычисляем косинусное сходство
            similarity = cosine_similarity([features1], [features2])[0][0]
            return max(0.0, similarity)
        except Exception:
            return 0.0