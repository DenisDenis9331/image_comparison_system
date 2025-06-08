import os

class SimilarityIndex:
    def __init__(self):
        self.image_paths = []

    def load_from_directory(self, directory):
        exts = ('.jpg', '.jpeg', '.png', '.bmp', '.gif', '.tiff')
        self.image_paths = [
            os.path.join(root, file)
            for root, _, files in os.walk(directory)
            for file in files if file.lower().endswith(exts)
        ]