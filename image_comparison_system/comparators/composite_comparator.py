from .hash_comparator import HashComparator
from .feature_comparator import FeatureComparator
from .perceptual_hash_comparator import PerceptualHashComparator
from .neural_comparator import NeuralComparator

class CompositeComparator:
    def __init__(self):
        self.comparators = [
            HashComparator(),
            PerceptualHashComparator(), 
            FeatureComparator(),
            NeuralComparator()
        ]
        # Веса можно настроить под задачу
        self.weights = [0.2, 0.3, 0.2, 0.3]

    def compare(self, img1, img2):
        scores = []
        for comp, weight in zip(self.comparators, self.weights):
            try:
                score = comp.compare(img1, img2) * weight
                scores.append(score)
            except Exception as e:
                print(f"Error in {comp.__class__.__name__}: {e}")
                scores.append(0.0)
        
        return sum(scores) / sum(self.weights) if scores else 0.0
    
    def compare_all(self, img1, img2):
        results = {}
        for comp, weight in zip(self.comparators, self.weights):
            name = comp.__class__.__name__
            try:
                score = comp.compare(img1, img2)
            except Exception as e:
                print(f"Error in {name}: {e}")
                score = 0.0
            results[name] = score
        return results