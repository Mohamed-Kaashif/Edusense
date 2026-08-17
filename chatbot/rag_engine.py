from google import genai
import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

# 🔑 SET YOUR GEMINI KEY
client = genai.Client(api_key="AIzaSyDWDp3hIyWL7o1NHyYeu0LI0p1OWIGWIRw")

# Load embedding model
embed_model = SentenceTransformer('all-MiniLM-L6-v2')

# Load your knowledge file
with open("chatbot/knowledge.txt", "r", encoding="utf-8") as f:
    text = f.read()

# Split into chunks
chunks = text.split("\n\n")

# Create embeddings
embeddings = embed_model.encode(chunks)

# Store in FAISS
dimension = embeddings.shape[1]
index = faiss.IndexFlatL2(dimension)
index.add(np.array(embeddings))


def retrieve_context(query, k=3):
    query_embedding = embed_model.encode([query])
    distances, indices = index.search(np.array(query_embedding), k)
    
    results = [chunks[i] for i in indices[0]]
    return "\n".join(results)


def generate_rag_response(query):
    context = retrieve_context(query)

    prompt = f"""
You are EduSense AI Assistant.

Use the context below to answer the user clearly.

Context:
{context}

User Question:
{query}

Answer:
"""

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt
    )

    return response.text