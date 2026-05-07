"""
ChromaDB vector store for semantic recall.

Initialized lazily to keep Sakhi's startup fast on low-end systems.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from config.settings import settings
from utils.logger import log


class VectorStore:
    def __init__(self, collection: str = "sakhi_facts") -> None:
        self._collection_name = collection
        self._collection: Any = None
        self._init_attempted = False

        if settings.low_end_mode:
            self._init_attempted = True
            log.info("Chroma skipped - LOW_END_MODE=true.")

    def _ensure_collection(self) -> bool:
        if self._collection:
            return True
        if self._init_attempted:
            return False
        self._init_attempted = True
        try:
            import chromadb  # type: ignore[import-not-found]

            path = Path(settings.chroma_path)
            path.mkdir(parents=True, exist_ok=True)
            client = chromadb.PersistentClient(path=str(path))
            self._collection = client.get_or_create_collection(self._collection_name)
            log.info("Chroma collection '{}' ready at {}", self._collection_name, path)
            return True
        except Exception as exc:  # noqa: BLE001
            log.warning("Chroma init failed ({}); vector recall disabled.", exc)
            self._collection = None
            return False

    def add(self, doc_id: str, text: str, metadata: dict | None = None) -> None:
        if not self._ensure_collection():
            return
        try:
            clean_metadata = metadata or {"source": "memory"}
            self._collection.add(
                ids=[doc_id],
                documents=[text],
                metadatas=[clean_metadata],
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("Chroma add failed: {}", exc)

    def query(self, text: str, k: int = 4) -> list[str]:
        if not self._ensure_collection():
            return []
        try:
            res = self._collection.query(query_texts=[text], n_results=k)
            docs = (res or {}).get("documents") or []
            return docs[0] if docs else []
        except Exception as exc:  # noqa: BLE001
            log.warning("Chroma query failed: {}", exc)
            return []


__all__ = ["VectorStore"]
