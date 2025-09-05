# Lecture Note Synthesizer




https://github.com/user-attachments/assets/7a360cb3-d42d-42a2-81fb-55e16d07fdc8




An AI-powered system that transforms lecture recordings into structured notes, enables Q&A, and generates flashcards for studying.

## Features

- 🎤 **Audio Transcription**: Convert lecture recordings to text using faster-whisper
- 📝 **Structured Notes**: Generate organized lecture notes with outlines and key terms
- ❓ **Q&A System**: Ask questions about lecture content using RAG (Retrieval-Augmented Generation)
- 🃏 **Flashcards**: Generate Anki-compatible flashcards for spaced repetition
- 🔍 **Semantic Search**: Find relevant content using vector embeddings and FAISS

## Architecture

The system follows a modular architecture with the following components:

- **ASR (Automatic Speech Recognition)**: Transcribes audio using faster-whisper
- **Chunking**: Splits transcripts into manageable chunks for processing
- **Embeddings**: Generates vector representations using sentence-transformers
- **Vector Index**: FAISS-based semantic search index
- **RAG**: Retrieval-Augmented Generation for Q&A
- **Summarization**: LLM-powered structured note generation
- **Flashcards**: Anki CSV export for study cards

## Quick Start

### 1. Installation

```bash
# Clone the repository
git clone <repository-url>
cd NotesHelper

# Install dependencies
pip install -r requirements.txt
```

### 2. Run the Demo

```bash
# Run the demo pipeline
python scripts/demo_pipeline.py
```

This will:
- Create demo transcript data
- Process it through the entire pipeline
- Generate structured notes and flashcards
- Save results to `demo_output/` directory

### 3. Start the API Server

```bash
# Start the FastAPI backend
cd backend
python app.py
```

The API will be available at `http://localhost:8000`

### 4. Launch the Frontend

```bash
# Start the Streamlit frontend
cd frontend
streamlit run streamlit_app.py
```

The web interface will be available at `http://localhost:8501`

## API Endpoints

### Core Endpoints

- `POST /upload` - Upload a lecture audio file
- `POST /transcribe/{lecture_id}` - Transcribe uploaded audio
- `POST /chunk/{lecture_id}` - Chunk the transcript
- `POST /build_index/{lecture_id}` - Build search index
- `POST /summarize/{lecture_id}` - Generate structured notes
- `POST /qa/{lecture_id}` - Ask questions about the lecture
- `GET /export/anki/{lecture_id}` - Export flashcards

### Management Endpoints

- `GET /lectures` - List all lectures
- `GET /lectures/{lecture_id}` - Get lecture details
- `DELETE /lectures/{lecture_id}` - Delete a lecture

## Usage Examples

### Using the API

```python
import requests

# Upload a lecture
with open("lecture.mp3", "rb") as f:
    response = requests.post(
        "http://localhost:8000/upload",
        files={"file": f},
        data={"title": "Machine Learning Fundamentals"}
    )
lecture_id = response.json()["lecture_id"]

# Process the lecture
requests.post(f"http://localhost:8000/transcribe/{lecture_id}")
requests.post(f"http://localhost:8000/chunk/{lecture_id}")
requests.post(f"http://localhost:8000/build_index/{lecture_id}")
requests.post(f"http://localhost:8000/summarize/{lecture_id}")

# Ask a question
qa_response = requests.post(
    f"http://localhost:8000/qa/{lecture_id}",
    params={"question": "What is machine learning?"}
)
print(qa_response.json()["answer"])
```

### Using the Core Modules

```python
from backend.core.asr import ASRProcessor
from backend.core.chunking import TextChunker
from backend.core.rag import RAGProcessor

# Transcribe audio
asr = ASRProcessor()
segments = asr.transcribe("lecture.mp3")

# Chunk transcript
chunker = TextChunker()
chunks = chunker.merge_segments_by_tokens(segments, "lecture_1")

# Build RAG system
rag = RAGProcessor()
rag.build_index(chunks)

# Ask questions
relevant_chunks = rag.retrieve("What is the main topic?")
answer = rag.generate_answer("What is the main topic?", relevant_chunks, llm_call_func)
```

## Configuration

### Environment Variables

Create a `.env` file in the project root:

```env
# LLM Configuration
OPENAI_API_KEY=your_openai_api_key
ANTHROPIC_API_KEY=your_anthropic_api_key

# Model Settings
EMBEDDING_MODEL=all-MiniLM-L6-v2
WHISPER_MODEL_SIZE=small
FAISS_INDEX_TYPE=flat

# Storage
UPLOAD_DIR=backend/data/raw
PROCESSED_DIR=backend/data/processed
INDEX_DIR=backend/data/index
```

### Model Configuration

The system supports various models:

- **Whisper Models**: `tiny`, `base`, `small`, `medium`, `large`
- **Embedding Models**: `all-MiniLM-L6-v2`, `all-mpnet-base-v2`, `nomic-embed-text`
- **FAISS Index Types**: `flat`, `ivf`, `hnsw`

## File Structure

```
NotesHelper/
├── backend/
│   ├── app.py                 # FastAPI application
│   ├── core/
│   │   ├── asr.py            # Audio transcription
│   │   ├── chunking.py       # Text chunking
│   │   ├── embeddings.py     # Text embeddings
│   │   ├── index.py          # FAISS vector index
│   │   ├── rag.py            # RAG system
│   │   ├── summarize.py      # Note summarization
│   │   ├── flashcards.py     # Flashcard generation
│   │   └── schema.py         # Pydantic models
│   └── data/
│       ├── raw/              # Uploaded audio files
│       ├── processed/        # Transcripts, chunks, notes
│       └── index/            # FAISS indices
├── frontend/
│   └── streamlit_app.py      # Streamlit web interface
├── scripts/
│   └── demo_pipeline.py      # Demo script
├── requirements.txt          # Python dependencies
└── README.md                # This file
```

## Development

### Running Tests

```bash
pytest tests/
```

### Code Formatting

```bash
black backend/ frontend/ scripts/
flake8 backend/ frontend/ scripts/
```

### Adding New Features

1. **New LLM Integration**: Modify the `MockLLM` class in `app.py` and `demo_pipeline.py`
2. **Custom Chunking**: Extend `TextChunker` class in `chunking.py`
3. **Additional Export Formats**: Add methods to `FlashcardGenerator` in `flashcards.py`

## Troubleshooting

### Common Issues

1. **Audio Format Not Supported**: Ensure your audio file is in a supported format (MP3, WAV, M4A, FLAC, OGG)
2. **Memory Issues**: For large files, consider using smaller Whisper models or processing in chunks
3. **API Connection Errors**: Ensure the FastAPI server is running on the correct port

### Performance Tips

- Use GPU acceleration for faster transcription (if available)
- Adjust chunk sizes based on your content and memory constraints
- Use smaller embedding models for faster processing
- Consider using IVF or HNSW FAISS indices for large datasets

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Acknowledgments

- [faster-whisper](https://github.com/guillaumekln/faster-whisper) for audio transcription
- [sentence-transformers](https://www.sbert.net/) for text embeddings
- [FAISS](https://github.com/facebookresearch/faiss) for vector search
- [FastAPI](https://fastapi.tiangolo.com/) for the web framework
- [Streamlit](https://streamlit.io/) for the frontend interface
