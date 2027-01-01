"""Hybrid retrieval over the RBI knowledge base: keyword search (BM25) + embeddings, merged by reciprocal rank fusion.
Embeddings come from a LOCAL model through Ollama (default nomic-embed-text), so no text leaves the computer.
Vectors are kept in ChromaDB when it is installed, else in a small in-memory store. Nothing here is claimed to work
better until `python -m creditpilot eval-retrieval --hybrid` has measured it on the 20 test questions."""
import os
from .rbi_kb import KB, KB_DIR


class OllamaEmbedder:
    """Calls Ollama /api/embed. nomic-embed-text expects a task prefix on queries and documents."""
    def __init__(self, model="nomic-embed-text", host="http://localhost:11434"):
        self.model, self.host = model, host.rstrip("/")
        self.doc_prefix, self.query_prefix = "search_document: ", "search_query: "

    def _embed(self, texts):
        import requests
        r = requests.post(f"{self.host}/api/embed", json={"model": self.model, "input": list(texts)}, timeout=300)
        if r.status_code != 200:
            raise RuntimeError(f"embedding failed ({r.status_code}): is the model pulled? run: ollama pull {self.model}")
        return r.json()["embeddings"]

    def docs(self, texts):
        return self._embed([self.doc_prefix + t for t in texts])

    def query(self, text):
        return self._embed([self.query_prefix + text])[0]


def _cos(a, b):
    num = sum(x * y for x, y in zip(a, b))
    den = (sum(x * x for x in a) ** 0.5) * (sum(y * y for y in b) ** 0.5)
    return num / den if den else 0.0


class MemoryStore:
    name = "memory"

    def __init__(self):
        self.ids, self.vecs = [], []

    def add(self, ids, vecs):
        self.ids += list(ids); self.vecs += list(vecs)

    def query(self, vec, n):
        ranked = sorted(zip(self.ids, (_cos(vec, v) for v in self.vecs)), key=lambda x: -x[1])
        return [i for i, _ in ranked[:n]]


class ChromaStore:
    name = "chromadb"

    def __init__(self, path=None):
        import chromadb
        self.client = chromadb.PersistentClient(path=path) if path else chromadb.EphemeralClient()
        try:
            self.client.delete_collection("rbi_kb")
        except Exception:
            pass
        self.col = self.client.get_or_create_collection("rbi_kb", metadata={"hnsw:space": "cosine"})

    def add(self, ids, vecs):
        self.col.add(ids=list(ids), embeddings=[list(map(float, v)) for v in vecs])

    def query(self, vec, n):
        res = self.col.query(query_embeddings=[list(map(float, vec))], n_results=n)
        return res["ids"][0]


def _chroma_available():
    try:
        import chromadb  # noqa: F401
        return True
    except Exception:
        return False


class HybridKB(KB):
    """Same interface as KB, so the agent and gate need no change. mode: keyword | vector | hybrid."""
    def __init__(self, embedder, store="auto", kb_dir=KB_DIR, chroma_path=None, rrf_k=60, mode="hybrid"):
        super().__init__(kb_dir)
        self.embedder, self.rrf_k, self.mode = embedder, rrf_k, mode
        use_chroma = store == "chromadb" or (store == "auto" and _chroma_available())
        self.store = ChromaStore(chroma_path) if use_chroma else MemoryStore()
        self.store.add([c["id"] for c in self.chunks], embedder.docs([c["title"] + ". " + c["text"] for c in self.chunks]))

    def _label(self):
        return {"keyword": "keyword (BM25)", "vector": f"embeddings ({self.store.name})",
                "hybrid": f"hybrid: BM25 + embeddings ({self.store.name}), rank fusion"}[self.mode]

    def search(self, query, k=3):
        by_id = {c["id"]: c for c in self.chunks}
        n = len(self.chunks)
        kw = [p["id"] for p in KB.search(self, query, n)] if self.mode in ("keyword", "hybrid") else []
        vec = self.store.query(self.embedder.query(query), n) if self.mode in ("vector", "hybrid") else []
        score = {}
        for ranking in (kw, vec):
            for rank, i in enumerate(ranking, 1):
                score[i] = score.get(i, 0) + 1 / (self.rrf_k + rank)
        top = sorted(score, key=lambda i: -score[i])[:k]
        return [{"id": i, "title": by_id[i]["title"], "verification": by_id[i]["verification"],
                 "text": by_id[i]["text"], "score": round(score[i], 4)} for i in top]


def make_kb():
    """KB used by the dashboard. Keyword by default; set CREDITPILOT_RAG=hybrid for embeddings + keyword.
    If embeddings are not available the dashboard keeps working on keyword search and says so."""
    if os.environ.get("CREDITPILOT_RAG", "keyword") != "hybrid":
        return KB()
    try:
        kb = HybridKB(OllamaEmbedder())
        print(f"[rag] hybrid search on: {kb._label()}")
        return kb
    except Exception as e:
        print(f"[rag] hybrid search not available ({e}); using keyword search.")
        return KB()
