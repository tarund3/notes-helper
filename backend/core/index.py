"""
FAISS vector index for semantic search
"""
import os
import pickle
import numpy as np
import faiss
from typing import List, Tuple, Optional, Dict, Any
import logging

logger = logging.getLogger(__name__)


class FAISSIndex:
    """FAISS vector index for semantic search"""
    
    def __init__(self, dimension: int, index_type: str = "flat"):
        """
        Initialize FAISS index
        
        Args:
            dimension: Embedding dimension
            index_type: Type of FAISS index ("flat", "ivf", "hnsw")
        """
        self.dimension = dimension
        self.index_type = index_type
        self.index = None
        self.chunk_metadata = []  # Store metadata for each vector
        self._create_index()
    
    def _create_index(self):
        """Create FAISS index based on type"""
        if self.index_type == "flat":
            # Exact search using inner product (for normalized embeddings)
            self.index = faiss.IndexFlatIP(self.dimension)
        elif self.index_type == "ivf":
            # Inverted file index for faster search on large datasets
            nlist = 100  # Number of clusters
            quantizer = faiss.IndexFlatIP(self.dimension)
            self.index = faiss.IndexIVFFlat(quantizer, self.dimension, nlist)
        elif self.index_type == "hnsw":
            # Hierarchical Navigable Small World graph
            self.index = faiss.IndexHNSWFlat(self.dimension, 32)
        else:
            raise ValueError(f"Unsupported index type: {self.index_type}")
        
        logger.info(f"Created FAISS index: {self.index_type}, dimension: {self.dimension}")
    
    def add_vectors(self, vectors: np.ndarray, metadata: List[Dict[str, Any]] = None):
        """
        Add vectors to the index
        
        Args:
            vectors: Numpy array of vectors to add
            metadata: Optional metadata for each vector
        """
        if vectors.shape[1] != self.dimension:
            raise ValueError(f"Vector dimension {vectors.shape[1]} doesn't match index dimension {self.dimension}")
        
        # Ensure vectors are float32
        vectors = vectors.astype(np.float32)
        
        # Train index if needed (for IVF)
        if self.index_type == "ivf" and not self.index.is_trained:
            logger.info("Training IVF index...")
            self.index.train(vectors)
        
        # Add vectors to index
        self.index.add(vectors)
        
        # Store metadata
        if metadata is None:
            metadata = [{} for _ in range(len(vectors))]
        self.chunk_metadata.extend(metadata)
        
        logger.info(f"Added {len(vectors)} vectors to index. Total: {self.index.ntotal}")
    
    def search(self, query_vectors: np.ndarray, k: int = 5) -> Tuple[np.ndarray, np.ndarray, List[List[Dict]]]:
        """
        Search for similar vectors
        
        Args:
            query_vectors: Query vectors to search for
            k: Number of nearest neighbors to return
            
        Returns:
            Tuple of (distances, indices, metadata)
        """
        if self.index.ntotal == 0:
            logger.warning("Index is empty")
            return np.array([]), np.array([]), []
        
        # Ensure query vectors are float32
        query_vectors = query_vectors.astype(np.float32)
        
        # Search
        distances, indices = self.index.search(query_vectors, min(k, self.index.ntotal))
        
        # Get metadata for returned indices
        metadata_results = []
        for i, query_indices in enumerate(indices):
            query_metadata = []
            for idx in query_indices:
                if idx >= 0 and idx < len(self.chunk_metadata):  # Valid index
                    query_metadata.append(self.chunk_metadata[idx])
                else:
                    query_metadata.append({})
            metadata_results.append(query_metadata)
        
        return distances, indices, metadata_results
    
    def search_single(self, query_vector: np.ndarray, k: int = 5) -> Tuple[np.ndarray, np.ndarray, List[Dict]]:
        """
        Search for a single query vector
        
        Args:
            query_vector: Single query vector
            k: Number of nearest neighbors to return
            
        Returns:
            Tuple of (distances, indices, metadata)
        """
        if query_vector.ndim == 1:
            query_vector = query_vector.reshape(1, -1)
        
        distances, indices, metadata_results = self.search(query_vector, k)
        
        # Return single query results
        if len(distances) > 0:
            return distances[0], indices[0], metadata_results[0]
        else:
            return np.array([]), np.array([]), []
    
    def save(self, index_path: str, metadata_path: str = None):
        """
        Save index and metadata to disk
        
        Args:
            index_path: Path to save the FAISS index
            metadata_path: Path to save metadata (optional)
        """
        # Save FAISS index
        faiss.write_index(self.index, index_path)
        
        # Save metadata
        if metadata_path is None:
            metadata_path = index_path.replace('.index', '_metadata.pkl')
        
        with open(metadata_path, 'wb') as f:
            pickle.dump(self.chunk_metadata, f)
        
        logger.info(f"Saved index to {index_path} and metadata to {metadata_path}")
    
    def load(self, index_path: str, metadata_path: str = None):
        """
        Load index and metadata from disk
        
        Args:
            index_path: Path to load the FAISS index from
            metadata_path: Path to load metadata from (optional)
        """
        if not os.path.exists(index_path):
            raise FileNotFoundError(f"Index file not found: {index_path}")
        
        # Load FAISS index
        self.index = faiss.read_index(index_path)
        self.dimension = self.index.d
        
        # Load metadata
        if metadata_path is None:
            metadata_path = index_path.replace('.index', '_metadata.pkl')
        
        if os.path.exists(metadata_path):
            with open(metadata_path, 'rb') as f:
                self.chunk_metadata = pickle.load(f)
        else:
            logger.warning(f"Metadata file not found: {metadata_path}")
            self.chunk_metadata = []
        
        logger.info(f"Loaded index from {index_path} with {len(self.chunk_metadata)} metadata entries")
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the index
        
        Returns:
            Dictionary with index statistics
        """
        return {
            "index_type": self.index_type,
            "dimension": self.dimension,
            "total_vectors": self.index.ntotal,
            "is_trained": getattr(self.index, 'is_trained', True),
            "metadata_entries": len(self.chunk_metadata)
        }


def build_faiss_index(vectors: np.ndarray, metadata: List[Dict[str, Any]] = None,
                     index_type: str = "flat") -> FAISSIndex:
    """
    Convenience function to build a FAISS index
    
    Args:
        vectors: Numpy array of vectors
        metadata: Optional metadata for each vector
        index_type: Type of FAISS index
        
    Returns:
        FAISSIndex instance
    """
    if len(vectors) == 0:
        raise ValueError("Cannot build index with empty vectors")
    
    dimension = vectors.shape[1]
    index = FAISSIndex(dimension, index_type)
    index.add_vectors(vectors, metadata)
    
    return index


def load_faiss_index(index_path: str, metadata_path: str = None) -> FAISSIndex:
    """
    Convenience function to load a FAISS index
    
    Args:
        index_path: Path to the index file
        metadata_path: Path to the metadata file
        
    Returns:
        FAISSIndex instance
    """
    # Create a dummy index to get the dimension
    dummy_index = faiss.read_index(index_path)
    dimension = dummy_index.d
    
    # Create new index instance and load
    index = FAISSIndex(dimension)
    index.load(index_path, metadata_path)
    
    return index
