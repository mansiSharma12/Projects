"""
Vector Store Manager for RAG (Retrieval Augmented Generation)

Manages FAISS index for semantic search over HR best practices documents.
Converts text to embeddings using sentence-transformers and enables
efficient similarity search to find relevant best practices for resume analysis.


Method	What it Does	Why it Matters
load_best_practices()	Reads all .txt files from disk into memory	Needs raw text before embedding
_load_embedder()	Loads sentence-transformers model once (lazy)	Large model, load only when needed
build_index()	Embeds documents → Creates FAISS → Saves to disk	One-time setup cost
search(query, k=5)	Embeds query → Finds k nearest documents	Main search operation
get_vector_store()	Returns singleton (only one instance ever)	Prevents duplicate models/indices
"""

import logging
from pathlib import Path
from typing import List, Optional

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

from src.config import get_settings


class VectorStoreManager:
    """
    Manages FAISS vector store for semantic search over best practices documents.
    
    Workflow:
    1. Load best practices .txt files from disk
    2. Embed each document using sentence-transformers
    3. Build FAISS index for efficient similarity search
    4. Save index to disk for reuse
    5. On each query, embed query text and search FAISS index
    
    Attributes:
        embedding_model_name (str): HuggingFace model name for embeddings
        best_practices_path (Path): Directory containing .txt best practices files
        vector_store_path (Path): Directory to save/load FAISS index
        index_name (str): Name of the index file (without extension)
        embedder (SentenceTransformer): Lazy-loaded embedding model
        index (faiss.Index): FAISS index for similarity search
        documents (List[str]): Loaded best practices documents
    """
    
    def __init__(
        self,
        embedding_model_name: str,
        best_practices_path: str,
        vector_store_path: str,
        index_name: str = "resume_validator"
    ):
        """
        Initialize VectorStoreManager.
        
        Args:
            embedding_model_name: Model identifier (e.g., 'sentence-transformers/all-MiniLM-L6-v2')
            best_practices_path: Path to directory with best practices .txt files
            vector_store_path: Path to save/load FAISS index
            index_name: Base name for index file (saved as {index_name}.bin)
        """
        self.embedding_model_name = embedding_model_name
        self.best_practices_path = Path(best_practices_path)
        self.vector_store_path = Path(vector_store_path)
        self.index_name = index_name
        
        # Lazy-loaded components
        self.embedder: Optional[SentenceTransformer] = None
        self.index: Optional[faiss.Index] = None
        self.documents: List[str] = []
        
        self.logger = logging.getLogger(__name__)
    
    def _load_embedder(self) -> SentenceTransformer:
        """
        Lazy load sentence transformer model on first use.
        
        Returns:
            SentenceTransformer: Loaded embedding model
        """
        if self.embedder is None:
            self.logger.info(f"Loading embedding model: {self.embedding_model_name}")
            self.embedder = SentenceTransformer(self.embedding_model_name)
            self.logger.info(f"Model loaded. Embedding dimension: {self.embedder.get_sentence_embedding_dimension()}")
        
        return self.embedder
    
    def load_best_practices(self) -> List[str]:
        """
        Load all best practices documents from disk.
        
        Reads all .txt files from best_practices_path in sorted order.
        Each file is expected to be a single coherent best practices guide.
        
        Returns:
            List[str]: List of document texts
            
        Raises:
            FileNotFoundError: If best_practices_path does not exist
        """
        if not self.best_practices_path.exists():
            self.logger.error(f"Best practices path not found: {self.best_practices_path}")
            raise FileNotFoundError(f"Best practices directory not found: {self.best_practices_path}")
        
        documents = []
        txt_files = sorted(self.best_practices_path.glob("*.txt"))
        
        if not txt_files:
            self.logger.warning(f"No .txt files found in {self.best_practices_path}")
            return documents
        
        for txt_file in txt_files:
            try:
                with open(txt_file, 'r', encoding='utf-8') as f:
                    content = f.read().strip()
                    if content:  # Only add non-empty documents
                        documents.append(content)
                        self.logger.info(f"Loaded best practice: {txt_file.name} ({len(content)} characters)")
            except Exception as e:
                self.logger.error(f"Error loading {txt_file.name}: {e}")
                raise
        
        self.documents = documents
        self.logger.info(f"Loaded {len(documents)} best practices documents")
        return documents
    
    def build_index(self, force_rebuild: bool = False) -> None:
        """
        Build FAISS index from best practices documents.
        
        Steps:
        1. Check if index already exists (unless force_rebuild=True)
        2. Load best practices documents if not loaded
        3. Load embedding model
        4. Embed all documents using sentence-transformers
        5. Create FAISS index with L2 distance metric
        6. Save index to disk
        
        Args:
            force_rebuild: If True, rebuild index even if it exists on disk
            
        Raises:
            ValueError: If no documents found to index
            Exception: If embedding or index creation fails
        """
        # Check if index exists and is up-to-date
        index_path = self.vector_store_path / f"{self.index_name}.bin"
        
        if index_path.exists() and not force_rebuild:
            self.logger.info(f"Index already exists at {index_path}, loading from disk")
            self.load_index()
            return
        
        # Load documents if not already loaded
        if not self.documents:
            self.load_best_practices()
        
        if not self.documents:
            self.logger.error("No documents to index. Cannot build index.")
            raise ValueError("No best practices documents found to index")
        
        # Load embedder
        embedder = self._load_embedder()
        
        # Embed all documents
        self.logger.info(f"Embedding {len(self.documents)} documents...")
        embeddings = embedder.encode(self.documents, show_progress_bar=True, convert_to_numpy=True)
        
        # embeddings shape: (num_documents, embedding_dimension)
        # Example: (6, 384) for 6 documents with MiniLM model
        
        # Create FAISS index with L2 distance metric
        embedding_dimension = embeddings.shape[1]
        self.index = faiss.IndexFlatL2(embedding_dimension)
        
        # Convert to float32 (FAISS requirement)
        embeddings_float32 = embeddings.astype(np.float32)
        self.index.add(embeddings_float32)
        
        self.logger.info(
            f"FAISS index created with {self.index.ntotal} vectors, "
            f"dimension {embedding_dimension}"
        )
        
        # Save index to disk
        self.save_index()
    
    def save_index(self) -> None:
        """
        Save FAISS index to disk.
        
        Creates vector_store_path directory if it doesn't exist.
        Saves as {index_name}.bin in the vector_store_path directory.
        
        Raises:
            ValueError: If index is None
        """
        if self.index is None:
            self.logger.error("Cannot save: index is None (build index first)")
            raise ValueError("Index not built. Call build_index() first.")
        
        # Create directory if needed
        self.vector_store_path.mkdir(parents=True, exist_ok=True)
        
        index_path = self.vector_store_path / f"{self.index_name}.bin"
        faiss.write_index(self.index, str(index_path))
        self.logger.info(f"Index saved to {index_path}")
    
    def load_index(self) -> bool:
        """
        Load FAISS index from disk.
        
        Also loads best practices documents (for retrieval mapping).
        If index file doesn't exist, logs warning and returns False.
        
        Returns:
            bool: True if loaded successfully, False otherwise
            
        Raises:
            Exception: If index file is corrupted
        """
        index_path = self.vector_store_path / f"{self.index_name}.bin"
        
        if not index_path.exists():
            self.logger.warning(f"Index file not found: {index_path}")
            return False
        
        try:
            self.index = faiss.read_index(str(index_path))
            self.logger.info(
                f"Index loaded from {index_path} "
                f"({self.index.ntotal} vectors)"
            )
            
            # Load documents for reference (needed for search results)
            if not self.documents:
                self.load_best_practices()
            
            return True
        except Exception as e:
            self.logger.error(f"Error loading index: {e}")
            raise
    
    def search(self, query: str, k: int = 5) -> List[str]:
        """
        Search FAISS index for top k most similar documents.
        
        Workflow:
        1. Embed query text using same model as documents
        2. Search FAISS index with L2 distance (lower = more similar)
        3. Return top k matching documents from self.documents
        
        Args:
            query: Query text (e.g., resume + job description)
            k: Number of most similar documents to return (default: 5)
            
        Returns:
            List[str]: Top k most similar documents
            
        Raises:
            ValueError: If index not initialized
            Exception: If search fails
        """
        if self.index is None:
            self.logger.error("Index not loaded. Call build_index() first.")
            raise ValueError("Vector store index not initialized. Call build_index() first.")
        
        if not self.documents:
            self.logger.error("Documents not loaded. Cannot return results.")
            raise ValueError("Best practices documents not loaded.")
        
        embedder = self._load_embedder()
        
        # Embed query
        query_embedding = embedder.encode([query], convert_to_numpy=True)[0]
        
        # Search FAISS (L2 distance)
        k_actual = min(k, self.index.ntotal)
        distances, indices = self.index.search(
            np.array([query_embedding]).astype(np.float32),
            k_actual
        )
        
        # Retrieve documents
        results = [self.documents[idx] for idx in indices[0]]
        
        self.logger.debug(
            f"Search query returned {len(results)} results "
            f"(distances: {distances[0][:min(3, len(distances[0]))]})"
        )
        
        return results


# Global singleton instance
_vector_store_instance: Optional[VectorStoreManager] = None


def get_vector_store() -> VectorStoreManager:
    """
    Get or create vector store singleton instance.
    
    Lazy initializes on first call:
    1. Loads settings from config
    2. Creates VectorStoreManager with config paths
    3. Builds or loads index
    
    Returns:
        VectorStoreManager: Singleton instance
        
    Raises:
        Exception: If vector store initialization fails
    """
    global _vector_store_instance
    
    if _vector_store_instance is None:
        settings = get_settings()
        
        _vector_store_instance = VectorStoreManager(
            embedding_model_name=settings.embedding_model_name,
            best_practices_path=settings.best_practices_path,
            vector_store_path=settings.vector_store_path,
            index_name=settings.faiss_index_name
        )
        
        # Build or load index on first use
        _vector_store_instance.build_index()
    
    return _vector_store_instance


def reset_vector_store() -> None:
    """
    Reset the global vector store instance (useful for testing).
    
    Clears the singleton so next call to get_vector_store() creates new instance.
    """
    global _vector_store_instance
    _vector_store_instance = None
