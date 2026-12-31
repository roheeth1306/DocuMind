from sentence_transformers import SentenceTransformer
import numpy as np

# This small model turns text into 384 numbers
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
try:
    model = SentenceTransformer(MODEL_NAME, local_files_only=True)
except OSError:
    model = SentenceTransformer(MODEL_NAME)


def embed_texts(texts):
    """Turn a list of texts into a table of numbers."""
    vectors = model.encode(texts, normalize_embeddings=True)
    return np.array(vectors, dtype="float32")


if __name__ == "__main__":
    sentences = [
        "What is the company's total debt?",
        "The firm owes 5 million euros to banks.",
        "I love playing cricket on weekends.",
    ]
    vectors = embed_texts(sentences)
    print("Shape:", vectors.shape)

    print("Question vs debt sentence:", float(np.dot(vectors[0], vectors[1])))
    print("Question vs cricket sentence:", float(np.dot(vectors[0], vectors[2])))