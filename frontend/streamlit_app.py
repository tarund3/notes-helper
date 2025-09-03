"""
Streamlit frontend for Lecture Note Synthesizer
"""
import streamlit as st
import requests
import json
import pandas as pd
from pathlib import Path
import time

# Configure page
st.set_page_config(
    page_title="Lecture Note Synthesizer",
    page_icon="🎓",
    layout="wide"
)

# API base URL
API_BASE_URL = "http://localhost:8000"

# Initialize session state
if "lectures" not in st.session_state:
    st.session_state.lectures = []
if "selected_lecture" not in st.session_state:
    st.session_state.selected_lecture = None


def call_api(endpoint, method="GET", data=None, files=None):
    """Helper function to call the API"""
    try:
        url = f"{API_BASE_URL}{endpoint}"
        
        if method == "GET":
            response = requests.get(url)
        elif method == "POST":
            if files:
                response = requests.post(url, files=files, data=data)
            else:
                response = requests.post(url, json=data)
        elif method == "DELETE":
            response = requests.delete(url)
        
        response.raise_for_status()
        return response.json()
    
    except requests.exceptions.RequestException as e:
        st.error(f"API Error: {e}")
        return None


def refresh_lectures():
    """Refresh the lectures list"""
    lectures = call_api("/lectures")
    if lectures:
        st.session_state.lectures = lectures


def main():
    """Main Streamlit app"""
    st.title("🎓 Lecture Note Synthesizer")
    st.markdown("Transform your lecture recordings into structured notes, Q&A, and flashcards!")
    
    # Sidebar for navigation
    st.sidebar.title("Navigation")
    page = st.sidebar.selectbox(
        "Choose a page",
        ["Upload Lecture", "Process Lecture", "Q&A", "View Notes", "Export Flashcards"]
    )
    
    # Refresh lectures button
    if st.sidebar.button("🔄 Refresh Lectures"):
        refresh_lectures()
        st.sidebar.success("Lectures refreshed!")
    
    # Display current lectures
    if st.session_state.lectures:
        st.sidebar.markdown("### Current Lectures")
        for lecture in st.session_state.lectures:
            st.sidebar.markdown(f"**{lecture['title']}**")
            st.sidebar.markdown(f"Status: {lecture['status']}")
            st.sidebar.markdown("---")
    
    # Main content based on selected page
    if page == "Upload Lecture":
        upload_page()
    elif page == "Process Lecture":
        process_page()
    elif page == "Q&A":
        qa_page()
    elif page == "View Notes":
        notes_page()
    elif page == "Export Flashcards":
        export_page()


def upload_page():
    """Upload lecture page"""
    st.header("📤 Upload Lecture")
    
    with st.form("upload_form"):
        st.subheader("Upload Audio File")
        
        # File upload
        uploaded_file = st.file_uploader(
            "Choose an audio file",
            type=['mp3', 'wav', 'm4a', 'flac', 'ogg'],
            help="Supported formats: MP3, WAV, M4A, FLAC, OGG"
        )
        
        # Lecture title
        title = st.text_input(
            "Lecture Title",
            placeholder="Enter a descriptive title for your lecture"
        )
        
        # Submit button
        submitted = st.form_submit_button("Upload Lecture")
        
        if submitted:
            if uploaded_file and title:
                # Upload file
                files = {"file": (uploaded_file.name, uploaded_file, uploaded_file.type)}
                data = {"title": title}
                
                with st.spinner("Uploading lecture..."):
                    result = call_api("/upload", method="POST", files=files, data=data)
                
                if result:
                    st.success(f"✅ Lecture uploaded successfully!")
                    st.info(f"Lecture ID: {result['lecture_id']}")
                    refresh_lectures()
            else:
                st.error("Please provide both a file and a title.")


def process_page():
    """Process lecture page"""
    st.header("⚙️ Process Lecture")
    
    if not st.session_state.lectures:
        st.warning("No lectures available. Please upload a lecture first.")
        return
    
    # Select lecture
    lecture_options = {f"{l['title']} ({l['status']})": l['lecture_id'] 
                      for l in st.session_state.lectures}
    selected_title = st.selectbox("Select a lecture to process", list(lecture_options.keys()))
    lecture_id = lecture_options[selected_title]
    
    st.session_state.selected_lecture = lecture_id
    
    # Get lecture details
    lecture = call_api(f"/lectures/{lecture_id}")
    if not lecture:
        return
    
    st.subheader(f"Processing: {lecture['title']}")
    st.write(f"**Status:** {lecture['status']}")
    st.write(f"**Created:** {lecture['created_at']}")
    
    # Processing steps
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        if st.button("🎤 Transcribe", disabled=lecture['status'] in ['transcribed', 'chunked', 'indexed', 'summarized']):
            with st.spinner("Transcribing audio..."):
                result = call_api(f"/transcribe/{lecture_id}", method="POST")
            if result:
                st.success("✅ Transcription completed!")
                refresh_lectures()
    
    with col2:
        if st.button("📝 Chunk", disabled=lecture['status'] in ['uploaded', 'chunked', 'indexed', 'summarized']):
            with st.spinner("Chunking transcript..."):
                result = call_api(f"/chunk/{lecture_id}", method="POST")
            if result:
                st.success("✅ Chunking completed!")
                refresh_lectures()
    
    with col3:
        if st.button("🔍 Build Index", disabled=lecture['status'] in ['uploaded', 'transcribed', 'indexed', 'summarized']):
            with st.spinner("Building search index..."):
                result = call_api(f"/build_index/{lecture_id}", method="POST")
            if result:
                st.success("✅ Index built!")
                refresh_lectures()
    
    with col4:
        if st.button("📋 Summarize", disabled=lecture['status'] in ['uploaded', 'transcribed', 'chunked', 'summarized']):
            with st.spinner("Generating structured notes..."):
                result = call_api(f"/summarize/{lecture_id}", method="POST")
            if result:
                st.success("✅ Notes generated!")
                refresh_lectures()
    
    # Show processing status
    if lecture['status'] == 'summarized':
        st.success("🎉 Lecture fully processed! You can now use Q&A and view notes.")


def qa_page():
    """Q&A page"""
    st.header("❓ Ask Questions")
    
    if not st.session_state.lectures:
        st.warning("No lectures available. Please upload and process a lecture first.")
        return
    
    # Select lecture
    processed_lectures = [l for l in st.session_state.lectures if l['status'] == 'summarized']
    if not processed_lectures:
        st.warning("No processed lectures available. Please process a lecture first.")
        return
    
    lecture_options = {f"{l['title']}": l['lecture_id'] for l in processed_lectures}
    selected_title = st.selectbox("Select a processed lecture", list(lecture_options.keys()))
    lecture_id = lecture_options[selected_title]
    
    # Question input
    question = st.text_input(
        "Ask a question about the lecture",
        placeholder="e.g., What is machine learning? How does gradient descent work?"
    )
    
    if st.button("Ask Question") and question:
        with st.spinner("Searching for answer..."):
            result = call_api(f"/qa/{lecture_id}?question={question}", method="POST")
        
        if result:
            st.subheader("Answer")
            st.write(result['answer'])
            
            if result['sources']:
                st.subheader("Sources")
                for source in result['sources']:
                    with st.expander(f"Source: {source['chunk_id']} (Score: {source['similarity_score']:.3f})"):
                        st.write(f"**Time:** {source['start_time']:.1f}s - {source['end_time']:.1f}s")
                        st.write(f"**Text:** {source['text_preview']}")


def notes_page():
    """View notes page"""
    st.header("📋 View Structured Notes")
    
    if not st.session_state.lectures:
        st.warning("No lectures available. Please upload and process a lecture first.")
        return
    
    # Select lecture
    processed_lectures = [l for l in st.session_state.lectures if l['status'] == 'summarized']
    if not processed_lectures:
        st.warning("No processed lectures available. Please process a lecture first.")
        return
    
    lecture_options = {f"{l['title']}": l['lecture_id'] for l in processed_lectures}
    selected_title = st.selectbox("Select a processed lecture", list(lecture_options.keys()))
    lecture_id = lecture_options[selected_title]
    
    # Get lecture details
    lecture = call_api(f"/lectures/{lecture_id}")
    if not lecture or not lecture.get('structured_notes'):
        st.warning("No structured notes available for this lecture.")
        return
    
    notes = lecture['structured_notes']
    
    # Display notes
    st.subheader(notes['title'])
    
    # Key terms
    if notes['key_terms']:
        st.subheader("🔑 Key Terms")
        st.write(", ".join(notes['key_terms']))
    
    # Outline
    st.subheader("📖 Outline")
    for section in notes['outline']:
        with st.expander(f"**{section['h2']}**"):
            for bullet in section['bullets']:
                st.write(f"• {bullet}")
            
            if section.get('quotes'):
                st.write("**Key Quotes:**")
                for quote in section['quotes']:
                    st.write(f"*[{quote['ts']}]* {quote['text']}")
    
    # References
    if notes['references']:
        st.subheader("📚 References")
        for ref in notes['references']:
            st.write(f"**{ref['ts']}** - {ref['summary']}")


def export_page():
    """Export flashcards page"""
    st.header("🃏 Export Flashcards")
    
    if not st.session_state.lectures:
        st.warning("No lectures available. Please upload and process a lecture first.")
        return
    
    # Select lecture
    processed_lectures = [l for l in st.session_state.lectures if l['status'] == 'summarized']
    if not processed_lectures:
        st.warning("No processed lectures available. Please process a lecture first.")
        return
    
    lecture_options = {f"{l['title']}": l['lecture_id'] for l in processed_lectures}
    selected_title = st.selectbox("Select a processed lecture", list(lecture_options.keys()))
    lecture_id = lecture_options[selected_title]
    
    st.subheader("Export Options")
    
    col1, col2 = st.columns(2)
    
    with col1:
        if st.button("📥 Download Anki CSV"):
            with st.spinner("Generating flashcards..."):
                # This would download the file in a real implementation
                st.success("✅ Flashcards generated! (Download would start here)")
    
    with col2:
        if st.button("📊 Preview Flashcards"):
            st.info("Flashcard preview would be displayed here")


if __name__ == "__main__":
    main()
