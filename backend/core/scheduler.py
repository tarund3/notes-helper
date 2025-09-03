"""
FSRS-4 Spaced Repetition Scheduler for Teaching Assistant Agent
Implements the Free Spaced Repetition Scheduler algorithm for optimal learning intervals
"""
import math
from datetime import datetime, timedelta, date
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class ReviewRating(Enum):
    """Review ratings for spaced repetition"""
    AGAIN = "again"  # 0 - Complete blackout
    HARD = "hard"    # 1 - Incorrect response; correct one remembered
    GOOD = "good"    # 2 - Correct response after hesitation
    EASY = "easy"    # 3 - Perfect response


@dataclass
class CardState:
    """State of a flashcard for spaced repetition"""
    card_id: str
    ease: float = 2.5  # Ease factor (default 2.5)
    interval_days: int = 1  # Current interval in days
    repetitions: int = 0  # Number of successful repetitions
    due_date: date = None  # When the card is due for review
    stability: float = 0.0  # Memory stability (FSRS concept)
    difficulty: float = 5.0  # Memory difficulty (FSRS concept)
    last_review: Optional[datetime] = None
    
    def __post_init__(self):
        if self.due_date is None:
            self.due_date = date.today()


class FSRS4Scheduler:
    """
    Free Spaced Repetition Scheduler v4 implementation
    Based on the FSRS-4 algorithm for optimal spaced repetition
    """
    
    def __init__(self):
        # FSRS-4 parameters (can be tuned based on user performance)
        self.params = {
            'request_retention': 0.9,  # Target retention rate
            'maximum_interval': 36500,  # Maximum interval in days
            'w': [  # FSRS-4 weights (simplified version)
                0.4, 0.6, 2.4, 5.8, 4.93, 0.94, 0.86, 0.01,
                1.49, 0.14, 0.94, 2.18, 0.05, 0.34, 1.26, 0.29,
                2.61, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
                0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0
            ]
        }
    
    def init_card(self, card_id: str) -> CardState:
        """
        Initialize a new card for spaced repetition
        
        Args:
            card_id: Unique identifier for the card
            
        Returns:
            CardState object for the new card
        """
        return CardState(
            card_id=card_id,
            ease=2.5,
            interval_days=1,
            repetitions=0,
            due_date=date.today(),
            stability=0.0,
            difficulty=5.0
        )
    
    def review_card(self, card_state: CardState, rating: ReviewRating, 
                   review_time: Optional[datetime] = None) -> CardState:
        """
        Process a card review and update its state
        
        Args:
            card_state: Current state of the card
            rating: How well the user performed
            review_time: When the review occurred (defaults to now)
            
        Returns:
            Updated CardState
        """
        if review_time is None:
            review_time = datetime.now()
        
        # Update last review time
        card_state.last_review = review_time
        
        # Convert rating to numeric value
        rating_value = {
            ReviewRating.AGAIN: 0,
            ReviewRating.HARD: 1,
            ReviewRating.GOOD: 2,
            ReviewRating.EASY: 3
        }[rating]
        
        # FSRS-4 algorithm implementation
        if rating_value == 0:  # Again
            card_state.repetitions = 0
            card_state.interval_days = 1
            card_state.difficulty = min(card_state.difficulty + 0.2, 10.0)
            card_state.stability = 0.0
        else:
            # Calculate new stability and difficulty
            if card_state.repetitions == 0:
                # First review
                card_state.stability = self._calc_initial_stability(rating_value)
                card_state.difficulty = self._calc_initial_difficulty(rating_value)
            else:
                # Subsequent reviews
                card_state.stability = self._calc_new_stability(
                    card_state.stability, card_state.difficulty, rating_value
                )
                card_state.difficulty = self._calc_new_difficulty(
                    card_state.difficulty, rating_value
                )
            
            # Update repetitions and interval
            card_state.repetitions += 1
            
            if rating_value >= 2:  # Good or Easy
                if card_state.repetitions == 1:
                    card_state.interval_days = 1
                elif card_state.repetitions == 2:
                    card_state.interval_days = 6
                else:
                    card_state.interval_days = int(
                        card_state.interval_days * card_state.stability
                    )
            else:  # Hard
                card_state.interval_days = max(1, int(card_state.interval_days * 0.8))
        
        # Cap maximum interval
        card_state.interval_days = min(
            card_state.interval_days, 
            self.params['maximum_interval']
        )
        
        # Calculate next due date
        card_state.due_date = date.today() + timedelta(days=card_state.interval_days)
        
        # Update ease factor (for compatibility with Anki-style systems)
        card_state.ease = max(1.3, card_state.stability / 2.0)
        
        logger.info(f"Card {card_state.card_id} reviewed with rating {rating.value}, "
                   f"new interval: {card_state.interval_days} days")
        
        return card_state
    
    def _calc_initial_stability(self, rating: int) -> float:
        """Calculate initial stability for first review"""
        if rating == 1:  # Hard
            return 0.5
        elif rating == 2:  # Good
            return 1.0
        elif rating == 3:  # Easy
            return 2.0
        else:
            return 0.0
    
    def _calc_initial_difficulty(self, rating: int) -> float:
        """Calculate initial difficulty for first review"""
        if rating == 1:  # Hard
            return 6.0
        elif rating == 2:  # Good
            return 5.0
        elif rating == 3:  # Easy
            return 4.0
        else:
            return 8.0
    
    def _calc_new_stability(self, old_stability: float, difficulty: float, 
                           rating: int) -> float:
        """Calculate new stability based on FSRS-4 algorithm"""
        if rating == 1:  # Hard
            return old_stability * 0.8
        elif rating == 2:  # Good
            return old_stability * (1.0 + 0.1 * (5 - difficulty))
        elif rating == 3:  # Easy
            return old_stability * (1.0 + 0.2 * (5 - difficulty))
        else:
            return old_stability * 0.5
    
    def _calc_new_difficulty(self, old_difficulty: float, rating: int) -> float:
        """Calculate new difficulty based on FSRS-4 algorithm"""
        if rating == 1:  # Hard
            return min(old_difficulty + 0.2, 10.0)
        elif rating == 2:  # Good
            return old_difficulty
        elif rating == 3:  # Easy
            return max(old_difficulty - 0.2, 1.0)
        else:
            return min(old_difficulty + 0.3, 10.0)
    
    def get_due_cards(self, cards: List[CardState], 
                     target_date: Optional[date] = None) -> List[CardState]:
        """
        Get cards that are due for review
        
        Args:
            cards: List of all card states
            target_date: Date to check for due cards (defaults to today)
            
        Returns:
            List of cards due for review
        """
        if target_date is None:
            target_date = date.today()
        
        due_cards = [card for card in cards if card.due_date <= target_date]
        
        # Sort by due date (oldest first)
        due_cards.sort(key=lambda x: x.due_date)
        
        logger.info(f"Found {len(due_cards)} cards due for review on {target_date}")
        
        return due_cards
    
    def get_review_stats(self, cards: List[CardState]) -> Dict[str, float]:
        """
        Calculate review statistics for a set of cards
        
        Args:
            cards: List of card states
            
        Returns:
            Dictionary with review statistics
        """
        if not cards:
            return {
                'total_cards': 0,
                'due_today': 0,
                'overdue': 0,
                'avg_interval': 0.0,
                'avg_ease': 0.0,
                'retention_rate': 0.0
            }
        
        today = date.today()
        due_today = len([c for c in cards if c.due_date <= today])
        overdue = len([c for c in cards if c.due_date < today])
        
        avg_interval = sum(c.interval_days for c in cards) / len(cards)
        avg_ease = sum(c.ease for c in cards) / len(cards)
        
        # Calculate retention rate (cards with repetitions > 0)
        reviewed_cards = [c for c in cards if c.repetitions > 0]
        if reviewed_cards:
            retention_rate = len([c for c in reviewed_cards if c.ease >= 2.0]) / len(reviewed_cards)
        else:
            retention_rate = 0.0
        
        return {
            'total_cards': len(cards),
            'due_today': due_today,
            'overdue': overdue,
            'avg_interval': avg_interval,
            'avg_ease': avg_ease,
            'retention_rate': retention_rate
        }


class ReviewSession:
    """Manages a review session for a user"""
    
    def __init__(self, user_id: str, scheduler: FSRS4Scheduler):
        self.user_id = user_id
        self.scheduler = scheduler
        self.session_cards: List[CardState] = []
        self.current_index = 0
        self.session_start = datetime.now()
        self.reviews_completed = 0
    
    def add_cards(self, cards: List[CardState]):
        """Add cards to the review session"""
        self.session_cards.extend(cards)
        logger.info(f"Added {len(cards)} cards to review session for user {self.user_id}")
    
    def get_next_card(self) -> Optional[CardState]:
        """Get the next card to review"""
        if self.current_index >= len(self.session_cards):
            return None
        
        return self.session_cards[self.current_index]
    
    def review_current_card(self, rating: ReviewRating) -> CardState:
        """Review the current card and move to next"""
        if self.current_index >= len(self.session_cards):
            raise IndexError("No more cards to review")
        
        current_card = self.session_cards[self.current_index]
        updated_card = self.scheduler.review_card(current_card, rating)
        self.session_cards[self.current_index] = updated_card
        
        self.current_index += 1
        self.reviews_completed += 1
        
        return updated_card
    
    def is_complete(self) -> bool:
        """Check if the review session is complete"""
        return self.current_index >= len(self.session_cards)
    
    def get_session_stats(self) -> Dict[str, any]:
        """Get statistics for the current session"""
        session_duration = datetime.now() - self.session_start
        
        return {
            'user_id': self.user_id,
            'cards_in_session': len(self.session_cards),
            'reviews_completed': self.reviews_completed,
            'remaining_cards': len(self.session_cards) - self.current_index,
            'session_duration_minutes': session_duration.total_seconds() / 60,
            'is_complete': self.is_complete()
        }


# Convenience functions
def create_scheduler() -> FSRS4Scheduler:
    """Create a new FSRS-4 scheduler instance"""
    return FSRS4Scheduler()


def create_review_session(user_id: str, scheduler: Optional[FSRS4Scheduler] = None) -> ReviewSession:
    """Create a new review session for a user"""
    if scheduler is None:
        scheduler = create_scheduler()
    return ReviewSession(user_id, scheduler)
