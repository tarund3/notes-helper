"""
Streamlit Review Interface for Teaching Assistant Agent
"""
import streamlit as st
import requests
import json
from datetime import datetime, date
from typing import Dict, List, Optional

# Configure page
st.set_page_config(
    page_title="Study Review - Lecture Note Synthesizer",
    page_icon="📚",
    layout="wide"
)

# API base URL
API_BASE_URL = "http://localhost:8000"

# Initialize session state
if "user_id" not in st.session_state:
    st.session_state.user_id = "demo_user"
if "current_session_id" not in st.session_state:
    st.session_state.current_session_id = None
if "current_card" not in st.session_state:
    st.session_state.current_card = None
if "show_answer" not in st.session_state:
    st.session_state.show_answer = False


def call_api(endpoint, method="GET", data=None, params=None):
    """Helper function to call the API"""
    try:
        url = f"{API_BASE_URL}{endpoint}"
        
        if method == "GET":
            response = requests.get(url, params=params)
        elif method == "POST":
            response = requests.post(url, json=data, params=params)
        
        response.raise_for_status()
        return response.json()
    
    except requests.exceptions.RequestException as e:
        st.error(f"API Error: {e}")
        return None


def main():
    """Main Streamlit app for review interface"""
    st.title("📚 Study Review - Teaching Assistant Agent")
    st.markdown("Your AI-powered study buddy for spaced repetition learning!")
    
    # Sidebar for user settings
    with st.sidebar:
        st.header("Settings")
        
        # User ID input
        user_id = st.text_input(
            "User ID", 
            value=st.session_state.user_id,
            help="Enter your unique user identifier"
        )
        st.session_state.user_id = user_id
        
        # Show user stats
        if st.button("📊 View My Stats"):
            show_user_stats(user_id)
        
        st.markdown("---")
        
        # Quick actions
        st.subheader("Quick Actions")
        if st.button("🔄 Refresh Due Cards"):
            st.rerun()
        
        if st.button("🏁 End Current Session"):
            if st.session_state.current_session_id:
                st.session_state.current_session_id = None
                st.session_state.current_card = None
                st.session_state.show_answer = False
                st.success("Session ended!")
                st.rerun()
    
    # Main content area
    col1, col2 = st.columns([2, 1])
    
    with col1:
        # Review session area
        if st.session_state.current_session_id:
            show_review_session()
        else:
            show_session_start()
    
    with col2:
        # Stats and info panel
        show_info_panel()


def show_session_start():
    """Show session start interface"""
    st.header("🎯 Start Review Session")
    
    # Get due cards count
    due_cards_response = call_api(
        "/agent/due",
        params={"user_id": st.session_state.user_id}
    )
    
    if due_cards_response:
        due_count = due_cards_response.get("count", 0)
        
        if due_count == 0:
            st.success("🎉 No cards due for review today!")
            st.info("Check back tomorrow or upload new lectures to get more cards.")
            return
        
        st.info(f"📋 You have {due_count} cards due for review today")
        
        # Session options
        col1, col2 = st.columns(2)
        
        with col1:
            max_cards = st.slider(
                "Maximum cards in session",
                min_value=5,
                max_value=min(due_count, 50),
                value=min(due_count, 20),
                help="Number of cards to review in this session"
            )
        
        with col2:
            st.metric("Cards Available", due_count)
            st.metric("Session Size", max_cards)
        
        # Start session button
        if st.button("🚀 Start Review Session", type="primary", use_container_width=True):
            with st.spinner("Starting review session..."):
                session_response = call_api(
                    "/agent/session/start",
                    method="POST",
                    params={
                        "user_id": st.session_state.user_id,
                        "max_cards": max_cards
                    }
                )
            
            if session_response:
                st.session_state.current_session_id = session_response["session_id"]
                st.success(f"Session started! Session ID: {session_response['session_id']}")
                st.rerun()
    else:
        st.error("Failed to load due cards. Please check your connection.")


def show_review_session():
    """Show active review session"""
    st.header("📖 Review Session")
    
    # Get next card
    if not st.session_state.current_card:
        with st.spinner("Loading next card..."):
            card_response = call_api(
                f"/agent/session/{st.session_state.current_session_id}/next"
            )
        
        if card_response:
            if card_response.get("session_complete"):
                show_session_complete(card_response.get("session_stats", {}))
                return
            
            st.session_state.current_card = card_response.get("next_card")
            st.session_state.show_answer = False
    
    if st.session_state.current_card:
        show_card_review()


def show_card_review():
    """Show card review interface"""
    card = st.session_state.current_card
    
    # Card display
    st.subheader("📝 Current Card")
    
    # Card front
    with st.container():
        st.markdown(f"**Question:** {card['front']}")
        
        if card.get('source_ts'):
            st.caption(f"📅 Source: {card['lecture_title']} at {card['source_ts']}")
    
    # Show answer button
    if not st.session_state.show_answer:
        if st.button("🔄 Show Answer", type="primary", use_container_width=True):
            st.session_state.show_answer = True
            st.rerun()
    else:
        # Card back
        st.markdown("---")
        st.markdown(f"**Answer:** {card['back']}")
        
        # Rating buttons
        st.markdown("### How well did you know this?")
        
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            if st.button("❌ Again", use_container_width=True, type="secondary"):
                rate_card("again")
        
        with col2:
            if st.button("😰 Hard", use_container_width=True, type="secondary"):
                rate_card("hard")
        
        with col3:
            if st.button("✅ Good", use_container_width=True, type="primary"):
                rate_card("good")
        
        with col4:
            if st.button("😎 Easy", use_container_width=True, type="secondary"):
                rate_card("easy")
        
        # Additional options
        st.markdown("---")
        col1, col2 = st.columns(2)
        
        with col1:
            if st.button("🤔 Explain Differently"):
                show_different_explanation(card['card_id'])
        
        with col2:
            if st.button("⏭️ Skip Card"):
                skip_card()


def rate_card(rating: str):
    """Rate the current card"""
    with st.spinner("Processing your rating..."):
        review_response = call_api(
            "/agent/review",
            method="POST",
            params={
                "card_id": st.session_state.current_card['card_id'],
                "rating": rating,
                "session_id": st.session_state.current_session_id
            }
        )
    
    if review_response:
        # Show feedback
        if rating == "again":
            st.warning("Don't worry! This card will be shown again soon.")
        elif rating == "hard":
            st.info("Good effort! The interval will be shorter.")
        elif rating == "good":
            st.success("Well done! The interval will increase.")
        elif rating == "easy":
            st.success("Excellent! The interval will increase significantly.")
        
        # Reset for next card
        st.session_state.current_card = None
        st.session_state.show_answer = False
        
        # Show session progress
        session_stats = review_response.get("session_stats", {})
        progress = session_stats.get("reviews_completed", 0)
        total = session_stats.get("cards_in_session", 0)
        
        if total > 0:
            st.progress(progress / total)
            st.caption(f"Progress: {progress}/{total} cards reviewed")
        
        st.rerun()
    else:
        st.error("Failed to submit rating. Please try again.")


def show_different_explanation(card_id: str):
    """Show different explanation for a card"""
    with st.spinner("Generating new explanation..."):
        explanation_response = call_api(
            "/agent/explain",
            method="POST",
            params={
                "card_id": card_id,
                "style": "simple"
            }
        )
    
    if explanation_response:
        new_explanation = explanation_response.get("explanation", "")
        
        st.markdown("### 🤔 Alternative Explanation")
        st.info(new_explanation)
        
        # Feedback buttons
        col1, col2 = st.columns(2)
        with col1:
            if st.button("👍 This is clearer"):
                st.success("Thanks for the feedback!")
        with col2:
            if st.button("👎 Still unclear"):
                st.info("We'll work on improving explanations!")


def skip_card():
    """Skip the current card"""
    st.info("Card skipped. Moving to next card...")
    st.session_state.current_card = None
    st.session_state.show_answer = False
    st.rerun()


def show_session_complete(session_stats: Dict):
    """Show session completion screen"""
    st.success("🎉 Review Session Complete!")
    
    # Session summary
    st.subheader("📊 Session Summary")
    
    col1, col2, col3 = st.columns(3)
    
    with col1:
        st.metric("Cards Reviewed", session_stats.get("reviews_completed", 0))
    
    with col2:
        duration = session_stats.get("session_duration_minutes", 0)
        st.metric("Duration", f"{duration:.1f} min")
    
    with col3:
        total = session_stats.get("cards_in_session", 0)
        completed = session_stats.get("reviews_completed", 0)
        if total > 0:
            st.metric("Completion", f"{(completed/total)*100:.1f}%")
    
    # Reset session
    st.session_state.current_session_id = None
    st.session_state.current_card = None
    st.session_state.show_answer = False
    
    # Options
    col1, col2 = st.columns(2)
    
    with col1:
        if st.button("🔄 Start New Session", type="primary"):
            st.rerun()
    
    with col2:
        if st.button("📊 View Stats"):
            show_user_stats(st.session_state.user_id)


def show_user_stats(user_id: str):
    """Show user statistics"""
    with st.spinner("Loading your stats..."):
        stats_response = call_api(f"/agent/stats/{user_id}")
    
    if stats_response:
        stats = stats_response.get("stats", {})
        
        st.subheader("📈 Your Learning Statistics")
        
        # Main metrics
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            st.metric("Total Cards", stats.get("total_cards", 0))
        
        with col2:
            st.metric("Due Today", stats.get("due_today", 0))
        
        with col3:
            retention = stats.get("retention_rate", 0) * 100
            st.metric("Retention Rate", f"{retention:.1f}%")
        
        with col4:
            st.metric("Current Streak", stats.get("current_streak", 0))
        
        # Additional stats
        st.markdown("### 📊 Detailed Statistics")
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.metric("Average Interval", f"{stats.get('avg_interval', 0):.1f} days")
            st.metric("Average Ease", f"{stats.get('avg_ease', 0):.2f}")
        
        with col2:
            st.metric("Overdue Cards", stats.get("overdue", 0))
            st.metric("Review Days (30d)", stats.get("review_days_30", 0))
        
        # Hardest topics
        hardest_topics = stats.get("hardest_topics", [])
        if hardest_topics:
            st.markdown("### 🎯 Hardest Topics")
            for topic in hardest_topics:
                st.write(f"• {topic['front']} (Ease: {topic['ease']:.2f})")


def show_info_panel():
    """Show information panel"""
    st.header("ℹ️ How It Works")
    
    st.markdown("""
    ### 🧠 Spaced Repetition
    - Cards are scheduled based on how well you know them
    - Easy cards appear less frequently
    - Hard cards appear more often
    
    ### 📊 Rating System
    - **Again**: Complete blackout - card will be shown again soon
    - **Hard**: Incorrect response - shorter interval
    - **Good**: Correct response - normal interval increase
    - **Easy**: Perfect response - longer interval increase
    
    ### 🎯 Tips for Success
    - Review cards daily for best results
    - Be honest with your ratings
    - Use "Explain Differently" if confused
    - Aim for 80%+ retention rate
    """)
    
    # Quick stats
    if st.session_state.user_id:
        due_cards_response = call_api(
            "/agent/due",
            params={"user_id": st.session_state.user_id}
        )
        
        if due_cards_response:
            due_count = due_cards_response.get("count", 0)
            
            st.markdown("### 📋 Today's Status")
            if due_count > 0:
                st.warning(f"⚠️ {due_count} cards due for review")
            else:
                st.success("✅ All caught up!")


if __name__ == "__main__":
    main()
