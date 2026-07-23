"""
RAG (Retrieval Augmented Generation) module for Resume Validator.

Provides semantic search over HR best practices using FAISS vector store
and sentence-transformers embeddings.
"""

from .vector_store import VectorStoreManager, get_vector_store, reset_vector_store

__all__ = [
    "VectorStoreManager",
    "get_vector_store",
    "reset_vector_store",
]
