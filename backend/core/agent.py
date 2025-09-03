"""
Teaching Assistant Agent - Core functionality for spaced repetition and adaptive learning
"""
import uuid
from datetime import datetime, date, timedelta
from typing import List, Dict, Optional, Any
import logging

from .scheduler import FSRS4Scheduler, ReviewRating, CardState, ReviewSession
from .database import DatabaseManager, get_db_manager
from .schema import Flashcard, StructuredNotes
from .rag import RAGProcessor
from .flashcards import FlashcardGenerator

logger = logging.getLogger(__name__)


class TeachingAssistantAgent:
    """
    Teaching Assistant Agent that manages spaced repetition and adaptive learning
    """
    
    def __init__(self, db_manager: Optional[DatabaseManager] = None):
        """
        Initialize the Teaching Assistant Agent
        
        Args:
            db_manager: Database manager instance
        """
        self.db_manager = db_manager or get_db_manager()
        self.scheduler = FSRS4Scheduler()
        self.active_sessions: Dict[str, ReviewSession] = {}
    
    def process_new_lecture(self, lecture_id: str, user_id: str, 
                           notes: StructuredNotes, rag_processor: RAGProcessor) -> Dict[str, Any]:
        """
        Process a new lecture and create spaced repetition schedule
        
        Args:
            lecture_id: ID of the lecture
            user_id: ID of the user
            notes: Structured notes from the lecture
            rag_processor: RAG processor for the lecture
            
        Returns:
            Dictionary with processing results
        """
        logger.info(f"Processing new lecture {lecture_id} for user {user_id}")
        
        # Generate flashcards from structured notes
        flashcard_generator = FlashcardGenerator()
        flashcards = flashcard_generator.generate_flashcards(notes, self._mock_llm_call)
        
        # Add cards to database
        self.db_manager.add_cards(flashcards, lecture_id, user_id)
        
        # Initialize card states for spaced repetition
        card_states = []
        for flashcard in flashcards:
            card_id = f"{lecture_id}_{flashcard.front[:20]}"
            card_state = self.scheduler.init_card(card_id)
            self.db_manager.update_card_state(card_state)
            card_states.append(card_state)
        
        # Apply cold-start prioritization (max 20 cards per day)
        prioritized_cards = self._prioritize_new_cards(card_states, user_id)
        
        logger.info(f"Created {len(flashcards)} flashcards for lecture {lecture_id}")
        
        return {
            'lecture_id': lecture_id,
            'user_id': user_id,
            'cards_created': len(flashcards),
            'cards_prioritized': len(prioritized_cards),
            'next_review_date': min(card.due_date for card in prioritized_cards).isoformat()
        }
    
    def get_due_cards(self, user_id: str, target_date: Optional[date] = None) -> List[Dict[str, Any]]:
        """
        Get cards due for review for a user
        
        Args:
            user_id: ID of the user
            target_date: Date to check for due cards
            
        Returns:
            List of card information dictionaries
        """
        card_states = self.db_manager.get_due_cards(user_id, target_date)
        
        # Get detailed card information
        cards_info = []
        for card_state in card_states:
            card_details = self.db_manager.get_card_details(card_state.card_id)
            if card_details:
                cards_info.append({
                    'card_id': card_state.card_id,
                    'user_id': user_id,
                    'front': card_details['front'],
                    'back': card_details['back'],
                    'source_ts': card_details['source_ts'],
                    'lecture_title': card_details.get('lecture_title', 'Unknown'),
                    'due_date': card_state.due_date.isoformat(),
                    'interval_days': card_state.interval_days,
                    'repetitions': card_state.repetitions,
                    'ease': card_state.ease
                })
        
        return cards_info
    
    def start_review_session(self, user_id: str, max_cards: int = 20) -> str:
        """
        Start a new review session for a user
        
        Args:
            user_id: ID of the user
            max_cards: Maximum number of cards to include in session
            
        Returns:
            Session ID
        """
        # Get due cards
        due_cards = self.db_manager.get_due_cards(user_id)
        
        # Limit to max_cards
        session_cards = due_cards[:max_cards]
        
        # Create review session
        session_id = str(uuid.uuid4())
        session = ReviewSession(user_id, self.scheduler)
        session.add_cards(session_cards)
        
        # Store session
        self.active_sessions[session_id] = session
        
        # Create database session record
        self.db_manager.create_session(session_id, user_id, len(session_cards))
        
        logger.info(f"Started review session {session_id} for user {user_id} with {len(session_cards)} cards")
        
        return session_id
    
    def review_card(self, session_id: str, rating: str) -> Dict[str, Any]:
        """
        Review a card in a session
        
        Args:
            session_id: ID of the review session
            rating: Review rating (again, hard, good, easy)
            
        Returns:
            Dictionary with review results
        """
        if session_id not in self.active_sessions:
            raise ValueError(f"Session {session_id} not found")
        
        session = self.active_sessions[session_id]
        
        # Get current card
        current_card = session.get_next_card()
        if current_card is None:
            raise ValueError("No more cards to review in this session")
        
        # Convert rating string to enum
        rating_enum = ReviewRating(rating.lower())
        
        # Get card state before review
        card_state_before = self.db_manager.get_card_state(current_card.card_id)
        if card_state_before is None:
            raise ValueError(f"Card state not found for {current_card.card_id}")
        
        # Review the card
        updated_card = session.review_current_card(rating_enum)
        
        # Update database
        self.db_manager.update_card_state(updated_card)
        self.db_manager.log_review(
            current_card.card_id, 
            session.user_id, 
            rating_enum, 
            card_state_before, 
            updated_card
        )
        
        # Get next card
        next_card = session.get_next_card()
        next_card_info = None
        if next_card:
            card_details = self.db_manager.get_card_details(next_card.card_id)
            if card_details:
                next_card_info = {
                    'card_id': next_card.card_id,
                    'front': card_details['front'],
                    'back': card_details['back'],
                    'source_ts': card_details['source_ts'],
                    'lecture_title': card_details.get('lecture_title', 'Unknown')
                }
        
        # Update session in database
        session_stats = session.get_session_stats()
        self.db_manager.update_session(
            session_id, 
            session_stats['reviews_completed'],
            session_stats['is_complete'],
            session_stats['session_duration_minutes']
        )
        
        return {
            'reviewed_card_id': current_card.card_id,
            'rating': rating,
            'new_interval_days': updated_card.interval_days,
            'new_ease': updated_card.ease,
            'next_card': next_card_info,
            'session_stats': session_stats
        }
    
    def explain_card_differently(self, card_id: str, style: str = "simple") -> str:
        """
        Generate a different explanation for a card
        
        Args:
            card_id: ID of the card
            style: Explanation style (simple, detailed, example)
            
        Returns:
            New explanation text
        """
        # Get card details
        card_details = self.db_manager.get_card_details(card_id)
        if not card_details:
            raise ValueError(f"Card {card_id} not found")
        
        # Get source context from RAG (if available)
        # For now, use the original back text and enhance it
        original_back = card_details['back']
        
        # Generate new explanation based on style
        if style == "simple":
            prompt = f"Explain this concept in simple terms that a high school student would understand: {original_back}"
        elif style == "detailed":
            prompt = f"Provide a detailed explanation with examples: {original_back}"
        elif style == "example":
            prompt = f"Explain this concept with a practical example: {original_back}"
        else:
            prompt = f"Explain this concept differently: {original_back}"
        
        # Use mock LLM for now (replace with real LLM integration)
        new_explanation = self._mock_llm_call(prompt)
        
        logger.info(f"Generated new explanation for card {card_id} in style '{style}'")
        
        return new_explanation
    
    def get_user_stats(self, user_id: str) -> Dict[str, Any]:
        """
        Get comprehensive statistics for a user
        
        Args:
            user_id: ID of the user
            
        Returns:
            Dictionary with user statistics
        """
        stats = self.db_manager.get_review_stats(user_id)
        
        # Add additional calculated stats
        if stats['total_cards'] > 0:
            stats['completion_rate'] = stats['recent_reviews'] / stats['total_cards']
        else:
            stats['completion_rate'] = 0.0
        
        # Calculate streak (consecutive days with reviews)
        stats['current_streak'] = self._calculate_streak(user_id)
        
        # Get hardest topics (cards with lowest ease)
        hardest_cards = self._get_hardest_cards(user_id, limit=5)
        stats['hardest_topics'] = hardest_cards
        
        return stats
    
    def _prioritize_new_cards(self, card_states: List[CardState], user_id: str) -> List[CardState]:
        """
        Apply cold-start prioritization to new cards
        
        Args:
            card_states: List of new card states
            user_id: ID of the user
            
        Returns:
            Prioritized list of card states
        """
        # Get existing cards for the user
        existing_cards = self.db_manager.get_user_cards(user_id)
        
        # If user has many cards, spread new cards over multiple days
        if len(existing_cards) > 50:
            max_new_per_day = 20
            days_to_spread = max(1, len(card_states) // max_new_per_day)
            
            for i, card_state in enumerate(card_states):
                # Spread cards over multiple days
                days_offset = i // max_new_per_day
                card_state.due_date = date.today() + timedelta(days=days_offset)
        
        return card_states
    
    def _calculate_streak(self, user_id: str) -> int:
        """
        Calculate current review streak for a user
        
        Args:
            user_id: ID of the user
            
        Returns:
            Current streak in days
        """
        # This would query the database for consecutive days with reviews
        # For now, return a mock value
        return 5  # Mock streak
    
    def _get_hardest_cards(self, user_id: str, limit: int = 5) -> List[Dict[str, Any]]:
        """
        Get the hardest cards for a user (lowest ease factor)
        
        Args:
            user_id: ID of the user
            limit: Maximum number of cards to return
            
        Returns:
            List of hardest card information
        """
        # This would query the database for cards with lowest ease
        # For now, return mock data
        return [
            {'card_id': 'card1', 'front': 'What is machine learning?', 'ease': 1.5},
            {'card_id': 'card2', 'front': 'Explain gradient descent', 'ease': 1.8}
        ]
    
    def _mock_llm_call(self, prompt: str) -> str:
        """
        Mock LLM call for generating explanations
        
        Args:
            prompt: Input prompt
            
        Returns:
            Generated response
        """
        # Mock response based on prompt content
        if "simple" in prompt.lower():
            return "This is a simplified explanation that's easy to understand."
        elif "detailed" in prompt.lower():
            return "This is a detailed explanation with comprehensive information."
        elif "example" in prompt.lower():
            return "Here's a practical example to illustrate this concept."
        else:
            return "This is an alternative explanation of the concept."
    
    def cleanup_session(self, session_id: str):
        """
        Clean up a completed review session
        
        Args:
            session_id: ID of the session to clean up
        """
        if session_id in self.active_sessions:
            del self.active_sessions[session_id]
            logger.info(f"Cleaned up session {session_id}")


# Global agent instance
_agent_instance: Optional[TeachingAssistantAgent] = None


def get_agent() -> TeachingAssistantAgent:
    """
    Get global Teaching Assistant Agent instance
    
    Returns:
        TeachingAssistantAgent instance
    """
    global _agent_instance
    
    if _agent_instance is None:
        _agent_instance = TeachingAssistantAgent()
    
    return _agent_instance
