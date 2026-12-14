
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

from transformers import CLIPModel, CLIPProcessor
from PIL import Image
import torch


# -------------------------------
# 1. Existing SBERT text model
# -------------------------------
text_model = SentenceTransformer("all-MiniLM-L6-v2")


def calculate_similarity(lost_item, found_item):
    """Compare lost and found item descriptions using SBERT."""

    lost_text = (
        str(lost_item["item_name"]) + " " +
        str(lost_item["category"]) + " " +
        str(lost_item["description"])
    )

    found_text = (
        str(found_item["item_name"]) + " " +
        str(found_item["category"]) + " " +
        str(found_item["description"])
    )

    embeddings = text_model.encode([lost_text, found_text])

    score = cosine_similarity(
        [embeddings[0]],
        [embeddings[1]]
    )[0][0]

    return round(float(score) * 100, 2)


# ---------------------------------
# 2. New CLIP image matching model
# ---------------------------------
clip_name = "openai/clip-vit-base-patch32"

clip_processor = CLIPProcessor.from_pretrained(clip_name)
clip_model = CLIPModel.from_pretrained(clip_name)
clip_model.eval()


def calculate_image_similarity(lost_image_path, found_image_path):
    """
    Compare two image files using CLIP and cosine similarity.

    Arguments must be paths to the actual image files.
    Returns a similarity score as a percentage.
    """

    try:
        # Open images and convert them to RGB
        lost_image = Image.open(lost_image_path).convert("RGB")
        found_image = Image.open(found_image_path).convert("RGB")

        # Prepare both images for CLIP
        inputs = clip_processor(
            images=[lost_image, found_image],
            return_tensors="pt"
        )

        # Generate image embeddings
        with torch.no_grad():
            outputs = clip_model.get_image_features(**inputs)

        # Support Transformers versions that return
        # either tensors or objects containing image embeddings
        if hasattr(outputs, "pooler_output"):
            embeddings = outputs.pooler_output
        elif hasattr(outputs, "image_embeds"):
            embeddings = outputs.image_embeds
        else:
            embeddings = outputs

        # Normalize embeddings before comparison
        embeddings = torch.nn.functional.normalize(
            embeddings, p=2, dim=-1
        )

        # Calculate cosine similarity
        score = torch.sum(
            embeddings[0] * embeddings[1]
        ).item()

        # Convert to percentage for display.
        # Clamp negative cosine scores to zero.
        score = max(0.0, min(1.0, score))

        return round(score * 100, 2)

    except Exception as error:
        print("Image matching error:", error)
        return None
