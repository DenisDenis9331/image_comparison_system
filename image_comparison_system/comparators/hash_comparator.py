from .base_comparator import BaseComparator
import imagehash

class HashComparator(BaseComparator):
    def compare(self, img1, img2):
        hash1 = imagehash.average_hash(img1)
        hash2 = imagehash.average_hash(img2)
        max_distance = len(hash1.hash) ** 2
        distance = hash1 - hash2
        similarity = 1.0 - distance / max_distance
        return similarity