
from matching import calculate_image_similarity

# Replace these with paths to two real image files.
lost_image = r"C:\Lost_found\static\uploads\lost_bag.jpg"
found_image = r"C:\Lost_found\static\uploads\found_bag.jpg"

score = calculate_image_similarity(lost_image, found_image)

if score is not None:
    print("Image similarity:", score, "%")
else:
    print("Could not compare images. Check the image paths.")
