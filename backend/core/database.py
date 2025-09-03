"""
Database models and operations for Teaching Assistant Agent
"""
import sqlite3
import json
from datetime import datetime, date
from typing import List, Dict, Optional, Any
from pathlib import Path
import logging

from .schema import Flashcard
from .scheduler import CardState, ReviewRating

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manages database operations for the Teaching Assistant Agent"""
    
    def __init__(self, db_path: str = "backend/data/agent.db"):
        """
        Initialize database manager
        
        Args:
            db_path: Path to SQLite database file
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_database()
    
    def _init_database(self):
        """Initialize database tables"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Cards table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS cards (
                    card_id TEXT PRIMARY KEY,
                    lecture_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    front TEXT NOT NULL,
                    back TEXT NOT NULL,
                    source_ts TEXT,
                    ease REAL DEFAULT 2.5,
                    interval_days INTEGER DEFAULT 1,
                    repetitions INTEGER DEFAULT 0,
                    due_date DATE DEFAULT (date('now')),
                    stability REAL DEFAULT 0.0,
                    difficulty REAL DEFAULT 5.0,
                    last_review TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Review logs table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS review_logs (
                    review_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    card_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    rating TEXT NOT NULL,
                    interval_before INTEGER,
                    interval_after INTEGER,
                    ease_before REAL,
                    ease_after REAL,
                    repetitions_before INTEGER,
                    repetitions_after INTEGER,
                    FOREIGN KEY (card_id) REFERENCES cards (card_id)
                )
            """)
            
            # User sessions table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS user_sessions (
                    session_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    session_start TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    session_end TIMESTAMP,
                    cards_reviewed INTEGER DEFAULT 0,
                    total_cards INTEGER DEFAULT 0,
                    session_duration_minutes REAL,
                    is_complete BOOLEAN DEFAULT FALSE
                )
            """)
            
            # Create indexes for better performance
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_cards_user_due ON cards (user_id, due_date)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_cards_lecture ON cards (lecture_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_review_logs_card ON review_logs (card_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_review_logs_user ON review_logs (user_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user ON user_sessions (user_id)")
            
            conn.commit()
            logger.info("Database initialized successfully")
    
    def add_cards(self, cards: List[Flashcard], lecture_id: str, user_id: str):
        """
        Add new cards to the database
        
        Args:
            cards: List of Flashcard objects
            lecture_id: ID of the lecture
            user_id: ID of the user
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            for card in cards:
                cursor.execute("""
                    INSERT OR REPLACE INTO cards 
                    (card_id, lecture_id, user_id, front, back, source_ts, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                """, (
                    f"{lecture_id}_{card.front[:20]}",  # Simple card ID generation
                    lecture_id,
                    user_id,
                    card.front,
                    card.back,
                    card.source_ts or ""
                ))
            
            conn.commit()
            logger.info(f"Added {len(cards)} cards for lecture {lecture_id}, user {user_id}")
    
    def get_card_state(self, card_id: str) -> Optional[CardState]:
        """
        Get the current state of a card
        
        Args:
            card_id: ID of the card
            
        Returns:
            CardState object or None if not found
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT card_id, ease, interval_days, repetitions, due_date, 
                       stability, difficulty, last_review
                FROM cards WHERE card_id = ?
            """, (card_id,))
            
            row = cursor.fetchone()
            if row:
                return CardState(
                    card_id=row[0],
                    ease=row[1],
                    interval_days=row[2],
                    repetitions=row[3],
                    due_date=datetime.strptime(row[4], '%Y-%m-%d').date() if row[4] else date.today(),
                    stability=row[5],
                    difficulty=row[6],
                    last_review=datetime.fromisoformat(row[7]) if row[7] else None
                )
            return None
    
    def update_card_state(self, card_state: CardState):
        """
        Update the state of a card in the database
        
        Args:
            card_state: Updated CardState object
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                UPDATE cards 
                SET ease = ?, interval_days = ?, repetitions = ?, due_date = ?,
                    stability = ?, difficulty = ?, last_review = ?, updated_at = CURRENT_TIMESTAMP
                WHERE card_id = ?
            """, (
                card_state.ease,
                card_state.interval_days,
                card_state.repetitions,
                card_state.due_date.isoformat(),
                card_state.stability,
                card_state.difficulty,
                card_state.last_review.isoformat() if card_state.last_review else None,
                card_state.card_id
            ))
            
            conn.commit()
    
    def log_review(self, card_id: str, user_id: str, rating: ReviewRating, 
                   card_state_before: CardState, card_state_after: CardState):
        """
        Log a review in the database
        
        Args:
            card_id: ID of the card
            user_id: ID of the user
            rating: Review rating
            card_state_before: Card state before review
            card_state_after: Card state after review
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO review_logs 
                (card_id, user_id, rating, interval_before, interval_after,
                 ease_before, ease_after, repetitions_before, repetitions_after)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                card_id,
                user_id,
                rating.value,
                card_state_before.interval_days,
                card_state_after.interval_days,
                card_state_before.ease,
                card_state_after.ease,
                card_state_before.repetitions,
                card_state_after.repetitions
            ))
            
            conn.commit()
    
    def get_due_cards(self, user_id: str, target_date: Optional[date] = None) -> List[CardState]:
        """
        Get cards due for review for a user
        
        Args:
            user_id: ID of the user
            target_date: Date to check for due cards (defaults to today)
            
        Returns:
            List of CardState objects
        """
        if target_date is None:
            target_date = date.today()
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT card_id, ease, interval_days, repetitions, due_date,
                       stability, difficulty, last_review
                FROM cards 
                WHERE user_id = ? AND due_date <= ?
                ORDER BY due_date ASC
            """, (user_id, target_date.isoformat()))
            
            cards = []
            for row in cursor.fetchall():
                cards.append(CardState(
                    card_id=row[0],
                    ease=row[1],
                    interval_days=row[2],
                    repetitions=row[3],
                    due_date=datetime.strptime(row[4], '%Y-%m-%d').date(),
                    stability=row[5],
                    difficulty=row[6],
                    last_review=datetime.fromisoformat(row[7]) if row[7] else None
                ))
            
            return cards
    
    def get_user_cards(self, user_id: str) -> List[CardState]:
        """
        Get all cards for a user
        
        Args:
            user_id: ID of the user
            
        Returns:
            List of CardState objects
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT card_id, ease, interval_days, repetitions, due_date,
                       stability, difficulty, last_review
                FROM cards 
                WHERE user_id = ?
                ORDER BY due_date ASC
            """, (user_id,))
            
            cards = []
            for row in cursor.fetchall():
                cards.append(CardState(
                    card_id=row[0],
                    ease=row[1],
                    interval_days=row[2],
                    repetitions=row[3],
                    due_date=datetime.strptime(row[4], '%Y-%m-%d').date(),
                    stability=row[5],
                    difficulty=row[6],
                    last_review=datetime.fromisoformat(row[7]) if row[7] else None
                ))
            
            return cards
    
    def get_review_stats(self, user_id: str) -> Dict[str, Any]:
        """
        Get review statistics for a user
        
        Args:
            user_id: ID of the user
            
        Returns:
            Dictionary with review statistics
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Get basic card stats
            cursor.execute("""
                SELECT COUNT(*), AVG(ease), AVG(interval_days), 
                       COUNT(CASE WHEN due_date <= date('now') THEN 1 END),
                       COUNT(CASE WHEN due_date < date('now') THEN 1 END)
                FROM cards WHERE user_id = ?
            """, (user_id,))
            
            row = cursor.fetchone()
            total_cards = row[0] or 0
            avg_ease = row[1] or 0.0
            avg_interval = row[2] or 0.0
            due_today = row[3] or 0
            overdue = row[4] or 0
            
            # Get retention rate from recent reviews
            cursor.execute("""
                SELECT COUNT(*), 
                       COUNT(CASE WHEN rating IN ('good', 'easy') THEN 1 END)
                FROM review_logs 
                WHERE user_id = ? AND timestamp >= date('now', '-7 days')
            """, (user_id,))
            
            row = cursor.fetchone()
            recent_reviews = row[0] or 0
            successful_reviews = row[1] or 0
            retention_rate = (successful_reviews / recent_reviews) if recent_reviews > 0 else 0.0
            
            # Get streak (consecutive days with reviews)
            cursor.execute("""
                SELECT COUNT(DISTINCT date(timestamp)) as review_days
                FROM review_logs 
                WHERE user_id = ? AND timestamp >= date('now', '-30 days')
            """, (user_id,))
            
            row = cursor.fetchone()
            review_days = row[0] or 0
            
            return {
                'total_cards': total_cards,
                'due_today': due_today,
                'overdue': overdue,
                'avg_interval': avg_interval,
                'avg_ease': avg_ease,
                'retention_rate': retention_rate,
                'review_days_30': review_days,
                'recent_reviews': recent_reviews
            }
    
    def create_session(self, session_id: str, user_id: str, total_cards: int) -> str:
        """
        Create a new review session
        
        Args:
            session_id: Unique session identifier
            user_id: ID of the user
            total_cards: Total number of cards in the session
            
        Returns:
            Session ID
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO user_sessions (session_id, user_id, total_cards)
                VALUES (?, ?, ?)
            """, (session_id, user_id, total_cards))
            
            conn.commit()
            return session_id
    
    def update_session(self, session_id: str, cards_reviewed: int, 
                      is_complete: bool = False, duration_minutes: float = None):
        """
        Update a review session
        
        Args:
            session_id: Session ID
            cards_reviewed: Number of cards reviewed
            is_complete: Whether the session is complete
            duration_minutes: Session duration in minutes
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                UPDATE user_sessions 
                SET cards_reviewed = ?, is_complete = ?, 
                    session_duration_minutes = ?, session_end = CURRENT_TIMESTAMP
                WHERE session_id = ?
            """, (cards_reviewed, is_complete, duration_minutes, session_id))
            
            conn.commit()
    
    def get_card_details(self, card_id: str) -> Optional[Dict[str, Any]]:
        """
        Get detailed information about a card
        
        Args:
            card_id: ID of the card
            
        Returns:
            Dictionary with card details or None
        """
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT card_id, lecture_id, user_id, front, back, source_ts,
                       ease, interval_days, repetitions, due_date, stability, 
                       difficulty, last_review, created_at, updated_at
                FROM cards
                WHERE card_id = ?
            """, (card_id,))
            
            row = cursor.fetchone()
            if row:
                return {
                    'card_id': row[0],
                    'lecture_id': row[1],
                    'user_id': row[2],
                    'front': row[3],
                    'back': row[4],
                    'source_ts': row[5],
                    'ease': row[6],
                    'interval_days': row[7],
                    'repetitions': row[8],
                    'due_date': row[9],
                    'stability': row[10],
                    'difficulty': row[11],
                    'last_review': row[12],
                    'created_at': row[13],
                    'updated_at': row[14],
                    'lecture_title': f"Lecture {row[1]}"  # Simple fallback
                }
            return None


# Global database manager instance
_db_manager: Optional[DatabaseManager] = None


def get_db_manager(db_path: str = "backend/data/agent.db") -> DatabaseManager:
    """
    Get global database manager instance
    
    Args:
        db_path: Path to database file
        
    Returns:
        DatabaseManager instance
    """
    global _db_manager
    
    if _db_manager is None:
        _db_manager = DatabaseManager(db_path)
    
    return _db_manager
