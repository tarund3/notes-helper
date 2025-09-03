#!/usr/bin/env python3
"""
Demo pipeline script for Lecture Note Synthesizer
This script demonstrates the complete workflow from audio to structured notes and Q&A
"""
import os
import sys
import json
import logging
from pathlib import Path
from typing import Optional

# Add backend to path
sys.path.append(str(Path(__file__).parent.parent / "backend"))

from core.asr import ASRProcessor
from core.chunking import TextChunker
from core.embeddings import get_embedding_model
from core.index import FAISSIndex
from core.rag import RAGProcessor
from core.summarize import NoteSummarizer
from core.flashcards import FlashcardGenerator
from core.schema import Lecture, StructuredNotes

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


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
            "title": "Demo Lecture - Machine Learning Fundamentals",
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


def create_demo_audio():
    """Create a demo audio file for testing"""
    # For demo purposes, we'll create a simple text file that simulates a transcript
    # In a real scenario, you would have an actual audio file
    demo_transcript = [
        "Welcome to today's lecture on machine learning fundamentals.",
        "Machine learning is the study of algorithms that can learn from data.",
        "There are three main types of learning: supervised, unsupervised, and reinforcement learning.",
        "Supervised learning uses labeled data to train models.",
        "Unsupervised learning finds patterns in unlabeled data.",
        "Reinforcement learning learns through interaction with an environment.",
        "Now let's talk about linear regression, which is a fundamental algorithm.",
        "Linear regression models the relationship between variables using a linear equation.",
        "The goal is to find the best line that fits the data points.",
        "We use a cost function to measure how well our model performs.",
        "Gradient descent is an optimization algorithm used to minimize the cost function.",
        "The learning rate controls how big steps we take during optimization.",
        "If the learning rate is too high, we might overshoot the minimum.",
        "If it's too low, convergence will be very slow.",
        "Overfitting occurs when our model memorizes the training data too well.",
        "Regularization techniques help prevent overfitting.",
        "L1 regularization adds a penalty based on the sum of absolute values of parameters.",
        "L2 regularization adds a penalty based on the sum of squared parameters.",
        "Cross-validation helps us evaluate model performance on unseen data.",
        "We split our data into training, validation, and test sets."
    ]
    
    return demo_transcript


def run_demo_pipeline():
    """Run the complete demo pipeline"""
    logger.info("Starting Lecture Note Synthesizer Demo Pipeline")
    
    # Initialize components
    mock_llm = MockLLM()
    
    # Step 1: Create demo data (simulate audio transcription)
    logger.info("Step 1: Creating demo transcript...")
    demo_transcript = create_demo_audio()
    
    # Convert to transcript segments
    from core.schema import TranscriptSegment
    segments = []
    for i, text in enumerate(demo_transcript):
        start_time = i * 30  # 30 seconds per segment
        end_time = start_time + 30
        segments.append(TranscriptSegment(
            start=start_time,
            end=end_time,
            text=text
        ))
    
    logger.info(f"Created {len(segments)} transcript segments")
    
    # Step 2: Chunk the transcript
    logger.info("Step 2: Chunking transcript...")
    chunker = TextChunker(max_tokens=200, overlap_tokens=50)
    chunks = chunker.merge_segments_by_tokens(segments, "demo_lecture")
    logger.info(f"Created {len(chunks)} chunks")
    
    # Step 3: Generate embeddings
    logger.info("Step 3: Generating embeddings...")
    embedding_model = get_embedding_model()
    texts = [chunk.text for chunk in chunks]
    embeddings = embedding_model.encode(texts)
    logger.info(f"Generated embeddings with shape: {embeddings.shape}")
    
    # Step 4: Build FAISS index
    logger.info("Step 4: Building FAISS index...")
    metadata = [chunk.metadata for chunk in chunks]
    index = FAISSIndex(embeddings.shape[1])
    index.add_vectors(embeddings, metadata)
    logger.info(f"Built index with {index.index.ntotal} vectors")
    
    # Step 5: Generate structured notes
    logger.info("Step 5: Generating structured notes...")
    summarizer = NoteSummarizer()
    notes = summarizer.generate_structured_notes(chunks, "Demo Lecture - Machine Learning", mock_llm.call)
    logger.info(f"Generated notes with {len(notes.outline)} sections")
    
    # Step 6: Test Q&A
    logger.info("Step 6: Testing Q&A...")
    rag_processor = RAGProcessor()
    rag_processor.index = index
    rag_processor.chunks = chunks
    
    test_question = "What is machine learning?"
    relevant_chunks = rag_processor.retrieve(test_question, k=3)
    qa_response = rag_processor.generate_answer(test_question, relevant_chunks, mock_llm.call)
    logger.info(f"Q&A Response: {qa_response.answer}")
    
    # Step 7: Generate flashcards
    logger.info("Step 7: Generating flashcards...")
    flashcard_generator = FlashcardGenerator()
    flashcards = flashcard_generator.generate_flashcards(notes, mock_llm.call)
    logger.info(f"Generated {len(flashcards)} flashcards")
    
    # Step 8: Export results
    logger.info("Step 8: Exporting results...")
    
    # Create output directory
    output_dir = Path("demo_output")
    output_dir.mkdir(exist_ok=True)
    
    # Save structured notes
    notes_path = output_dir / "structured_notes.json"
    with open(notes_path, 'w') as f:
        json.dump(notes.model_dump(), f, indent=2)
    logger.info(f"Saved structured notes to {notes_path}")
    
    # Save flashcards
    flashcards_path = output_dir / "flashcards.csv"
    flashcard_generator.export_anki_csv(flashcards, str(flashcards_path))
    logger.info(f"Saved flashcards to {flashcards_path}")
    
    # Save chunks
    chunks_path = output_dir / "chunks.json"
    chunks_data = [chunk.model_dump() for chunk in chunks]
    with open(chunks_path, 'w') as f:
        json.dump(chunks_data, f, indent=2)
    logger.info(f"Saved chunks to {chunks_path}")
    
    # Save index
    index_path = output_dir / "faiss_index.index"
    index.save(str(index_path))
    logger.info(f"Saved FAISS index to {index_path}")
    
    logger.info("Demo pipeline completed successfully!")
    logger.info(f"Mock LLM was called {mock_llm.call_count} times")
    
    return {
        "segments": len(segments),
        "chunks": len(chunks),
        "notes_sections": len(notes.outline),
        "flashcards": len(flashcards),
        "llm_calls": mock_llm.call_count
    }


if __name__ == "__main__":
    try:
        results = run_demo_pipeline()
        print("\n" + "="*50)
        print("DEMO PIPELINE RESULTS")
        print("="*50)
        print(f"Transcript segments: {results['segments']}")
        print(f"Text chunks: {results['chunks']}")
        print(f"Notes sections: {results['notes_sections']}")
        print(f"Flashcards: {results['flashcards']}")
        print(f"LLM calls: {results['llm_calls']}")
        print("="*50)
        print("Check the 'demo_output' directory for generated files!")
        
    except Exception as e:
        logger.error(f"Demo pipeline failed: {e}")
        sys.exit(1)
