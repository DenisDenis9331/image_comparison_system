from .base_comparator import BaseComparator
import numpy as np
from PIL import Image
from sklearn.metrics.pairwise import cosine_similarity

import torch
import torchvision.transforms as transforms
import torchvision.models as models

class NeuralComparator(BaseComparator):
    def __init__(self):
        # Используем предобученную модель ResNet18 для извлечения признаков
        self.model = models.resnet18(weights=models.ResNet18_Weights.IMAGENET1K_V1)
        self.model.fc = torch.nn.Identity()  # Убираем последний слой, чтобы получать не классификацию, а вектор признаков (feature vector) для сравнения изображений
        self.model.eval()
        self.transform = transforms.Compose([
            transforms.Resize((224, 224)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], 
                                 std=[0.229, 0.224, 0.225])
        ])

    def extract_features(self, img):
        img_rgb = img.convert('RGB')
        img_tensor = self.transform(img_rgb).unsqueeze(0)
        with torch.no_grad():
            features = self.model(img_tensor)
        return features.numpy().flatten()

    def compare(self, img1, img2):
        features1 = self.extract_features(img1)
        features2 = self.extract_features(img2)
        similarity = cosine_similarity([features1], [features2])[0][0]
        return max(0.0, similarity)