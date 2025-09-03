#!/bin/bash

# Lecture Note Synthesizer Demo Runner
# This script runs the complete demo pipeline

echo "🎓 Lecture Note Synthesizer Demo"
echo "================================"

# Check if Python is available
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 is required but not installed."
    exit 1
fi

# Check if pip is available
if ! command -v pip3 &> /dev/null; then
    echo "❌ pip3 is required but not installed."
    exit 1
fi

echo "📦 Installing dependencies..."
pip3 install -r requirements.txt

echo ""
echo "🚀 Running demo pipeline..."
python scripts/simple_demo.py

echo ""
echo "✅ Demo completed! Check the 'demo_output' directory for results."
echo ""
echo "To start the full application:"
echo "1. Backend: cd backend && python3 app.py"
echo "2. Frontend: cd frontend && streamlit run streamlit_app.py"
