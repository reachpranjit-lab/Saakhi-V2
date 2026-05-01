"""
ChromaDB vector store — semantic recall for facts outside Mem0.

Used for things like "what did I say about my project last Monday?" style queries.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from config.settings import settings
from utils.logger import log


class VectorStore:
    def __init__(self, collection: str = "saakhi_facts") -> None:
        self._collection: Any = None

        # Low-end mode: skip Chroma entirely (saves ~150MB RAM + slow cold start).
        if settings.low_end_mode:
            log.info("Chroma skipped — LOW_END_MODE=true.")
            return

        try:
            import chromadb  # type: ignore[import-not-found]

            path = Path(settings.chroma_path)
            path.mkdir(parents=True, exist_ok=True)

            client = chromadb.PersistentClient(path=str(path))
            self._collection = client.get_or_create_collection(collection)
            log.info("Chroma collection '{}' ready at {}", collection, path)
        except Exception as exc:  # noqa: BLE001
            log.warning("Chroma init failed ({}); vector recall disabled.", exc)
            self._collection = None

    def add(self, doc_id: str, text: str, metadata: dict | None = None) -> None:
        if not self._collection:
            return
        try:
            self._collection.add(
                ids=[doc_id],
                documents=[text],
                metadatas=[metadata or {}],
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("Chroma add failed: {}", exc)

    def query(self, text: str, k: int = 4) -> list[str]:
        if not self._collection:
            return []
        try:
            res = self._collection.query(query_texts=[text], n_results=k)
            docs = (res or {}).get("documents") or []
            return docs[0] if docs else []
        except Exception as exc:  # noqa: BLE001
            log.warning("Chroma query failed: {}", exc)
            return []


__all__ = ["VectorStore"]
