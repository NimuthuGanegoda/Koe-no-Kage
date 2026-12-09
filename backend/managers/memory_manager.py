"""Long-term conversation memory with graceful fallback when ChromaDB is absent."""

from __future__ import annotations

import hashlib
import logging
from collections import deque

try:
    import chromadb
except ImportError:
    chromadb = None

logger = logging.getLogger(__name__)


class MemoryManager:
    def __init__(self, db_path: str = "./chroma_db", max_fallback_entries: int = 200) -> None:
        self.persistent = False
        self.client = None
        self.collection = None
        self._fallback_entries: deque[tuple[str, str]] = deque(maxlen=max_fallback_entries)

        if chromadb is not None:
            try:
                self.client = chromadb.PersistentClient(path=db_path)
                self.collection = self.client.get_or_create_collection(name="long_term_memory")
                self.persistent = True
            except Exception as exc:
                logger.warning("ChromaDB unavailable (%s); falling back to in-memory buffer.", exc)
        else:
            logger.info("chromadb not installed; using lightweight in-memory session buffer.")

    def add_memory(self, text: str, role: str = "user") -> None:
        if not text or not text.strip():
            return

        if self.persistent and self.collection is not None:
            doc_id = hashlib.md5((text + role).encode("utf-8")).hexdigest()
            existing = self.collection.get(ids=[doc_id])
            if not existing["ids"]:
                self.collection.add(
                    documents=[text],
                    metadatas=[{"role": role}],
                    ids=[doc_id],
                )
            return

        entry = (role, text.strip())
        if entry not in self._fallback_entries:
            self._fallback_entries.append(entry)

    def get_context(self, query: str, n_results: int = 5) -> str:
        if not query or not query.strip():
            return ""

        if self.persistent and self.collection is not None:
            count = self.collection.count()
            if count == 0:
                return ""
            results = self.collection.query(
                query_texts=[query],
                n_results=min(n_results, count),
            )
            if not results["documents"] or not results["documents"][0]:
                return ""
            context_parts = []
            for idx, doc in enumerate(results["documents"][0]):
                role = results["metadatas"][0][idx]["role"]
                context_parts.append(f"[{role.capitalize()}]: {doc}")
            return "\n".join(context_parts)

        query_terms = {word.lower() for word in query.split() if len(word) > 2}
        if not query_terms or not self._fallback_entries:
            return ""

        scored = []
        for role, doc in self._fallback_entries:
            doc_terms = {word.lower().strip(".,!?") for word in doc.split()}
            overlap = len(query_terms & doc_terms)
            if overlap > 0:
                scored.append((overlap, role, doc))

        scored.sort(key=lambda item: item[0], reverse=True)
        return "\n".join(f"[{role.capitalize()}]: {doc}" for _, role, doc in scored[:n_results])
