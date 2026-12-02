import sys
from pathlib import Path

# The AI service's stand-in model server, so the pipeline can run without a real model.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ai-service"))
