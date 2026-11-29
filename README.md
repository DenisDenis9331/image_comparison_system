# Image Comparison System

## Overview

This project searches a collection of product images for visually similar matches. It is designed to handle transformations such as rotation, mirroring, resizing, cropping, background changes, color correction, retouching, and gradient overlays.

The system combines four comparison methods.

- **HashComparator** uses an average hash to quickly find exact and near-duplicate images. [ImageHash](https://pypi.org/project/ImageHash/)
- **PerceptualHashComparator** uses perceptual, difference, and wavelet hashes (pHash, dHash, and wHash) to account for small changes. [ImageHash algorithms](https://github.com/JohannesBuchner/imagehash)
- **FeatureComparator** matches ORB keypoints to compare images after rotation, scaling, or partial cropping. [OpenCV ORB documentation](https://docs.opencv.org/4.x/d1/d89/tutorial_py_orb.html)
- **NeuralComparator** extracts features with ResNet-18 and compares them using cosine similarity. It can find images whose content is similar even after substantial visual changes. [Torchvision ResNet-18 documentation](https://pytorch.org/vision/stable/models/generated/torchvision.models.resnet18.html)

The overall similarity score is a weighted average of the four methods. Each match also shows the individual scores.

## Installation

From the repository root, create a virtual environment and install the dependencies.

```bash
python3 -m venv venv
source venv/bin/activate
python -m pip install -r requirements.txt
```

## Usage

Place the images you want to search in `images/` and run the CLI from the repository root.

```bash
python -m image_comparison_system.main images/image1.png images/ 0.7
```

The arguments are the query image, the directory to search, and the similarity threshold from 0 to 1. This example uses a threshold of `0.7`. The CLI lists matches in descending order of similarity and includes each comparator's score.

## Add a comparison method

1. Create a comparator class in the [comparators directory](image_comparison_system/comparators) and inherit from [BaseComparator](image_comparison_system/comparators/base_comparator.py).
2. Implement `compare(self, img1, img2)`.
3. Register the comparator and its weight in [CompositeComparator](image_comparison_system/comparators/composite_comparator.py).

## Example

The sample images illustrate how the scores change with different transformations.

| Image | Description |
| --- | --- |
| `image1.png` | An upside-down version of the original. |
| `image2.png` | A mirrored version of the original. |
| `image3.png` | An exact copy of `image1.png`. |
| `image4.jpg` | A different photograph of similar pipes. |
| `image5.png` | The original image. |

Run the comparison with the original image and a threshold of `0` to see all matches.

```bash
python -m image_comparison_system.main images/image5.png images/ 0
```

```text
Found 4 similar images:
  images/image1.png (similarity: 0.659)
    HashComparator: 0.719
    PerceptualHashComparator: 0.651
    FeatureComparator: 0.227
    NeuralComparator: 0.915
  images/image3.png (similarity: 0.659)
    HashComparator: 0.719
    PerceptualHashComparator: 0.651
    FeatureComparator: 0.227
    NeuralComparator: 0.915
  images/image2.png (similarity: 0.594)
    HashComparator: 0.531
    PerceptualHashComparator: 0.521
    FeatureComparator: 0.227
    NeuralComparator: 0.954
  images/image4.jpg (similarity: 0.455)
    HashComparator: 0.484
    PerceptualHashComparator: 0.469
    FeatureComparator: 0.024
    NeuralComparator: 0.709
```

In this example, the transformed versions of the original all scored above 0.5. The different photograph scored 0.455.
