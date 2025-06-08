import cv2
import numpy as np
from .base_comparator import BaseComparator

class FeatureComparator(BaseComparator):
    def compare(self, img1, img2):
        img1 = np.array(img1.convert("RGB"))
        img2 = np.array(img2.convert("RGB"))
        orb = cv2.ORB_create()
        kp1, des1 = orb.detectAndCompute(img1, None)
        kp2, des2 = orb.detectAndCompute(img2, None)
        if des1 is None or des2 is None:
            return 0.0
        bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
        matches = bf.match(des1, des2)
        if not matches:
            return 0.0
        good_matches = [m for m in matches if m.distance < 64]
        similarity = len(good_matches) / max(len(kp1), len(kp2))
        return similarity