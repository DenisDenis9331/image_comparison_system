import sys
from .database import SimilarityIndex
from .processor import ImageProcessor
from .comparators.composite_comparator import CompositeComparator

def main(target_path, images_dir, threshold=0.7):
    index = SimilarityIndex()
    index.load_from_directory(images_dir)
    processor = ImageProcessor()
    comparator = CompositeComparator()

    target_img = processor.load_image(target_path)
    results = []
    for path in index.image_paths:
        if path == target_path:
            continue
        try:
            img = processor.load_image(path)
            sim = comparator.compare(target_img, img)
            scores = comparator.compare_all(target_img, img)
            if sim >= threshold:
                results.append((path, sim, scores))
        except Exception as e:
            print(f"Error processing {path}: {e}")

    results.sort(key=lambda x: -x[1])
    print(f"Found {len(results)} similar images:")
    for path, sim, scores in results:
        print(f"  {path} (similarity: {sim:.3f})")
        for name, score in scores.items():
            print(f"    {name}: {score:.3f}")

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python -m image_comparison_system.main <target_image> <images_dir> [threshold]")
        sys.exit(1)
    target = sys.argv[1]
    images_dir = sys.argv[2]
    threshold = float(sys.argv[3]) if len(sys.argv) > 3 else 0.7
    main(target, images_dir, threshold)