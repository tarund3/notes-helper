"""
Text embeddings using sentence-transformers
"""
import numpy as np
from typing import List, Union, Optional
from sentence_transformers import SentenceTransformer
import logging

logger = logging.getLogger(__name__)


class EmbeddingModel:
    """Text embedding model using sentence-transformers"""
    
    def __init__(self, model_name: str = None, 
                 normalize_embeddings: bool = None, batch_size: int = None):
        """
        Initialize the embedding model
        
        Args:
            model_name: Name of the sentence-transformers model
            normalize_embeddings: Whether to normalize embeddings to unit length
            batch_size: Batch size for encoding
        """
        from .config import get_config
        config = get_config()
        embedding_config = config.get_embedding_config()
        
        self.model_name = model_name or embedding_config.get("name", "all-MiniLM-L6-v2")
        self.normalize_embeddings = normalize_embeddings if normalize_embeddings is not None else embedding_config.get("normalize", True)
        self.batch_size = batch_size or embedding_config.get("batch_size", 32)
        self.model = None
        self._load_model()
    
    def _load_model(self):
        """Load the sentence-transformers model"""
        try:
            self.model = SentenceTransformer(self.model_name)
            logger.info(f"Loaded embedding model: {self.model_name}")
        except Exception as e:
            logger.error(f"Failed to load embedding model {self.model_name}: {e}")
            raise
    
    def encode(self, texts: Union[str, List[str]], 
               batch_size: int = 32) -> np.ndarray:
        """
        Encode texts to embeddings
        
        Args:
            texts: Single text or list of texts to encode
            batch_size: Batch size for encoding
            
        Returns:
            Numpy array of embeddings
        """
        if isinstance(texts, str):
            texts = [texts]
        
        try:
            embeddings = self.model.encode(
                texts,
                normalize_embeddings=self.normalize_embeddings,
                batch_size=batch_size,
                show_progress_bar=len(texts) > 10
            )
            return embeddings
        except Exception as e:
            logger.error(f"Failed to encode texts: {e}")
            raise
    
    def encode_single(self, text: str) -> np.ndarray:
        """
        Encode a single text to embedding
        
        Args:
            text: Text to encode
            
        Returns:
            Numpy array of single embedding
        """
        return self.encode([text])[0]
    
    def get_embedding_dimension(self) -> int:
        """
        Get the dimension of embeddings produced by this model
        
        Returns:
            Embedding dimension
        """
        if self.model is None:
            self._load_model()
        
        # Get dimension by encoding a dummy text
        dummy_embedding = self.encode_single("dummy")
        return len(dummy_embedding)
    
    def similarity(self, text1: str, text2: str) -> float:
        """
        Compute cosine similarity between two texts
        
        Args:
            text1: First text
            text2: Second text
            
        Returns:
            Cosine similarity score
        """
        emb1 = self.encode_single(text1)
        emb2 = self.encode_single(text2)
        
        # Compute cosine similarity
        similarity = np.dot(emb1, emb2) / (np.linalg.norm(emb1) * np.linalg.norm(emb2))
        return float(similarity)
    
    def get_model_info(self) -> dict:
        """
        Get information about the loaded model
        
        Returns:
            Dictionary with model information
        """
        return {
            "model_name": self.model_name,
            "normalize_embeddings": self.normalize_embeddings,
            "embedding_dimension": self.get_embedding_dimension()
        }


# Global embedding model instance
_embedding_model: Optional[EmbeddingModel] = None


def get_embedding_model(model_name: str = "all-MiniLM-L6-v2", 
                       normalize_embeddings: bool = True) -> EmbeddingModel:
    """
    Get or create the global embedding model instance
    
    Args:
        model_name: Name of the sentence-transformers model
        normalize_embeddings: Whether to normalize embeddings
        
    Returns:
        EmbeddingModel instance
    """
    global _embedding_model
    
    if _embedding_model is None or _embedding_model.model_name != model_name:
        _embedding_model = EmbeddingModel(model_name, normalize_embeddings)
    
    return _embedding_model


def encode_texts(texts: Union[str, List[str]], 
                model_name: str = "all-MiniLM-L6-v2",
                normalize_embeddings: bool = True,
                batch_size: int = 32) -> np.ndarray:
    """
    Convenience function to encode texts to embeddings
    
    Args:
        texts: Single text or list of texts to encode
        model_name: Name of the sentence-transformers model
        normalize_embeddings: Whether to normalize embeddings
        batch_size: Batch size for encoding
        
    Returns:
        Numpy array of embeddings
    """
    model = get_embedding_model(model_name, normalize_embeddings)
    return model.encode(texts, batch_size)


def encode_single_text(text: str, 
                      model_name: str = "all-MiniLM-L6-v2",
                      normalize_embeddings: bool = True) -> np.ndarray:
    """
    Convenience function to encode a single text to embedding
    
    Args:
        text: Text to encode
        model_name: Name of the sentence-transformers model
        normalize_embeddings: Whether to normalize embeddings
        
    Returns:
        Numpy array of single embedding
    """
    model = get_embedding_model(model_name, normalize_embeddings)
    return model.encode_single(text)
