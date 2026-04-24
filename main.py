"""Main entry point for HydroPulse orchestrator.

Recommended run command: uv run python main.py
"""

import sys
import os
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.asyncio_compat import ensure_windows_proactor_event_loop
from src.orchestrator import HydroPulseOrchestrator
from src.env_loader import load_env_file


ensure_windows_proactor_event_loop()


def main():
    """Run the HydroPulse orchestrator."""
    try:
        # Load secrets from .env (not .env.example) for local runtime.
        load_env_file(Path(__file__).parent / ".env")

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
