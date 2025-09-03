"""
FastAPI backend for Lecture Note Synthesizer
"""
import os
import uuid
import json
import logging
from pathlib import Path
from typing import List, Optional, Dict, Any
from datetime import datetime

from fastapi import FastAPI, File, UploadFile, HTTPException, Depends, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from core.schema import (
    Lecture, TranscriptSegment, Chunk, StructuredNotes, 
    QAResponse, Flashcard, UploadResponse, ProcessResponse
)
from core.asr import ASRProcessor
from core.chunking import TextChunker
from core.embeddings import get_embedding_model
from core.index import FAISSIndex
from core.rag import RAGProcessor
from core.summarize import NoteSummarizer
from core.flashcards import FlashcardGenerator
from core.agent import get_agent
from core.scheduler import ReviewRating

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title="Lecture Note Synthesizer",
    description="AI-powered lecture transcription, summarization, and Q&A",
    version="1.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global storage for lectures (in production, use a proper database)
lectures_db: Dict[str, Lecture] = {}
rag_processors: Dict[str, RAGProcessor] = {}

# Configuration
UPLOAD_DIR = Path("backend/data/raw")
PROCESSED_DIR = Path("backend/data/processed")
INDEX_DIR = Path("backend/data/index")

# Create directories
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
INDEX_DIR.mkdir(parents=True, exist_ok=True)


class MockLLM:
    """Mock LLM for demo purposes - replace with actual LLM integration"""
    
    def __init__(self):
        self.call_count = 0
    
    def call(self, prompt: str) -> str:
        """Mock LLM call - returns a simple response"""
        self.call_count += 1
        
        if "structured notes" in prompt.lower() or "outline" in prompt.lower():
            return self._mock_notes_response()
        elif "flashcard" in prompt.lower():
            return self._mock_flashcard_response()
        elif "question" in prompt.lower() or "answer" in prompt.lower():
            return self._mock_qa_response()
        else:
            return "This is a mock response from the LLM."
    
    def _mock_notes_response(self) -> str:
        """Mock response for notes generation"""
        return json.dumps({
            "title": "Lecture - Machine Learning Fundamentals",
            "outline": [
                {
                    "h2": "Introduction to Machine Learning",
                    "bullets": [
                        "Definition of machine learning",
                        "Types of learning: supervised, unsupervised, reinforcement",
                        "Applications in real-world problems"
                    ],
                    "quotes": [{"ts": "02:15", "text": "Machine learning is the study of algorithms that can learn from data"}]
                },
                {
                    "h2": "Linear Regression",
                    "bullets": [
                        "Simple linear regression model",
                        "Cost function and gradient descent",
                        "Overfitting and regularization"
                    ],
                    "quotes": [{"ts": "15:30", "text": "Linear regression is the foundation of many machine learning algorithms"}]
                }
            ],
            "key_terms": ["machine learning", "linear regression", "gradient descent", "overfitting"],
            "references": [
                {"ts": "02:15", "summary": "Introduction to ML concepts"},
                {"ts": "15:30", "summary": "Linear regression explanation"}
            ]
        })
    
    def _mock_flashcard_response(self) -> str:
        """Mock response for flashcard generation"""
        return json.dumps([
            {
                "type": "qa",
                "front": "What is machine learning?",
                "back": "The study of algorithms that can learn from data",
                "source_ts": "02:15"
            },
            {
                "type": "qa",
                "front": "What is linear regression?",
                "back": "A statistical method for modeling the relationship between variables",
                "source_ts": "15:30"
            },
            {
                "type": "cloze",
                "front": "Gradient descent is an {{c1::optimization}} algorithm",
                "back": "optimization",
                "source_ts": "18:45"
            }
        ])
    
    def _mock_qa_response(self) -> str:
        """Mock response for Q&A"""
        return "Based on the lecture content, machine learning is the study of algorithms that can learn from data. This was discussed at the beginning of the lecture around the 2-minute mark."


# Global mock LLM instance
mock_llm = MockLLM()


@app.get("/")
async def root():
    """Root endpoint"""
    return {"message": "Lecture Note Synthesizer API", "version": "1.0.0"}


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}


@app.post("/upload", response_model=UploadResponse)
async def upload_lecture(
    file: UploadFile = File(...),
    title: str = Query(..., description="Lecture title")
):
    """
    Upload a lecture audio file
    """
    try:
        # Generate unique lecture ID
        lecture_id = str(uuid.uuid4())
        
        # Save uploaded file
        file_path = UPLOAD_DIR / f"{lecture_id}_{file.filename}"
        with open(file_path, "wb") as buffer:
            content = await file.read()
            buffer.write(content)
        
        # Create lecture record
        lecture = Lecture(
            lecture_id=lecture_id,
            title=title,
            audio_path=str(file_path),
            created_at=datetime.now().isoformat(),
            status="uploaded"
        )
        
        # Store in database
        lectures_db[lecture_id] = lecture
        
        logger.info(f"Uploaded lecture {lecture_id}: {file.filename}")
        
        return UploadResponse(
            lecture_id=lecture_id,
            status="success",
            message=f"Lecture '{title}' uploaded successfully"
        )
        
    except Exception as e:
        logger.error(f"Upload failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/transcribe/{lecture_id}", response_model=ProcessResponse)
async def transcribe_lecture(lecture_id: str):
    """
    Transcribe a lecture audio file
    """
    try:
        if lecture_id not in lectures_db:
            raise HTTPException(status_code=404, detail="Lecture not found")
        
        lecture = lectures_db[lecture_id]
        
        if not lecture.audio_path or not os.path.exists(lecture.audio_path):
            raise HTTPException(status_code=400, detail="Audio file not found")
        
        # Initialize ASR processor
        asr_processor = ASRProcessor(model_size="small")
        
        # Transcribe audio
        logger.info(f"Transcribing lecture {lecture_id}...")
        segments = asr_processor.transcribe(lecture.audio_path)
        
        # Update lecture
        lecture.transcript = segments
        lecture.status = "transcribed"
        
        # Save transcript
        transcript_path = PROCESSED_DIR / f"{lecture_id}_transcript.json"
        with open(transcript_path, 'w') as f:
            json.dump([segment.model_dump() for segment in segments], f, indent=2)
        
        logger.info(f"Transcribed lecture {lecture_id}: {len(segments)} segments")
        
        return ProcessResponse(
            lecture_id=lecture_id,
            status="success",
            message=f"Transcribed {len(segments)} segments",
            data={"segments": len(segments)}
        )
        
    except Exception as e:
        logger.error(f"Transcription failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/chunk/{lecture_id}", response_model=ProcessResponse)
async def chunk_lecture(lecture_id: str):
    """
    Chunk a transcribed lecture
    """
    try:
        if lecture_id not in lectures_db:
            raise HTTPException(status_code=404, detail="Lecture not found")
        
        lecture = lectures_db[lecture_id]
        
        if not lecture.transcript:
            raise HTTPException(status_code=400, detail="Lecture not transcribed")
        
        # Initialize chunker
        chunker = TextChunker(max_tokens=1500, overlap_tokens=200)
        
        # Chunk transcript
        logger.info(f"Chunking lecture {lecture_id}...")
        chunks = chunker.merge_segments_by_tokens(lecture.transcript, lecture_id)
        
        # Update lecture
        lecture.chunks = chunks
        lecture.status = "chunked"
        
        # Save chunks
        chunks_path = PROCESSED_DIR / f"{lecture_id}_chunks.json"
        with open(chunks_path, 'w') as f:
            json.dump([chunk.model_dump() for chunk in chunks], f, indent=2)
        
        logger.info(f"Chunked lecture {lecture_id}: {len(chunks)} chunks")
        
        return ProcessResponse(
            lecture_id=lecture_id,
            status="success",
            message=f"Created {len(chunks)} chunks",
            data={"chunks": len(chunks)}
        )
        
    except Exception as e:
        logger.error(f"Chunking failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/build_index/{lecture_id}", response_model=ProcessResponse)
async def build_index(lecture_id: str):
    """
    Build FAISS index for a lecture
    """
    try:
        if lecture_id not in lectures_db:
            raise HTTPException(status_code=404, detail="Lecture not found")
        
        lecture = lectures_db[lecture_id]
        
        if not lecture.chunks:
            raise HTTPException(status_code=400, detail="Lecture not chunked")
        
        # Initialize embedding model
        embedding_model = get_embedding_model()
        
        # Generate embeddings
        logger.info(f"Generating embeddings for lecture {lecture_id}...")
        texts = [chunk.text for chunk in lecture.chunks]
        embeddings = embedding_model.encode(texts)
        
        # Build FAISS index
        logger.info(f"Building FAISS index for lecture {lecture_id}...")
        metadata = [chunk.metadata for chunk in lecture.chunks]
        index = FAISSIndex(embeddings.shape[1])
        index.add_vectors(embeddings, metadata)
        
        # Save index
        index_path = INDEX_DIR / f"{lecture_id}_index.index"
        index.save(str(index_path))
        
        # Create RAG processor
        rag_processor = RAGProcessor()
        rag_processor.index = index
        rag_processor.chunks = lecture.chunks
        rag_processors[lecture_id] = rag_processor
        
        # Update lecture
        lecture.status = "indexed"
        
        logger.info(f"Built index for lecture {lecture_id}: {index.index.ntotal} vectors")
        
        return ProcessResponse(
            lecture_id=lecture_id,
            status="success",
            message=f"Built index with {index.index.ntotal} vectors",
            data={"vectors": index.index.ntotal}
        )
        
    except Exception as e:
        logger.error(f"Index building failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/summarize/{lecture_id}", response_model=ProcessResponse)
async def summarize_lecture(lecture_id: str):
    """
    Generate structured notes for a lecture
    """
    try:
        if lecture_id not in lectures_db:
            raise HTTPException(status_code=404, detail="Lecture not found")
        
        lecture = lectures_db[lecture_id]
        
        if not lecture.chunks:
            raise HTTPException(status_code=400, detail="Lecture not chunked")
        
        # Initialize summarizer
        summarizer = NoteSummarizer()
        
        # Generate structured notes
        logger.info(f"Generating notes for lecture {lecture_id}...")
        notes = summarizer.generate_structured_notes(lecture.chunks, lecture.title, mock_llm.call)
        
        # Update lecture
        lecture.structured_notes = notes
        lecture.status = "summarized"
        
        # Save notes
        notes_path = PROCESSED_DIR / f"{lecture_id}_notes.json"
        with open(notes_path, 'w') as f:
            json.dump(notes.model_dump(), f, indent=2)
        
        logger.info(f"Generated notes for lecture {lecture_id}: {len(notes.outline)} sections")
        
        return ProcessResponse(
            lecture_id=lecture_id,
            status="success",
            message=f"Generated notes with {len(notes.outline)} sections",
            data={"sections": len(notes.outline)}
        )
        
    except Exception as e:
        logger.error(f"Summarization failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/qa/{lecture_id}", response_model=QAResponse)
async def ask_question(lecture_id: str, question: str = Query(..., description="Question to ask")):
    """
    Ask a question about a lecture
    """
    try:
        if lecture_id not in lectures_db:
            raise HTTPException(status_code=404, detail="Lecture not found")
        
        if lecture_id not in rag_processors:
            raise HTTPException(status_code=400, detail="Lecture not indexed")
        
        rag_processor = rag_processors[lecture_id]
        
        # Retrieve relevant chunks
        relevant_chunks = rag_processor.retrieve(question, k=5)
        
        # Generate answer
        qa_response = rag_processor.generate_answer(question, relevant_chunks, mock_llm.call)
        
        logger.info(f"Answered question for lecture {lecture_id}")
        
        return qa_response
        
    except Exception as e:
        logger.error(f"Q&A failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/export/anki/{lecture_id}")
async def export_anki_cards(lecture_id: str):
    """
    Export flashcards for a lecture
    """
    try:
        if lecture_id not in lectures_db:
            raise HTTPException(status_code=404, detail="Lecture not found")
        
        lecture = lectures_db[lecture_id]
        
        if not lecture.structured_notes:
            raise HTTPException(status_code=400, detail="Lecture not summarized")
        
        # Initialize flashcard generator
        flashcard_generator = FlashcardGenerator()
        
        # Generate flashcards
        flashcards = flashcard_generator.generate_flashcards(lecture.structured_notes, mock_llm.call)
        
        # Save flashcards
        flashcards_path = PROCESSED_DIR / f"{lecture_id}_flashcards.csv"
        flashcard_generator.export_anki_csv(flashcards, str(flashcards_path))
        
        logger.info(f"Exported {len(flashcards)} flashcards for lecture {lecture_id}")
        
        return FileResponse(
            path=flashcards_path,
            filename=f"{lecture.title}_flashcards.csv",
            media_type="text/csv"
        )
        
    except Exception as e:
        logger.error(f"Flashcard export failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/lectures", response_model=List[Dict[str, Any]])
async def list_lectures():
    """
    List all lectures
    """
    lectures = []
    for lecture_id, lecture in lectures_db.items():
        lectures.append({
            "lecture_id": lecture_id,
            "title": lecture.title,
            "status": lecture.status,
            "created_at": lecture.created_at,
            "segments": len(lecture.transcript),
            "chunks": len(lecture.chunks),
            "has_notes": lecture.structured_notes is not None
        })
    
    return lectures


@app.get("/lectures/{lecture_id}", response_model=Lecture)
async def get_lecture(lecture_id: str):
    """
    Get a specific lecture
    """
    if lecture_id not in lectures_db:
        raise HTTPException(status_code=404, detail="Lecture not found")
    
    return lectures_db[lecture_id]


@app.delete("/lectures/{lecture_id}")
async def delete_lecture(lecture_id: str):
    """
    Delete a lecture and its associated files
    """
    try:
        if lecture_id not in lectures_db:
            raise HTTPException(status_code=404, detail="Lecture not found")
        
        lecture = lectures_db[lecture_id]
        
        # Delete files
        if lecture.audio_path and os.path.exists(lecture.audio_path):
            os.remove(lecture.audio_path)
        
        # Delete processed files
        for file_pattern in ["_transcript.json", "_chunks.json", "_notes.json", "_flashcards.csv"]:
            file_path = PROCESSED_DIR / f"{lecture_id}{file_pattern}"
            if file_path.exists():
                file_path.unlink()
        
        # Delete index files
        index_path = INDEX_DIR / f"{lecture_id}_index.index"
        if index_path.exists():
            index_path.unlink()
        
        metadata_path = INDEX_DIR / f"{lecture_id}_index_metadata.pkl"
        if metadata_path.exists():
            metadata_path.unlink()
        
        # Remove from memory
        del lectures_db[lecture_id]
        if lecture_id in rag_processors:
            del rag_processors[lecture_id]
        
        logger.info(f"Deleted lecture {lecture_id}")
        
        return {"message": f"Lecture {lecture_id} deleted successfully"}
        
    except Exception as e:
        logger.error(f"Deletion failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# Teaching Assistant Agent Endpoints

@app.post("/agent/schedule/{lecture_id}")
async def schedule_lecture_cards(lecture_id: str, user_id: str = Query(..., description="User ID")):
    """
    Generate and store schedule for cards from a lecture
    """
    try:
        if lecture_id not in lectures_db:
            raise HTTPException(status_code=404, detail="Lecture not found")
        
        lecture = lectures_db[lecture_id]
        
        if not lecture.structured_notes:
            raise HTTPException(status_code=400, detail="Lecture not summarized")
        
        if lecture_id not in rag_processors:
            raise HTTPException(status_code=400, detail="Lecture not indexed")
        
        # Get agent and process the lecture
        agent = get_agent()
        rag_processor = rag_processors[lecture_id]
        
        result = agent.process_new_lecture(
            lecture_id, 
            user_id, 
            lecture.structured_notes, 
            rag_processor
        )
        
        logger.info(f"Scheduled cards for lecture {lecture_id}, user {user_id}")
        
        return result
        
    except Exception as e:
        logger.error(f"Card scheduling failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/agent/due")
async def get_due_cards(user_id: str = Query(..., description="User ID"), 
                       date: str = Query(None, description="Target date (YYYY-MM-DD)")):
    """
    Get cards due for review for a user
    """
    try:
        agent = get_agent()
        
        target_date = None
        if date:
            target_date = datetime.strptime(date, "%Y-%m-%d").date()
        
        due_cards = agent.get_due_cards(user_id, target_date)
        
        return {
            "user_id": user_id,
            "target_date": (target_date or date.today()).isoformat(),
            "due_cards": due_cards,
            "count": len(due_cards)
        }
        
    except Exception as e:
        logger.error(f"Failed to get due cards: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/agent/review")
async def review_card(card_id: str = Query(..., description="Card ID"),
                     rating: str = Query(..., description="Review rating (again, hard, good, easy)"),
                     session_id: str = Query(..., description="Review session ID")):
    """
    Log a card review and update schedule
    """
    try:
        # Validate rating
        valid_ratings = ["again", "hard", "good", "easy"]
        if rating.lower() not in valid_ratings:
            raise HTTPException(status_code=400, detail=f"Invalid rating. Must be one of: {valid_ratings}")
        
        agent = get_agent()
        
        result = agent.review_card(session_id, rating.lower())
        
        logger.info(f"Card {card_id} reviewed with rating {rating}")
        
        return result
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Card review failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/agent/explain")
async def explain_card_differently(card_id: str = Query(..., description="Card ID"),
                                  style: str = Query("simple", description="Explanation style (simple, detailed, example)")):
    """
    Generate a different explanation for a card
    """
    try:
        agent = get_agent()
        
        new_explanation = agent.explain_card_differently(card_id, style)
        
        return {
            "card_id": card_id,
            "style": style,
            "explanation": new_explanation
        }
        
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Card explanation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/agent/session/start")
async def start_review_session(user_id: str = Query(..., description="User ID"),
                              max_cards: int = Query(20, description="Maximum cards in session")):
    """
    Start a new review session
    """
    try:
        agent = get_agent()
        
        session_id = agent.start_review_session(user_id, max_cards)
        
        return {
            "session_id": session_id,
            "user_id": user_id,
            "max_cards": max_cards
        }
        
    except Exception as e:
        logger.error(f"Failed to start review session: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/agent/session/{session_id}/next")
async def get_next_card(session_id: str):
    """
    Get the next card in a review session
    """
    try:
        agent = get_agent()
        
        if session_id not in agent.active_sessions:
            raise HTTPException(status_code=404, detail="Session not found")
        
        session = agent.active_sessions[session_id]
        next_card = session.get_next_card()
        
        if next_card is None:
            return {
                "session_id": session_id,
                "next_card": None,
                "session_complete": True,
                "session_stats": session.get_session_stats()
            }
        
        # Get card details
        card_details = agent.db_manager.get_card_details(next_card.card_id)
        
        return {
            "session_id": session_id,
            "next_card": {
                "card_id": next_card.card_id,
                "front": card_details['front'] if card_details else "Card not found",
                "back": card_details['back'] if card_details else "",
                "source_ts": card_details['source_ts'] if card_details else "",
                "lecture_title": card_details.get('lecture_title', 'Unknown') if card_details else "Unknown"
            },
            "session_complete": False,
            "session_stats": session.get_session_stats()
        }
        
    except Exception as e:
        logger.error(f"Failed to get next card: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/agent/stats/{user_id}")
async def get_user_stats(user_id: str):
    """
    Get comprehensive statistics for a user
    """
    try:
        agent = get_agent()
        
        stats = agent.get_user_stats(user_id)
        
        return {
            "user_id": user_id,
            "stats": stats
        }
        
    except Exception as e:
        logger.error(f"Failed to get user stats: {e}")
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
