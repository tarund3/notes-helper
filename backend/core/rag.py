"""
Retrieval-Augmented Generation (RAG) for lecture Q&A
"""
import os
from typing import List, Dict, Any, Optional, Tuple
import numpy as np
from .schema import Chunk, QAResponse
from .embeddings import get_embedding_model
from .index import FAISSIndex
import logging

logger = logging.getLogger(__name__)


class RAGProcessor:
    """Retrieval-Augmented Generation processor for lecture Q&A"""
    
    def __init__(self, embedding_model_name: str = "all-MiniLM-L6-v2", 
                 index_type: str = "flat"):
        """
        Initialize RAG processor
        
        Args:
            embedding_model_name: Name of the embedding model
            index_type: Type of FAISS index
        """
        self.embedding_model = get_embedding_model(embedding_model_name)
        self.index_type = index_type
        self.index = None
        self.chunks = []
    
    def build_index(self, chunks: List[Chunk], index_path: str = None):
        """
        Build FAISS index from chunks
        
        Args:
            chunks: List of Chunk objects
            index_path: Optional path to save the index
        """
        if not chunks:
            raise ValueError("Cannot build index with empty chunks")
        
        self.chunks = chunks
        
        # Extract texts and metadata
        texts = [chunk.text for chunk in chunks]
        metadata = [chunk.metadata for chunk in chunks]
        
        # Generate embeddings
        logger.info(f"Generating embeddings for {len(texts)} chunks...")
        embeddings = self.embedding_model.encode(texts)
        
        # Build FAISS index
        logger.info("Building FAISS index...")
        self.index = FAISSIndex(embeddings.shape[1], self.index_type)
        self.index.add_vectors(embeddings, metadata)
        
        # Save index if path provided
        if index_path:
            self.save_index(index_path)
        
        logger.info(f"Built index with {len(chunks)} chunks")
    
    def load_index(self, index_path: str, chunks: List[Chunk] = None):
        """
        Load FAISS index from disk
        
        Args:
            index_path: Path to the index file
            chunks: Optional chunks to load (if not provided, will try to load from metadata)
        """
        if not os.path.exists(index_path):
            raise FileNotFoundError(f"Index file not found: {index_path}")
        
        # Load index
        self.index = FAISSIndex(0)  # Dimension will be set by load
        self.index.load(index_path)
        
        # Load chunks if provided
        if chunks:
            self.chunks = chunks
        else:
            # Try to reconstruct chunks from metadata
            self.chunks = self._reconstruct_chunks_from_metadata()
        
        logger.info(f"Loaded index with {len(self.chunks)} chunks")
    
    def _reconstruct_chunks_from_metadata(self) -> List[Chunk]:
        """
        Reconstruct chunks from index metadata (fallback method)
        
        Returns:
            List of Chunk objects
        """
        chunks = []
        for i, metadata in enumerate(self.index.chunk_metadata):
            chunk = Chunk(
                chunk_id=metadata.get('chunk_id', f'chunk_{i}'),
                ts_range=metadata.get('ts_range', [0.0, 0.0]),
                text=metadata.get('text', ''),
                tokens=metadata.get('tokens', 0),
                metadata=metadata
            )
            chunks.append(chunk)
        return chunks
    
    def retrieve(self, question: str, k: int = 5) -> List[Chunk]:
        """
        Retrieve relevant chunks for a question
        
        Args:
            question: Question to retrieve chunks for
            k: Number of chunks to retrieve
            
        Returns:
            List of relevant Chunk objects
        """
        if self.index is None:
            raise ValueError("Index not built or loaded")
        
        # Encode question
        question_embedding = self.embedding_model.encode_single(question)
        
        # Search index
        distances, indices, metadata_results = self.index.search_single(question_embedding, k)
        
        # Get relevant chunks
        relevant_chunks = []
        for i, (distance, idx, metadata) in enumerate(zip(distances, indices, metadata_results)):
            if idx >= 0 and idx < len(self.chunks):
                chunk = self.chunks[idx]
                # Add similarity score to metadata
                chunk.metadata['similarity_score'] = float(distance)
                relevant_chunks.append(chunk)
        
        return relevant_chunks
    
    def compose_context(self, chunks: List[Chunk]) -> str:
        """
        Compose context string from retrieved chunks
        
        Args:
            chunks: List of retrieved chunks
            
        Returns:
            Formatted context string
        """
        context_parts = []
        for chunk in chunks:
            start_time = chunk.ts_range[0]
            end_time = chunk.ts_range[1]
            timestamp = f"{start_time:.0f}-{end_time:.0f}"
            context_parts.append(f"[{timestamp}] {chunk.text}")
        
        return "\n\n".join(context_parts)
    
    def generate_answer(self, question: str, chunks: List[Chunk], 
                       llm_call_func) -> QAResponse:
        """
        Generate answer using retrieved chunks and LLM
        
        Args:
            question: Question to answer
            chunks: Retrieved relevant chunks
            llm_call_func: Function to call the LLM
            
        Returns:
            QAResponse object
        """
        if not chunks:
            return QAResponse(
                answer="I don't see this information in the lecture.",
                sources=[],
                confidence=0.0
            )
        
        # Compose context
        context = self.compose_context(chunks)
        
        # Create prompt
        prompt = self._create_qa_prompt(question, context)
        
        # Call LLM
        try:
            response = llm_call_func(prompt)
            answer = self._extract_answer(response)
        except Exception as e:
            logger.error(f"LLM call failed: {e}")
            answer = "I encountered an error while processing your question."
        
        # Format sources
        sources = []
        for chunk in chunks:
            sources.append({
                "chunk_id": chunk.chunk_id,
                "start_time": chunk.ts_range[0],
                "end_time": chunk.ts_range[1],
                "similarity_score": chunk.metadata.get('similarity_score', 0.0),
                "text_preview": chunk.text[:100] + "..." if len(chunk.text) > 100 else chunk.text
            })
        
        return QAResponse(
            answer=answer,
            sources=sources,
            confidence=chunks[0].metadata.get('similarity_score', 0.0) if chunks else 0.0
        )
    
    def _create_qa_prompt(self, question: str, context: str) -> str:
        """
        Create prompt for Q&A generation
        
        Args:
            question: Question to answer
            context: Retrieved context
            
        Returns:
            Formatted prompt
        """
        return f"""SYSTEM: You answer questions grounded ONLY in the provided context from a lecture transcript.
If uncertain or if the information is not in the context, say "I don't see this in the lecture."
Be concise and direct in your answers.

USER: Question: {question}

CONTEXT (top-k retrieved, include timestamps):
{context}

Return:
- direct answer (2–4 sentences)
- "Where in lecture": list of [start→end] mm:ss links (from metadata)"""
    
    def _extract_answer(self, response: str) -> str:
        """
        Extract answer from LLM response
        
        Args:
            response: Raw LLM response
            
        Returns:
            Extracted answer
        """
        # Simple extraction - look for the main answer before "Where in lecture"
        lines = response.split('\n')
        answer_lines = []
        
        for line in lines:
            if "Where in lecture" in line.lower():
                break
            if line.strip() and not line.startswith("SYSTEM:") and not line.startswith("USER:"):
                answer_lines.append(line.strip())
        
        return " ".join(answer_lines).strip()
    
    def save_index(self, index_path: str):
        """
        Save the current index to disk
        
        Args:
            index_path: Path to save the index
        """
        if self.index is None:
            raise ValueError("No index to save")
        
        self.index.save(index_path)
        logger.info(f"Saved index to {index_path}")
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the RAG processor
        
        Returns:
            Dictionary with statistics
        """
        stats = {
            "embedding_model": self.embedding_model.get_model_info(),
            "index_type": self.index_type,
            "chunks_count": len(self.chunks)
        }
        
        if self.index:
            stats.update(self.index.get_stats())
        
        return stats


# Convenience functions
def create_rag_processor(chunks: List[Chunk], embedding_model_name: str = "all-MiniLM-L6-v2",
                        index_type: str = "flat", index_path: str = None) -> RAGProcessor:
    """
    Create and build a RAG processor
    
    Args:
        chunks: List of Chunk objects
        embedding_model_name: Name of the embedding model
        index_type: Type of FAISS index
        index_path: Optional path to save the index
        
    Returns:
        RAGProcessor instance
    """
    processor = RAGProcessor(embedding_model_name, index_type)
    processor.build_index(chunks, index_path)
    return processor


def load_rag_processor(index_path: str, chunks: List[Chunk] = None,
                      embedding_model_name: str = "all-MiniLM-L6-v2") -> RAGProcessor:
    """
    Load a RAG processor from disk
    
    Args:
        index_path: Path to the index file
        chunks: Optional chunks to load
        embedding_model_name: Name of the embedding model
        
    Returns:
        RAGProcessor instance
    """
    processor = RAGProcessor(embedding_model_name)
    processor.load_index(index_path, chunks)
    return processor
