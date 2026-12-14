
from transformers import CLIPModel, CLIPProcessor

print("Loading CLIP model...")

model_name = "openai/clip-vit-base-patch32"

processor = CLIPProcessor.from_pretrained(model_name)
model = CLIPModel.from_pretrained(model_name)

print("CLIP model loaded successfully!")
print("Ready for image-to-image matching.")
