from PIL import Image

class ImageProcessor:
    def load_image(self, path):
        return Image.open(path)