
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

print("Loading SBERT model...")

model = SentenceTransformer("all-MiniLM-L6-v2")

lost_item = "I lost my black Samsung mobile phone."
found_item = "A black smartphone was found near the airport gate."

lost_embedding = model.encode([lost_item])
found_embedding = model.encode([found_item])

score = cosine_similarity(
    lost_embedding,
    found_embedding
)[0][0]

print("\nLost item:", lost_item)
print("Found item:", found_item)
print("Similarity score:", round(float(score) * 100, 2), "%")
print("\nSBERT test completed successfully!")
