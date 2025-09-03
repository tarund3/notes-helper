"""
End-to-end smoke tests for Lecture Note Synthesizer
Tests the complete pipeline from upload to export
"""
import pytest
import json
import os
import tempfile
import shutil
from pathlib import Path
import sys

# Add backend to path
sys.path.append(str(Path(__file__).parent.parent / "backend"))

from core.schema import TranscriptSegment, Chunk, StructuredNotes
from core.chunking import TextChunker
from core.embeddings import get_embedding_model
from core.index import FAISSIndex
from core.rag import RAGProcessor
from core.summarize import NoteSummarizer
from core.flashcards import FlashcardGenerator


class MockLLM:
    """Mock LLM for testing"""
    
    def call(self, prompt: str) -> str:
        if "structured notes" in prompt.lower() or "outline" in prompt.lower():
            return json.dumps({
                "title": "Test Lecture - Machine Learning",
                "outline": [
                    {
                        "h2": "Introduction",
                        "bullets": ["ML definition", "Types of learning"],
                        "quotes": [{"ts": "01:00", "text": "Machine learning is powerful"}]
                    }
                ],
                "key_terms": ["machine learning", "supervised learning"],
                "references": [{"ts": "01:00", "summary": "Introduction to ML"}]
            })
        elif "flashcard" in prompt.lower():
            return json.dumps([
                {
                    "type": "qa",
                    "front": "What is machine learning?",
                    "back": "The study of algorithms that learn from data",
                    "source_ts": "01:00"
                }
            ])
        elif "question" in prompt.lower():
            return "Machine learning is the study of algorithms that can learn from data."
        else:
            return "Test response"


@pytest.fixture
def mock_llm():
    """Mock LLM fixture"""
    return MockLLM()


@pytest.fixture
def sample_transcript():
    """Sample transcript for testing"""
    return [
        TranscriptSegment(start=0, end=30, text="Welcome to today's comprehensive lecture on machine learning fundamentals. We will cover a wide range of topics including supervised learning, unsupervised learning, and reinforcement learning algorithms."),
        TranscriptSegment(start=30, end=60, text="Machine learning is the study of algorithms that can learn from data without being explicitly programmed. This field has revolutionized many industries including healthcare, finance, and technology."),
        TranscriptSegment(start=60, end=90, text="There are three main types of machine learning: supervised learning, unsupervised learning, and reinforcement learning. Each type has its own unique characteristics and applications in real-world scenarios."),
        TranscriptSegment(start=90, end=120, text="Supervised learning uses labeled data to train models. The algorithm learns from input-output pairs and can then make predictions on new, unseen data. Common examples include classification and regression tasks."),
        TranscriptSegment(start=120, end=150, text="Unsupervised learning finds patterns in unlabeled data. This type of learning is particularly useful for exploratory data analysis, clustering, and dimensionality reduction techniques."),
        TranscriptSegment(start=150, end=180, text="Reinforcement learning involves an agent learning to make decisions through interaction with an environment. The agent receives rewards or penalties based on its actions and learns to maximize cumulative reward over time."),
        TranscriptSegment(start=180, end=210, text="Linear regression is one of the most fundamental algorithms in machine learning. It models the relationship between a dependent variable and one or more independent variables using a linear equation."),
        TranscriptSegment(start=210, end=240, text="The cost function measures how well our model performs by calculating the difference between predicted and actual values. Gradient descent is an optimization algorithm used to minimize this cost function."),
        TranscriptSegment(start=240, end=270, text="Overfitting occurs when a model learns the training data too well, including noise and outliers. Regularization techniques like L1 and L2 regularization help prevent overfitting by adding penalty terms to the cost function."),
        TranscriptSegment(start=270, end=300, text="Cross-validation is a technique used to evaluate model performance on unseen data. We typically split our data into training, validation, and test sets to ensure our model generalizes well to new data."),
    ]


@pytest.fixture
def temp_dir():
    """Temporary directory for test files"""
    temp_dir = tempfile.mkdtemp()
    yield temp_dir
    shutil.rmtree(temp_dir)


def test_chunking_pipeline(sample_transcript, temp_dir):
    """Test the chunking pipeline"""
    # Test chunking
    chunker = TextChunker(max_tokens=100, overlap_tokens=20)
    chunks = chunker.merge_segments_by_tokens(sample_transcript, "test_lecture")
    
    # Assertions
    assert len(chunks) > 0, "Should create at least one chunk"
    assert all(isinstance(chunk, Chunk) for chunk in chunks), "All items should be Chunk objects"
    assert all(chunk.tokens > 0 for chunk in chunks), "All chunks should have positive token count"
    assert all(len(chunk.text) > 0 for chunk in chunks), "All chunks should have non-empty text"
    
    # Test chunk metadata
    for chunk in chunks:
        assert chunk.chunk_id.startswith("test_lecture"), "Chunk ID should start with lecture ID"
        assert len(chunk.ts_range) == 2, "Timestamp range should have 2 elements"
        assert chunk.ts_range[0] < chunk.ts_range[1], "Start time should be before end time"


def test_embeddings_pipeline(sample_transcript, temp_dir):
    """Test the embeddings pipeline"""
    # Create chunks first
    chunker = TextChunker(max_tokens=100, overlap_tokens=20)
    chunks = chunker.merge_segments_by_tokens(sample_transcript, "test_lecture")
    
    # Test embeddings
    embedding_model = get_embedding_model()
    texts = [chunk.text for chunk in chunks]
    embeddings = embedding_model.encode(texts)
    
    # Assertions
    assert embeddings.shape[0] == len(chunks), "Should have one embedding per chunk"
    assert embeddings.shape[1] == 384, "Should use 384-dimensional embeddings (all-MiniLM-L6-v2)"
    assert not (embeddings == 0).all(), "Embeddings should not be all zeros"


def test_faiss_index_pipeline(sample_transcript, temp_dir):
    """Test the FAISS index pipeline"""
    # Create chunks and embeddings
    chunker = TextChunker(max_tokens=100, overlap_tokens=20)
    chunks = chunker.merge_segments_by_tokens(sample_transcript, "test_lecture")
    
    embedding_model = get_embedding_model()
    texts = [chunk.text for chunk in chunks]
    embeddings = embedding_model.encode(texts)
    
    # Test FAISS index
    metadata = [chunk.metadata for chunk in chunks]
    index = FAISSIndex(embeddings.shape[1])
    index.add_vectors(embeddings, metadata)
    
    # Test search
    query_embedding = embedding_model.encode_single("machine learning")
    distances, indices, metadata_results = index.search_single(query_embedding, k=2)
    
    # Assertions
    assert len(distances) > 0, "Should return search results"
    assert len(indices) > 0, "Should return indices"
    assert len(metadata_results) > 0, "Should return metadata"
    assert all(d >= 0 for d in distances), "Distances should be non-negative"


def test_rag_pipeline(sample_transcript, temp_dir, mock_llm):
    """Test the RAG pipeline"""
    # Create chunks, embeddings, and index
    chunker = TextChunker(max_tokens=100, overlap_tokens=20)
    chunks = chunker.merge_segments_by_tokens(sample_transcript, "test_lecture")
    
    embedding_model = get_embedding_model()
    texts = [chunk.text for chunk in chunks]
    embeddings = embedding_model.encode(texts)
    
    metadata = [chunk.metadata for chunk in chunks]
    index = FAISSIndex(embeddings.shape[1])
    index.add_vectors(embeddings, metadata)
    
    # Test RAG
    rag_processor = RAGProcessor()
    rag_processor.index = index
    rag_processor.chunks = chunks
    
    question = "What is machine learning?"
    relevant_chunks = rag_processor.retrieve(question, k=2)
    qa_response = rag_processor.generate_answer(question, relevant_chunks, mock_llm.call)
    
    # Assertions
    assert len(relevant_chunks) > 0, "Should retrieve relevant chunks"
    assert qa_response.answer is not None, "Should generate an answer"
    assert len(qa_response.answer) > 0, "Answer should not be empty"
    assert len(qa_response.sources) > 0, "Should have source citations"


def test_notes_generation_pipeline(sample_transcript, temp_dir, mock_llm):
    """Test the structured notes generation pipeline"""
    # Create chunks
    chunker = TextChunker(max_tokens=100, overlap_tokens=20)
    chunks = chunker.merge_segments_by_tokens(sample_transcript, "test_lecture")
    
    # Test notes generation
    summarizer = NoteSummarizer()
    notes = summarizer.generate_structured_notes(chunks, "Test Lecture", mock_llm.call)
    
    # Assertions
    assert isinstance(notes, StructuredNotes), "Should return StructuredNotes object"
    assert len(notes.title) > 0, "Should have a title"
    assert len(notes.outline) > 0, "Should have outline sections"
    assert len(notes.key_terms) > 0, "Should have key terms"
    assert all(len(section.h2) > 0 for section in notes.outline), "All sections should have headings"
    assert all(len(section.bullets) > 0 for section in notes.outline), "All sections should have bullets"


def test_flashcard_generation_pipeline(sample_transcript, temp_dir, mock_llm):
    """Test the flashcard generation pipeline"""
    # Create chunks and notes
    chunker = TextChunker(max_tokens=100, overlap_tokens=20)
    chunks = chunker.merge_segments_by_tokens(sample_transcript, "test_lecture")
    
    summarizer = NoteSummarizer()
    notes = summarizer.generate_structured_notes(chunks, "Test Lecture", mock_llm.call)
    
    # Test flashcard generation
    flashcard_generator = FlashcardGenerator()
    flashcards = flashcard_generator.generate_flashcards(notes, mock_llm.call)
    
    # Assertions
    assert len(flashcards) > 0, "Should generate flashcards"
    assert all(hasattr(card, 'type') for card in flashcards), "All cards should have type"
    assert all(hasattr(card, 'front') for card in flashcards), "All cards should have front"
    assert all(hasattr(card, 'back') for card in flashcards), "All cards should have back"
    assert all(len(card.front) > 0 for card in flashcards), "All cards should have non-empty front"
    assert all(len(card.back) > 0 for card in flashcards), "All cards should have non-empty back"


def test_export_functionality(sample_transcript, temp_dir, mock_llm):
    """Test export functionality"""
    # Create full pipeline
    chunker = TextChunker(max_tokens=100, overlap_tokens=20)
    chunks = chunker.merge_segments_by_tokens(sample_transcript, "test_lecture")
    
    summarizer = NoteSummarizer()
    notes = summarizer.generate_structured_notes(chunks, "Test Lecture", mock_llm.call)
    
    flashcard_generator = FlashcardGenerator()
    flashcards = flashcard_generator.generate_flashcards(notes, mock_llm.call)
    
    # Test JSON export
    notes_path = os.path.join(temp_dir, "test_notes.json")
    with open(notes_path, 'w') as f:
        json.dump(notes.model_dump(), f, indent=2)
    
    assert os.path.exists(notes_path), "Notes JSON should be created"
    assert os.path.getsize(notes_path) > 0, "Notes JSON should not be empty"
    
    # Test CSV export
    csv_path = os.path.join(temp_dir, "test_flashcards.csv")
    flashcard_generator.export_anki_csv(flashcards, csv_path)
    
    assert os.path.exists(csv_path), "Flashcards CSV should be created"
    assert os.path.getsize(csv_path) > 0, "Flashcards CSV should not be empty"
    
    # Verify CSV format
    with open(csv_path, 'r') as f:
        lines = f.readlines()
        assert len(lines) > 1, "CSV should have header and data rows"
        assert "type,front,back,source_ts" in lines[0], "CSV should have correct header"


def test_file_sizes_and_schemas(sample_transcript, temp_dir, mock_llm):
    """Test that generated files have reasonable sizes and valid schemas"""
    # Create full pipeline
    chunker = TextChunker(max_tokens=100, overlap_tokens=20)
    chunks = chunker.merge_segments_by_tokens(sample_transcript, "test_lecture")
    
    summarizer = NoteSummarizer()
    notes = summarizer.generate_structured_notes(chunks, "Test Lecture", mock_llm.call)
    
    flashcard_generator = FlashcardGenerator()
    flashcards = flashcard_generator.generate_flashcards(notes, mock_llm.call)
    
    # Test file sizes
    notes_path = os.path.join(temp_dir, "test_notes.json")
    with open(notes_path, 'w') as f:
        json.dump(notes.model_dump(), f, indent=2)
    
    csv_path = os.path.join(temp_dir, "test_flashcards.csv")
    flashcard_generator.export_anki_csv(flashcards, csv_path)
    
    # Assert reasonable file sizes (not too small, not too large)
    notes_size = os.path.getsize(notes_path)
    csv_size = os.path.getsize(csv_path)
    
    assert 100 < notes_size < 10000, f"Notes JSON size should be reasonable, got {notes_size} bytes"
    assert 50 < csv_size < 5000, f"Flashcards CSV size should be reasonable, got {csv_size} bytes"
    
    # Test JSON schema validity
    with open(notes_path, 'r') as f:
        notes_data = json.load(f)
        assert "title" in notes_data, "Notes should have title"
        assert "outline" in notes_data, "Notes should have outline"
        assert "key_terms" in notes_data, "Notes should have key_terms"
        assert isinstance(notes_data["outline"], list), "Outline should be a list"
        assert isinstance(notes_data["key_terms"], list), "Key terms should be a list"


if __name__ == "__main__":
    # Run tests if called directly
    pytest.main([__file__, "-v"])
