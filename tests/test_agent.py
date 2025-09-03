"""
Tests for Teaching Assistant Agent functionality
"""
import pytest
import tempfile
import os
from datetime import datetime, date, timedelta
from pathlib import Path

# Add backend to path
import sys
sys.path.append(str(Path(__file__).parent.parent / "backend"))

from core.agent import TeachingAssistantAgent
from core.scheduler import FSRS4Scheduler, ReviewRating, CardState
from core.database import DatabaseManager
from core.schema import Flashcard, StructuredNotes, OutlineItem, Reference


@pytest.fixture
def temp_db():
    """Temporary database for testing"""
    temp_dir = tempfile.mkdtemp()
    db_path = os.path.join(temp_dir, "test_agent.db")
    db_manager = DatabaseManager(db_path)
    yield db_manager
    # Cleanup
    if os.path.exists(db_path):
        os.remove(db_path)


@pytest.fixture
def sample_flashcards():
    """Sample flashcards for testing"""
    return [
        Flashcard(
            type="qa",
            front="What is machine learning?",
            back="The study of algorithms that can learn from data",
            source_ts="02:15"
        ),
        Flashcard(
            type="qa",
            front="What is gradient descent?",
            back="An optimization algorithm that minimizes loss functions",
            source_ts="15:30"
        ),
        Flashcard(
            type="cloze",
            front="Linear regression uses a {{c1::linear}} equation",
            back="linear",
            source_ts="18:45"
        )
    ]


@pytest.fixture
def sample_notes():
    """Sample structured notes for testing"""
    return StructuredNotes(
        title="Test Lecture - Machine Learning",
        outline=[
            OutlineItem(
                h2="Introduction",
                bullets=["ML definition", "Types of learning"],
                quotes=[{"ts": "02:15", "text": "Machine learning is powerful"}]
            ),
            OutlineItem(
                h2="Algorithms",
                bullets=["Linear regression", "Gradient descent"],
                quotes=[{"ts": "15:30", "text": "Gradient descent is fundamental"}]
            )
        ],
        key_terms=["machine learning", "gradient descent", "linear regression"],
        references=[
            Reference(ts="02:15", summary="Introduction to ML"),
            Reference(ts="15:30", summary="Gradient descent explanation")
        ]
    )


@pytest.fixture
def agent(temp_db):
    """Teaching Assistant Agent for testing"""
    return TeachingAssistantAgent(temp_db)


class MockRAGProcessor:
    """Mock RAG processor for testing"""
    def __init__(self):
        self.chunks = []
        self.index = None


def test_scheduler_initialization():
    """Test FSRS-4 scheduler initialization"""
    scheduler = FSRS4Scheduler()
    
    # Test card initialization
    card_state = scheduler.init_card("test_card_1")
    
    assert card_state.card_id == "test_card_1"
    assert card_state.ease == 2.5
    assert card_state.interval_days == 1
    assert card_state.repetitions == 0
    assert card_state.due_date == date.today()


def test_scheduler_review_again():
    """Test scheduler with 'again' rating"""
    scheduler = FSRS4Scheduler()
    card_state = scheduler.init_card("test_card_1")
    
    # Review with 'again' rating
    updated_card = scheduler.review_card(card_state, ReviewRating.AGAIN)
    
    assert updated_card.repetitions == 0
    assert updated_card.interval_days == 1
    assert updated_card.difficulty >= card_state.difficulty  # Should increase or stay same
    assert updated_card.stability == 0.0


def test_scheduler_review_good():
    """Test scheduler with 'good' rating"""
    scheduler = FSRS4Scheduler()
    card_state = scheduler.init_card("test_card_1")
    
    # Review with 'good' rating
    updated_card = scheduler.review_card(card_state, ReviewRating.GOOD)
    
    assert updated_card.repetitions == 1
    assert updated_card.interval_days == 1  # First review
    assert updated_card.stability > 0.0
    assert updated_card.difficulty <= card_state.difficulty


def test_scheduler_review_easy():
    """Test scheduler with 'easy' rating"""
    scheduler = FSRS4Scheduler()
    card_state = scheduler.init_card("test_card_1")
    
    # Review with 'easy' rating
    updated_card = scheduler.review_card(card_state, ReviewRating.EASY)
    
    assert updated_card.repetitions == 1
    assert updated_card.interval_days == 1  # First review
    assert updated_card.stability > 0.0
    assert updated_card.difficulty <= card_state.difficulty  # Should decrease or stay same


def test_scheduler_multiple_reviews():
    """Test scheduler with multiple reviews"""
    scheduler = FSRS4Scheduler()
    card_state = scheduler.init_card("test_card_1")
    
    # First review - good
    card_state = scheduler.review_card(card_state, ReviewRating.GOOD)
    assert card_state.repetitions == 1
    assert card_state.interval_days == 1
    
    # Second review - good
    card_state = scheduler.review_card(card_state, ReviewRating.GOOD)
    assert card_state.repetitions == 2
    assert card_state.interval_days == 6  # Second review interval
    
    # Third review - good
    card_state = scheduler.review_card(card_state, ReviewRating.GOOD)
    assert card_state.repetitions == 3
    assert card_state.interval_days >= 6  # Interval should increase or stay same


def test_scheduler_get_due_cards():
    """Test getting due cards"""
    scheduler = FSRS4Scheduler()
    
    # Create cards with different due dates
    today = date.today()
    yesterday = today - timedelta(days=1)
    tomorrow = today + timedelta(days=1)
    
    cards = [
        CardState("card1", due_date=yesterday),  # Overdue
        CardState("card2", due_date=today),      # Due today
        CardState("card3", due_date=tomorrow)    # Due tomorrow
    ]
    
    due_cards = scheduler.get_due_cards(cards, today)
    
    assert len(due_cards) == 2  # Only overdue and due today
    assert due_cards[0].card_id == "card1"  # Overdue first
    assert due_cards[1].card_id == "card2"


def test_database_manager_add_cards(temp_db, sample_flashcards):
    """Test adding cards to database"""
    temp_db.add_cards(sample_flashcards, "lecture_1", "user_1")
    
    # Verify cards were added
    user_cards = temp_db.get_user_cards("user_1")
    assert len(user_cards) == 3
    
    # Check card details
    card_details = temp_db.get_card_details(user_cards[0].card_id)
    assert card_details is not None
    assert card_details['front'] == "What is machine learning?"
    assert card_details['back'] == "The study of algorithms that can learn from data"


def test_database_manager_review_logging(temp_db, sample_flashcards):
    """Test review logging in database"""
    # Add cards first
    temp_db.add_cards(sample_flashcards, "lecture_1", "user_1")
    user_cards = temp_db.get_user_cards("user_1")
    
    # Get card state
    card_state = temp_db.get_card_state(user_cards[0].card_id)
    assert card_state is not None
    
    # Review the card
    scheduler = FSRS4Scheduler()
    updated_card = scheduler.review_card(card_state, ReviewRating.GOOD)
    
    # Update in database
    temp_db.update_card_state(updated_card)
    
    # Log the review
    temp_db.log_review(
        card_state.card_id,
        "user_1",
        ReviewRating.GOOD,
        card_state,
        updated_card
    )
    
    # Verify the card state was updated
    updated_state = temp_db.get_card_state(card_state.card_id)
    assert updated_state.repetitions == 1
    assert updated_state.interval_days == 1


def test_agent_process_new_lecture(agent, sample_notes):
    """Test processing a new lecture"""
    # Create mock RAG processor
    rag_processor = MockRAGProcessor()
    
    # Process the lecture
    result = agent.process_new_lecture("lecture_1", "user_1", sample_notes, rag_processor)
    
    assert result['lecture_id'] == "lecture_1"
    assert result['user_id'] == "user_1"
    assert result['cards_created'] > 0
    assert 'next_review_date' in result


def test_agent_get_due_cards(agent, sample_flashcards):
    """Test getting due cards for a user"""
    # Add cards to database
    agent.db_manager.add_cards(sample_flashcards, "lecture_1", "user_1")
    
    # Get due cards
    due_cards = agent.get_due_cards("user_1")
    
    assert len(due_cards) == 3  # All cards should be due today
    assert all(card['user_id'] == "user_1" for card in due_cards)


def test_agent_review_session(agent, sample_flashcards):
    """Test review session functionality"""
    # Add cards to database
    agent.db_manager.add_cards(sample_flashcards, "lecture_1", "user_1")
    
    # Start review session
    session_id = agent.start_review_session("user_1", max_cards=2)
    
    assert session_id is not None
    assert session_id in agent.active_sessions
    
    # Get session
    session = agent.active_sessions[session_id]
    assert session.user_id == "user_1"
    assert len(session.session_cards) == 2  # Limited to max_cards


def test_agent_review_card(agent, sample_flashcards):
    """Test reviewing a card in a session"""
    # Add cards and start session
    agent.db_manager.add_cards(sample_flashcards, "lecture_1", "user_1")
    session_id = agent.start_review_session("user_1", max_cards=1)
    
    # Review the card
    result = agent.review_card(session_id, "good")
    
    assert result['rating'] == "good"
    assert result['new_interval_days'] > 0
    assert result['new_ease'] > 0
    assert 'session_stats' in result


def test_agent_explain_card_differently(agent, sample_flashcards):
    """Test generating different explanations for cards"""
    # Add cards to database
    agent.db_manager.add_cards(sample_flashcards, "lecture_1", "user_1")
    user_cards = agent.db_manager.get_user_cards("user_1")
    
    # Generate different explanation
    card_id = user_cards[0].card_id
    explanation = agent.explain_card_differently(card_id, "simple")
    
    assert explanation is not None
    assert len(explanation) > 0


def test_agent_user_stats(agent, sample_flashcards):
    """Test getting user statistics"""
    # Add cards to database
    agent.db_manager.add_cards(sample_flashcards, "lecture_1", "user_1")
    
    # Get user stats
    stats = agent.get_user_stats("user_1")
    
    assert stats['total_cards'] == 3
    assert stats['due_today'] == 3
    assert 'retention_rate' in stats
    assert 'current_streak' in stats
    assert 'hardest_topics' in stats


def test_agent_cold_start_prioritization(agent, sample_notes):
    """Test cold-start prioritization for new users"""
    # Create many flashcards (simulate large lecture)
    many_flashcards = []
    for i in range(50):
        many_flashcards.append(Flashcard(
            type="qa",
            front=f"Question {i}",
            back=f"Answer {i}",
            source_ts=f"{i:02d}:00"
        ))
    
    # Add to database
    agent.db_manager.add_cards(many_flashcards, "large_lecture", "new_user")
    
    # Process lecture
    rag_processor = MockRAGProcessor()
    result = agent.process_new_lecture("large_lecture", "new_user", sample_notes, rag_processor)
    
    # Should have prioritized cards
    assert result['cards_prioritized'] <= 20  # Max 20 per day


def test_review_session_completion(agent, sample_flashcards):
    """Test review session completion"""
    # Add cards and start session
    agent.db_manager.add_cards(sample_flashcards, "lecture_1", "user_1")
    session_id = agent.start_review_session("user_1", max_cards=3)
    
    session = agent.active_sessions[session_id]
    
    # Review all cards
    while not session.is_complete():
        agent.review_card(session_id, "good")
    
    # Session should be complete
    assert session.is_complete()
    assert session.reviews_completed == 3


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
