"""
Structured note generation from lecture transcripts
"""
import json
from typing import List, Dict, Any, Optional
from .schema import Chunk, StructuredNotes, OutlineItem, Reference
import logging

logger = logging.getLogger(__name__)


class NoteSummarizer:
    """Generate structured notes from lecture chunks"""
    
    def __init__(self, max_chunks_per_batch: int = 10):
        """
        Initialize the note summarizer
        
        Args:
            max_chunks_per_batch: Maximum chunks to process in one batch
        """
        self.max_chunks_per_batch = max_chunks_per_batch
    
    def generate_structured_notes(self, chunks: List[Chunk], lecture_title: str,
                                llm_call_func) -> StructuredNotes:
        """
        Generate structured notes from chunks
        
        Args:
            chunks: List of Chunk objects
            lecture_title: Title of the lecture
            llm_call_func: Function to call the LLM
            
        Returns:
            StructuredNotes object
        """
        if not chunks:
            raise ValueError("Cannot generate notes from empty chunks")
        
        # Process chunks in batches if needed
        if len(chunks) <= self.max_chunks_per_batch:
            return self._process_chunks_batch(chunks, lecture_title, llm_call_func)
        else:
            return self._process_chunks_map_reduce(chunks, lecture_title, llm_call_func)
    
    def _process_chunks_batch(self, chunks: List[Chunk], lecture_title: str,
                            llm_call_func) -> StructuredNotes:
        """
        Process all chunks in a single batch
        
        Args:
            chunks: List of Chunk objects
            lecture_title: Title of the lecture
            llm_call_func: Function to call the LLM
            
        Returns:
            StructuredNotes object
        """
        # Create context from chunks
        context = self._create_chunks_context(chunks)
        
        # Generate notes
        prompt = self._create_notes_prompt(lecture_title, context)
        
        try:
            response = llm_call_func(prompt)
            notes_data = self._parse_notes_response(response)
        except Exception as e:
            logger.error(f"Failed to generate notes: {e}")
            notes_data = self._create_fallback_notes(lecture_title, chunks)
        
        return StructuredNotes(**notes_data)
    
    def _process_chunks_map_reduce(self, chunks: List[Chunk], lecture_title: str,
                                 llm_call_func) -> StructuredNotes:
        """
        Process chunks using map-reduce approach for large datasets
        
        Args:
            chunks: List of Chunk objects
            lecture_title: Title of the lecture
            llm_call_func: Function to call the LLM
            
        Returns:
            StructuredNotes object
        """
        # Split chunks into batches
        batches = [chunks[i:i + self.max_chunks_per_batch] 
                  for i in range(0, len(chunks), self.max_chunks_per_batch)]
        
        # Process each batch (map phase)
        batch_summaries = []
        for batch in batches:
            context = self._create_chunks_context(batch)
            prompt = self._create_batch_summary_prompt(context)
            
            try:
                response = llm_call_func(prompt)
                summary = self._parse_batch_summary(response)
                batch_summaries.append(summary)
            except Exception as e:
                logger.error(f"Failed to process batch: {e}")
                batch_summaries.append(self._create_fallback_batch_summary(batch))
        
        # Combine summaries (reduce phase)
        combined_context = "\n\n".join(batch_summaries)
        prompt = self._create_final_notes_prompt(lecture_title, combined_context)
        
        try:
            response = llm_call_func(prompt)
            notes_data = self._parse_notes_response(response)
        except Exception as e:
            logger.error(f"Failed to combine summaries: {e}")
            notes_data = self._create_fallback_notes(lecture_title, chunks)
        
        return StructuredNotes(**notes_data)
    
    def _create_chunks_context(self, chunks: List[Chunk]) -> str:
        """
        Create context string from chunks
        
        Args:
            chunks: List of Chunk objects
            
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
    
    def _create_notes_prompt(self, lecture_title: str, context: str) -> str:
        """
        Create prompt for structured notes generation
        
        Args:
            lecture_title: Title of the lecture
            context: Chunks context
            
        Returns:
            Formatted prompt
        """
        return f"""SYSTEM: You write concise, well-structured lecture notes for students.
Return JSON with: title, outline (h2 + bullets), 3–5 key_terms, and short references with timestamps.
Style: concise, factual, no fluff, no duplication. Keep quotes short.

USER: You are given transcript chunks with timestamps. 
Return JSON with: title, outline (h2 + bullets), 3–5 key_terms, and short references with timestamps.
Style: concise, factual, no fluff, no duplication. Keep quotes short.

CHUNKS:
{context}

Return valid JSON in this format:
{{
  "title": "Lecture Title",
  "outline": [
    {{"h2": "Section Title", "bullets": ["bullet1", "bullet2"], "quotes": [{{"ts": "mm:ss", "text": "quote"}}]}},
    {{"h2": "Another Section", "bullets": ["bullet1", "bullet2"]}}
  ],
  "key_terms": ["term1", "term2", "term3"],
  "references": [{{"ts": "mm:ss", "summary": "brief summary"}}]
}}"""
    
    def _create_batch_summary_prompt(self, context: str) -> str:
        """
        Create prompt for batch summary generation
        
        Args:
            context: Chunks context
            
        Returns:
            Formatted prompt
        """
        return f"""SYSTEM: You summarize a portion of a lecture transcript.
Extract the main topics, key points, and important quotes with timestamps.

USER: Summarize this portion of a lecture transcript:

{context}

Return a structured summary with:
- Main topics covered
- Key points for each topic
- Important quotes with timestamps
- Key terms introduced"""
    
    def _create_final_notes_prompt(self, lecture_title: str, combined_context: str) -> str:
        """
        Create prompt for final notes generation from combined summaries
        
        Args:
            lecture_title: Title of the lecture
            combined_context: Combined batch summaries
            
        Returns:
            Formatted prompt
        """
        return f"""SYSTEM: You write concise, well-structured lecture notes for students.
Combine the provided summaries into a coherent set of notes.

USER: Combine these lecture summaries into structured notes:

{combined_context}

Return valid JSON in this format:
{{
  "title": "{lecture_title}",
  "outline": [
    {{"h2": "Section Title", "bullets": ["bullet1", "bullet2"], "quotes": [{{"ts": "mm:ss", "text": "quote"}}]}},
    {{"h2": "Another Section", "bullets": ["bullet1", "bullet2"]}}
  ],
  "key_terms": ["term1", "term2", "term3"],
  "references": [{{"ts": "mm:ss", "summary": "brief summary"}}]
}}"""
    
    def _parse_notes_response(self, response: str) -> Dict[str, Any]:
        """
        Parse LLM response into notes data
        
        Args:
            response: Raw LLM response
            
        Returns:
            Parsed notes data
        """
        try:
            # Try to extract JSON from response
            json_start = response.find('{')
            json_end = response.rfind('}') + 1
            
            if json_start >= 0 and json_end > json_start:
                json_str = response[json_start:json_end]
                return json.loads(json_str)
            else:
                raise ValueError("No JSON found in response")
        
        except (json.JSONDecodeError, ValueError) as e:
            logger.error(f"Failed to parse notes response: {e}")
            raise ValueError(f"Invalid JSON response: {e}")
    
    def _parse_batch_summary(self, response: str) -> str:
        """
        Parse batch summary response
        
        Args:
            response: Raw LLM response
            
        Returns:
            Parsed summary
        """
        # Simple parsing - just return the response as is
        return response.strip()
    
    def _create_fallback_notes(self, lecture_title: str, chunks: List[Chunk]) -> Dict[str, Any]:
        """
        Create fallback notes when LLM fails
        
        Args:
            lecture_title: Title of the lecture
            chunks: List of Chunk objects
            
        Returns:
            Fallback notes data
        """
        # Create simple outline from chunks
        outline = []
        key_terms = []
        references = []
        
        for i, chunk in enumerate(chunks[:5]):  # Limit to first 5 chunks
            start_time = chunk.ts_range[0]
            end_time = chunk.ts_range[1]
            timestamp = f"{start_time//60:.0f}:{start_time%60:02.0f}"
            
            outline.append({
                "h2": f"Section {i+1}",
                "bullets": [chunk.text[:100] + "..." if len(chunk.text) > 100 else chunk.text],
                "quotes": []
            })
            
            references.append({
                "ts": timestamp,
                "summary": chunk.text[:50] + "..." if len(chunk.text) > 50 else chunk.text
            })
        
        return {
            "title": lecture_title,
            "outline": outline,
            "key_terms": ["lecture", "notes", "transcript"],
            "references": references
        }
    
    def _create_fallback_batch_summary(self, chunks: List[Chunk]) -> str:
        """
        Create fallback batch summary
        
        Args:
            chunks: List of Chunk objects
            
        Returns:
            Fallback summary
        """
        summary_parts = []
        for chunk in chunks:
            start_time = chunk.ts_range[0]
            end_time = chunk.ts_range[1]
            timestamp = f"{start_time//60:.0f}:{start_time%60:02.0f}"
            summary_parts.append(f"[{timestamp}] {chunk.text[:100]}...")
        
        return "\n".join(summary_parts)


# Convenience function
def generate_notes(chunks: List[Chunk], lecture_title: str, llm_call_func) -> StructuredNotes:
    """
    Convenience function to generate structured notes
    
    Args:
        chunks: List of Chunk objects
        lecture_title: Title of the lecture
        llm_call_func: Function to call the LLM
        
    Returns:
        StructuredNotes object
    """
    summarizer = NoteSummarizer()
    return summarizer.generate_structured_notes(chunks, lecture_title, llm_call_func)
