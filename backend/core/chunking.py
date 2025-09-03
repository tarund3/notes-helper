"""
Text chunking strategies for lecture transcripts
"""
import re
from typing import List, Dict, Any, Tuple
from .schema import TranscriptSegment, Chunk


class TextChunker:
    """Text chunking processor for lecture transcripts"""
    
    def __init__(self, max_tokens: int = None, overlap_tokens: int = None, 
                 min_chunk_tokens: int = None, strategy: str = None):
        """
        Initialize the text chunker
        
        Args:
            max_tokens: Maximum tokens per chunk
            overlap_tokens: Number of tokens to overlap between chunks
            min_chunk_tokens: Minimum tokens per chunk
            strategy: Chunking strategy (token_based, semantic_boundaries)
        """
        from .config import get_config
        config = get_config()
        chunking_config = config.get_chunking_config()
        
        self.max_tokens = max_tokens or chunking_config.get("max_tokens", 1500)
        self.overlap_tokens = overlap_tokens or chunking_config.get("overlap_tokens", 200)
        self.min_chunk_tokens = min_chunk_tokens or chunking_config.get("min_chunk_tokens", 100)
        self.strategy = strategy or chunking_config.get("strategy", "token_based")
    
    def estimate_tokens(self, text: str) -> int:
        """
        Rough token estimation (4 chars per token is a reasonable approximation)
        
        Args:
            text: Input text
            
        Returns:
            Estimated token count
        """
        return len(text) // 4
    
    def merge_segments_by_tokens(self, segments: List[TranscriptSegment], 
                                lecture_id: str) -> List[Chunk]:
        """
        Merge transcript segments into chunks based on token count
        
        Args:
            segments: List of transcript segments
            lecture_id: Identifier for the lecture
            
        Returns:
            List of Chunk objects
        """
        if not segments:
            return []
        
        chunks = []
        current_chunk_text = ""
        current_tokens = 0
        current_start = segments[0].start
        current_end = segments[0].end
        chunk_index = 0
        
        for segment in segments:
            segment_tokens = self.estimate_tokens(segment.text)
            
            # If adding this segment would exceed max tokens, finalize current chunk
            if (current_tokens + segment_tokens > self.max_tokens and 
                current_tokens >= self.min_chunk_tokens):
                
                # Create chunk
                chunk_id = f"{lecture_id}_{chunk_index:04d}"
                chunks.append(Chunk(
                    chunk_id=chunk_id,
                    ts_range=[current_start, current_end],
                    text=current_chunk_text.strip(),
                    tokens=current_tokens,
                    metadata={
                        "lecture_id": lecture_id,
                        "chunk_index": chunk_index,
                        "strategy": "token_based"
                    }
                ))
                
                # Start new chunk with overlap
                overlap_text = self._get_overlap_text(current_chunk_text)
                current_chunk_text = overlap_text + " " + segment.text
                current_tokens = self.estimate_tokens(current_chunk_text)
                current_start = segment.start
                current_end = segment.end
                chunk_index += 1
            else:
                # Add segment to current chunk
                if current_chunk_text:
                    current_chunk_text += " " + segment.text
                else:
                    current_chunk_text = segment.text
                current_tokens += segment_tokens
                current_end = segment.end
        
        # Add final chunk if it has content
        if current_chunk_text.strip() and current_tokens >= self.min_chunk_tokens:
            chunk_id = f"{lecture_id}_{chunk_index:04d}"
            chunks.append(Chunk(
                chunk_id=chunk_id,
                ts_range=[current_start, current_end],
                text=current_chunk_text.strip(),
                tokens=current_tokens,
                metadata={
                    "lecture_id": lecture_id,
                    "chunk_index": chunk_index,
                    "strategy": "token_based"
                }
            ))
        
        return chunks
    
    def _get_overlap_text(self, text: str) -> str:
        """
        Get overlap text from the end of the current chunk
        
        Args:
            text: Current chunk text
            
        Returns:
            Overlap text
        """
        words = text.split()
        if len(words) <= self.overlap_tokens:
            return text
        
        # Take the last overlap_tokens words
        overlap_words = words[-self.overlap_tokens:]
        return " ".join(overlap_words)
    
    def chunk_by_semantic_boundaries(self, segments: List[TranscriptSegment], 
                                   lecture_id: str) -> List[Chunk]:
        """
        Chunk based on semantic boundaries (sentences, pauses, topic changes)
        
        Args:
            segments: List of transcript segments
            lecture_id: Identifier for the lecture
            
        Returns:
            List of Chunk objects
        """
        if not segments:
            return []
        
        # First, merge segments into a continuous text with timestamps
        merged_text = ""
        timestamp_map = []  # Maps character positions to timestamps
        
        for segment in segments:
            start_pos = len(merged_text)
            merged_text += segment.text + " "
            end_pos = len(merged_text)
            timestamp_map.append((start_pos, end_pos, segment.start, segment.end))
        
        # Split into sentences
        sentences = self._split_into_sentences(merged_text)
        
        chunks = []
        current_chunk_sentences = []
        current_tokens = 0
        chunk_index = 0
        
        for sentence in sentences:
            sentence_tokens = self.estimate_tokens(sentence)
            
            # If adding this sentence would exceed max tokens, finalize current chunk
            if (current_tokens + sentence_tokens > self.max_tokens and 
                current_tokens >= self.min_chunk_tokens):
                
                chunk_text = " ".join(current_chunk_sentences)
                start_time, end_time = self._get_timestamp_range(
                    chunk_text, merged_text, timestamp_map
                )
                
                chunk_id = f"{lecture_id}_{chunk_index:04d}"
                chunks.append(Chunk(
                    chunk_id=chunk_id,
                    ts_range=[start_time, end_time],
                    text=chunk_text.strip(),
                    tokens=current_tokens,
                    metadata={
                        "lecture_id": lecture_id,
                        "chunk_index": chunk_index,
                        "strategy": "semantic_boundaries"
                    }
                ))
                
                # Start new chunk with overlap
                overlap_sentences = self._get_overlap_sentences(current_chunk_sentences)
                current_chunk_sentences = overlap_sentences + [sentence]
                current_tokens = self.estimate_tokens(" ".join(current_chunk_sentences))
                chunk_index += 1
            else:
                current_chunk_sentences.append(sentence)
                current_tokens += sentence_tokens
        
        # Add final chunk
        if current_chunk_sentences and current_tokens >= self.min_chunk_tokens:
            chunk_text = " ".join(current_chunk_sentences)
            start_time, end_time = self._get_timestamp_range(
                chunk_text, merged_text, timestamp_map
            )
            
            chunk_id = f"{lecture_id}_{chunk_index:04d}"
            chunks.append(Chunk(
                chunk_id=chunk_id,
                ts_range=[start_time, end_time],
                text=chunk_text.strip(),
                tokens=current_tokens,
                metadata={
                    "lecture_id": lecture_id,
                    "chunk_index": chunk_index,
                    "strategy": "semantic_boundaries"
                }
            ))
        
        return chunks
    
    def _split_into_sentences(self, text: str) -> List[str]:
        """
        Split text into sentences
        
        Args:
            text: Input text
            
        Returns:
            List of sentences
        """
        # Simple sentence splitting - can be improved with more sophisticated NLP
        sentences = re.split(r'[.!?]+', text)
        return [s.strip() for s in sentences if s.strip()]
    
    def _get_timestamp_range(self, chunk_text: str, full_text: str, 
                           timestamp_map: List[Tuple]) -> Tuple[float, float]:
        """
        Get timestamp range for a chunk of text
        
        Args:
            chunk_text: The chunk text
            full_text: Full merged text
            timestamp_map: Mapping of character positions to timestamps
            
        Returns:
            Tuple of (start_time, end_time)
        """
        # Find the position of the chunk in the full text
        chunk_start_pos = full_text.find(chunk_text)
        if chunk_start_pos == -1:
            return 0.0, 0.0
        
        chunk_end_pos = chunk_start_pos + len(chunk_text)
        
        # Find corresponding timestamps
        start_time = 0.0
        end_time = 0.0
        
        for start_pos, end_pos, ts_start, ts_end in timestamp_map:
            if start_pos <= chunk_start_pos < end_pos:
                start_time = ts_start
            if start_pos < chunk_end_pos <= end_pos:
                end_time = ts_end
                break
        
        return start_time, end_time
    
    def _get_overlap_sentences(self, sentences: List[str]) -> List[str]:
        """
        Get overlap sentences from the end of the current chunk
        
        Args:
            sentences: Current chunk sentences
            
        Returns:
            List of overlap sentences
        """
        if len(sentences) <= 2:  # Keep at least 2 sentences for overlap
            return sentences
        
        # Take the last 2 sentences for overlap
        return sentences[-2:]


# Convenience function
def chunk_transcript(segments: List[TranscriptSegment], lecture_id: str, 
                    strategy: str = "token_based", **kwargs) -> List[Chunk]:
    """
    Convenience function to chunk transcript segments
    
    Args:
        segments: List of transcript segments
        lecture_id: Lecture identifier
        strategy: Chunking strategy ("token_based" or "semantic_boundaries")
        **kwargs: Additional arguments for the chunker
        
    Returns:
        List of Chunk objects
    """
    chunker = TextChunker(**kwargs)
    
    if strategy == "semantic_boundaries":
        return chunker.chunk_by_semantic_boundaries(segments, lecture_id)
    else:
        return chunker.merge_segments_by_tokens(segments, lecture_id)
