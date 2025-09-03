"""
Pydantic models for the Lecture Note Synthesizer
"""
from typing import List, Dict, Any, Optional, Union
from pydantic import BaseModel, Field
import uuid


class TranscriptSegment(BaseModel):
    """A single segment of transcribed audio with timestamp"""
    start: float = Field(..., description="Start time in seconds")
    end: float = Field(..., description="End time in seconds")
    text: str = Field(..., description="Transcribed text")
    speaker: Optional[str] = Field(None, description="Speaker identifier (S0, S1, etc.)")


class Chunk(BaseModel):
    """A processed chunk of text with embeddings and metadata"""
    chunk_id: str = Field(..., description="Unique identifier for the chunk")
    ts_range: List[float] = Field(..., description="Time range [start, end] in seconds")
    text: str = Field(..., description="Chunk text content")
    tokens: int = Field(..., description="Number of tokens in the chunk")
    emb: Optional[List[float]] = Field(None, description="Embedding vector")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")


class OutlineItem(BaseModel):
    """A section in the structured notes outline"""
    h2: str = Field(..., description="Section heading")
    bullets: List[str] = Field(..., description="Bullet points for this section")
    quotes: Optional[List[Dict[str, str]]] = Field(None, description="Key quotes with timestamps")


class Reference(BaseModel):
    """A reference to a specific timestamp in the lecture"""
    ts: str = Field(..., description="Timestamp in mm:ss format")
    summary: str = Field(..., description="Brief summary of what happens at this timestamp")


class StructuredNotes(BaseModel):
    """Structured lecture notes with outline and key information"""
    title: str = Field(..., description="Lecture title")
    outline: List[OutlineItem] = Field(..., description="Structured outline with sections")
    key_terms: List[str] = Field(..., description="Key terms and concepts")
    references: List[Reference] = Field(..., description="Important timestamp references")


class Lecture(BaseModel):
    """A complete lecture with all processed data"""
    lecture_id: str = Field(default_factory=lambda: str(uuid.uuid4()), description="Unique lecture identifier")
    title: str = Field(..., description="Lecture title")
    audio_path: Optional[str] = Field(None, description="Path to original audio file")
    transcript: List[TranscriptSegment] = Field(default_factory=list, description="Transcribed segments")
    chunks: List[Chunk] = Field(default_factory=list, description="Processed text chunks")
    structured_notes: Optional[StructuredNotes] = Field(None, description="Generated structured notes")
    created_at: str = Field(..., description="Creation timestamp")
    status: str = Field(default="uploaded", description="Processing status")


class QAResponse(BaseModel):
    """Response to a question about the lecture"""
    answer: str = Field(..., description="Direct answer to the question")
    sources: List[Dict[str, Union[str, float]]] = Field(..., description="Source chunks with timestamps")
    confidence: Optional[float] = Field(None, description="Confidence score for the answer")


class Flashcard(BaseModel):
    """A flashcard for studying"""
    type: str = Field(..., description="Card type: 'qa' or 'cloze'")
    front: str = Field(..., description="Front of the card")
    back: str = Field(..., description="Back of the card")
    source_ts: Optional[str] = Field(None, description="Source timestamp")


class UploadResponse(BaseModel):
    """Response after uploading a lecture"""
    lecture_id: str = Field(..., description="Unique identifier for the uploaded lecture")
    status: str = Field(..., description="Upload status")
    message: str = Field(..., description="Status message")


class ProcessResponse(BaseModel):
    """Response after processing a lecture"""
    lecture_id: str = Field(..., description="Lecture identifier")
    status: str = Field(..., description="Processing status")
    message: str = Field(..., description="Status message")
    data: Optional[Dict[str, Any]] = Field(None, description="Additional data")
