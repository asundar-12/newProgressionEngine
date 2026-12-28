import sys
import os

# Ensure the backend/app package is importable when pytest runs from backend/
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
