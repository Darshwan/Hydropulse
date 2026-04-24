"""
Configuration management for HydroPulse.
Loads settings from environment variables.
"""

import os
from pathlib import Path

from src.env_loader import load_env_file

# Load .env file
load_env_file(Path(__file__).resolve().parent / ".env")


class Config:
    """Application configuration."""
    
    # LLM Configuration
    GROQ_API_KEY = os.getenv("GROQ_API_KEY")
    LLM_MODEL = os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")
    LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", 0.7))
    LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", 2000))
    
    # Search APIs (optional)
    TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")
    SERPER_API_KEY = os.getenv("SERPER_API_KEY")
    
    # Output
    OUTPUT_DIR = os.getenv("OUTPUT_DIR", "./output")
    
    # Logging
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    
    # Database (for future)
    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./hydropulse.db")
    
    @classmethod
    def validate(cls):
        """Validate required configuration."""
        if not cls.GROQ_API_KEY:
            raise ValueError("GROQ_API_KEY environment variable must be set")
        
        # Create output directory if it doesn't exist
        os.makedirs(cls.OUTPUT_DIR, exist_ok=True)


if __name__ == "__main__":
    Config.validate()
    print("✅ Configuration valid")
    print(f"   LLM Model: {Config.LLM_MODEL}")
    print(f"   Output Dir: {Config.OUTPUT_DIR}")
    print(f"   Log Level: {Config.LOG_LEVEL}")
