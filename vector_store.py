import os
import re
from typing import List, Dict, Any
import chromadb
from chromadb.api.types import Documents, Embeddings, EmbeddingFunction
from sentence_transformers import SentenceTransformer
from config import settings


class E5EmbeddingFunction(EmbeddingFunction):
    def __init__(self, model_name: str):
        print(f"Loading embedding model: {model_name}...")
        self.model = SentenceTransformer(model_name)

    def __call__(self, input: Documents) -> Embeddings:
        # E5 models need 'passage: ' prefix for indexed documents
        texts = [f"passage: {doc}" for doc in input]
        return self.model.encode(texts, convert_to_numpy=True).tolist()

    def embed_query(self, query: str) -> List[float]:
        # and 'query: ' prefix for search queries
        return self.model.encode(f"query: {query}", convert_to_numpy=True).tolist()


def chunk_document(file_path: str, content: str) -> List[Dict[str, Any]]:
    filename = os.path.basename(file_path)
    chunks = []

    has_headers = any(line.strip().startswith('#') for line in content.split('\n'))

    if has_headers:
        sections = re.split(r'\n(?=#+\s)', content)
        for section in sections:
            section = section.strip()
            if not section:
                continue
            lines = section.split('\n')
            header = lines[0].lstrip('#').strip() if lines[0].startswith('#') else "General"
            body = '\n'.join(lines[1:]).strip() if lines[0].startswith('#') else section
            if body:
                chunks.append({
                    "text": f"[{filename} - {header}]\n{body}",
                    "metadata": {"source": filename, "section": header}
                })
    else:
        for i, para in enumerate(re.split(r'\n\s*\n', content)):
            para = para.strip()
            if para:
                chunks.append({
                    "text": f"[{filename}]\n{para}",
                    "metadata": {"source": filename, "section": f"block_{i}"}
                })

    return chunks


class ChromaVectorStore:
    def __init__(self):
        persist_dir = os.path.join(settings.KNOWLEDGE_BASE_DIR, ".chromadb")
        self.client = chromadb.PersistentClient(path=persist_dir)
        self.embedding_fn = E5EmbeddingFunction(settings.EMBEDDING_MODEL_NAME)
        self.collection_name = "knowledge_base"
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            embedding_function=self.embedding_fn
        )

    def populate_from_directory(self, directory: str):
        print("Indexing knowledge base...")

        try:
            self.client.delete_collection(self.collection_name)
        except Exception:
            pass

        self.collection = self.client.create_collection(
            name=self.collection_name,
            embedding_function=self.embedding_fn
        )

        chunks = []
        for entry in os.scandir(directory):
            if not entry.is_file():
                continue
            if not entry.name.endswith(('.md', '.txt')):
                continue
            if entry.name == 'requirements.txt':
                continue

            print(f"  loading: {entry.name}")
            with open(entry.path, 'r', encoding='utf-8') as f:
                content = f.read()
            chunks.extend(chunk_document(entry.path, content))

        if not chunks:
            print("No documents found.")
            return

        self.collection.add(
            ids=[f"chunk_{i}" for i in range(len(chunks))],
            documents=[c["text"] for c in chunks],
            metadatas=[c["metadata"] for c in chunks]
        )
        print(f"Indexed {len(chunks)} chunks.")

    def search(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        query_vector = self.embedding_fn.embed_query(query)
        results = self.collection.query(query_embeddings=[query_vector], n_results=limit)

        output = []
        if results and results["documents"]:
            for doc, meta, dist in zip(
                results["documents"][0],
                results["metadatas"][0],
                results.get("distances", [[0.0] * limit])[0]
            ):
                output.append({"text": doc, "metadata": meta, "distance": dist})

        return output
