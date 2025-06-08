from .base_comparator import BaseComparator
import imagehash
import numpy as np

class PerceptualHashComparator(BaseComparator):
    def compare(self, img1, img2):
        # Используем несколько типов хэшей для большей устойчивости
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