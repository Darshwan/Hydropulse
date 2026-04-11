"""Main entry point for HydroPulse orchestrator.

Recommended run command: uv run python main.py
"""

import sys
import os
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.orchestrator import HydroPulseOrchestrator


def main():
    """Run the HydroPulse orchestrator."""
    try:
        orchestrator = HydroPulseOrchestrator()
        final_state = orchestrator.process_project()
        
        # Export results
        orchestrator.export_results(final_state, output_dir="./output")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
