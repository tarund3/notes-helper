"""
Flashcard generation and export for Anki
"""
import csv
import json
from typing import List, Dict, Any, Optional
from .schema import StructuredNotes, Flashcard
import logging

logger = logging.getLogger(__name__)


class FlashcardGenerator:
    """Generate flashcards from structured notes"""
    
    def __init__(self, max_cards: int = 20, min_cards: int = 10):
        """
        Initialize the flashcard generator
        
        Args:
            max_cards: Maximum number of cards to generate
            min_cards: Minimum number of cards to generate
        """
        self.max_cards = max_cards
        self.min_cards = min_cards
    
    def generate_flashcards(self, notes: StructuredNotes, llm_call_func) -> List[Flashcard]:
        """
        Generate flashcards from structured notes
        
        Args:
            notes: StructuredNotes object
            llm_call_func: Function to call the LLM
            
        Returns:
            List of Flashcard objects
        """
        if not notes:
            raise ValueError("Cannot generate flashcards from empty notes")
        
        # Create prompt for flashcard generation
        prompt = self._create_flashcard_prompt(notes)
        
        try:
            response = llm_call_func(prompt)
            cards_data = self._parse_flashcard_response(response)
        except Exception as e:
            logger.error(f"Failed to generate flashcards: {e}")
            cards_data = self._create_fallback_cards(notes)
        
        # Convert to Flashcard objects
        flashcards = []
        for card_data in cards_data:
            flashcard = Flashcard(
                type=card_data.get("type", "qa"),
                front=card_data.get("front", ""),
                back=card_data.get("back", ""),
                source_ts=card_data.get("source_ts", "")
            )
            flashcards.append(flashcard)
        
        # Limit number of cards
        if len(flashcards) > self.max_cards:
            flashcards = flashcards[:self.max_cards]
        
        return flashcards
    
    def _create_flashcard_prompt(self, notes: StructuredNotes) -> str:
        """
        Create prompt for flashcard generation
        
        Args:
            notes: StructuredNotes object
            
        Returns:
            Formatted prompt
        """
        notes_json = notes.model_dump_json(indent=2)
        
        return f"""SYSTEM: Create compact study flashcards from lecture notes.
Return CSV rows: ["type","front","back","source_ts"] where type ∈ {{"qa","cloze"}}.
Aim for 10–20 high-signal cards. Avoid duplicates, avoid trivia.

USER: Create flashcards from these lecture notes:

INPUT NOTES:
{notes_json}

Return valid JSON array in this format:
[
  {{"type": "qa", "front": "What is gradient descent?", "back": "An optimization algorithm that iteratively adjusts parameters to minimize a loss function", "source_ts": "13:12"}},
  {{"type": "cloze", "front": "Gradient descent uses the {{c1::gradient}} of the loss function to update parameters", "back": "gradient", "source_ts": "13:12"}},
  {{"type": "qa", "front": "What is the learning rate?", "back": "A hyperparameter that controls the step size in gradient descent", "source_ts": "15:30"}}
]

Focus on:
- Key concepts and definitions
- Important formulas or equations
- Cause-and-effect relationships
- Process steps
- Important facts and figures

Avoid:
- Trivial details
- Obvious information
- Duplicate concepts
- Overly complex questions"""
    
    def _parse_flashcard_response(self, response: str) -> List[Dict[str, Any]]:
        """
        Parse LLM response into flashcard data
        
        Args:
            response: Raw LLM response
            
        Returns:
            List of flashcard data dictionaries
        """
        try:
            # Try to extract JSON array from response
            json_start = response.find('[')
            json_end = response.rfind(']') + 1
            
            if json_start >= 0 and json_end > json_start:
                json_str = response[json_start:json_end]
                cards_data = json.loads(json_str)
                
                # Validate card data
                validated_cards = []
                for card in cards_data:
                    if isinstance(card, dict) and "front" in card and "back" in card:
                        validated_cards.append({
                            "type": card.get("type", "qa"),
                            "front": card["front"],
                            "back": card["back"],
                            "source_ts": card.get("source_ts", "")
                        })
                
                return validated_cards
            else:
                raise ValueError("No JSON array found in response")
        
        except (json.JSONDecodeError, ValueError) as e:
            logger.error(f"Failed to parse flashcard response: {e}")
            raise ValueError(f"Invalid JSON response: {e}")
    
    def _create_fallback_cards(self, notes: StructuredNotes) -> List[Dict[str, Any]]:
        """
        Create fallback flashcards when LLM fails
        
        Args:
            notes: StructuredNotes object
            
        Returns:
            List of fallback flashcard data
        """
        cards = []
        
        # Create cards from key terms
        for term in notes.key_terms[:5]:  # Limit to first 5 terms
            cards.append({
                "type": "qa",
                "front": f"What is {term}?",
                "back": f"Key concept from {notes.title}",
                "source_ts": ""
            })
        
        # Create cards from outline sections
        for i, section in enumerate(notes.outline[:3]):  # Limit to first 3 sections
            cards.append({
                "type": "qa",
                "front": f"What are the main points in {section.h2}?",
                "back": "; ".join(section.bullets[:3]),  # First 3 bullets
                "source_ts": ""
            })
        
        return cards
    
    def export_anki_csv(self, flashcards: List[Flashcard], file_path: str):
        """
        Export flashcards to Anki CSV format
        
        Args:
            flashcards: List of Flashcard objects
            file_path: Path to save the CSV file
        """
        with open(file_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            
            # Write header
            writer.writerow(["type", "front", "back", "source_ts"])
            
            # Write cards
            for card in flashcards:
                writer.writerow([card.type, card.front, card.back, card.source_ts])
        
        logger.info(f"Exported {len(flashcards)} flashcards to {file_path}")
    
    def export_anki_json(self, flashcards: List[Flashcard], file_path: str):
        """
        Export flashcards to JSON format
        
        Args:
            flashcards: List of Flashcard objects
            file_path: Path to save the JSON file
        """
        cards_data = []
        for card in flashcards:
            cards_data.append({
                "type": card.type,
                "front": card.front,
                "back": card.back,
                "source_ts": card.source_ts
            })
        
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(cards_data, f, indent=2, ensure_ascii=False)
        
        logger.info(f"Exported {len(flashcards)} flashcards to {file_path}")
    
    def create_cloze_cards(self, text: str, key_terms: List[str]) -> List[Flashcard]:
        """
        Create cloze deletion cards from text and key terms
        
        Args:
            text: Text to create cloze cards from
            key_terms: List of terms to create cloze deletions for
            
        Returns:
            List of Flashcard objects
        """
        cloze_cards = []
        
        for term in key_terms:
            if term.lower() in text.lower():
                # Create cloze deletion
                cloze_text = text.replace(term, f"{{{{c1::{term}}}}}")
                cloze_cards.append(Flashcard(
                    type="cloze",
                    front=cloze_text,
                    back=term,
                    source_ts=""
                ))
        
        return cloze_cards
    
    def create_qa_cards(self, notes: StructuredNotes) -> List[Flashcard]:
        """
        Create Q&A cards from structured notes
        
        Args:
            notes: StructuredNotes object
            
        Returns:
            List of Flashcard objects
        """
        qa_cards = []
        
        # Create cards from key terms
        for term in notes.key_terms:
            qa_cards.append(Flashcard(
                type="qa",
                front=f"What is {term}?",
                back=f"Key concept from {notes.title}",
                source_ts=""
            ))
        
        # Create cards from outline sections
        for section in notes.outline:
            if len(section.bullets) > 0:
                qa_cards.append(Flashcard(
                    type="qa",
                    front=f"What are the main points in {section.h2}?",
                    back="; ".join(section.bullets),
                    source_ts=""
                ))
        
        return qa_cards


# Convenience functions
def generate_flashcards(notes: StructuredNotes, llm_call_func) -> List[Flashcard]:
    """
    Convenience function to generate flashcards
    
    Args:
        notes: StructuredNotes object
        llm_call_func: Function to call the LLM
        
    Returns:
        List of Flashcard objects
    """
    generator = FlashcardGenerator()
    return generator.generate_flashcards(notes, llm_call_func)


def export_anki_csv(cards: List[Flashcard], path: str):
    """
    Convenience function to export flashcards to Anki CSV
    
    Args:
        cards: List of Flashcard objects
        path: Path to save the CSV file
    """
    generator = FlashcardGenerator()
    generator.export_anki_csv(cards, path)
