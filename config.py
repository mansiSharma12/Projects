"""
Configuration management for Resume Validator.

Loads environment variables and provides centralized config access.
"""

import os
import logging
from pathlib import Path
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from .env file."""
    
    # === NVIDIA NIM Configuration ===
    nvidia_api_key: str = ""
    nvidia_api_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_model_name: str = "meta/llama-3.1-70b-instruct"
    
    # === Rate Limiting ===
    rate_limit_rpm: int = 40
    initial_backoff_seconds: float = 1.5
    max_retries_per_node: int = 3
    max_backoff_seconds: float = 60.0
    
    # === Embedding Model ===
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    
    # === RAG Configuration ===
    vector_store_path: Path = Path("./data/vector_store")
    best_practices_path: Path = Path("./data/best_practices")
    faiss_index_name: str = "resume_validator_index"
    
    # === LLM Inference ===
    llm_temperature: float = 0.3
    llm_max_tokens: int = 2048
    max_refinement_loops: int = 3
    
    # === Logging ===
    log_level: str = "INFO"
    log_file: Path = Path("./logs/resume_validator.log")
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
    
    def __init__(self, **data):
        super().__init__(**data)
        
        # Create necessary directories
        self.vector_store_path.mkdir(parents=True, exist_ok=True)
        self.best_practices_path.mkdir(parents=True, exist_ok=True)
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        
        # Validate critical settings
        if not self.nvidia_api_key:
            raise ValueError(
                "NVIDIA_API_KEY not set. "
                "Please set it in .env or environment variables."
            )


# Global settings instance
_settings: Settings | None = None


def get_settings() -> Settings:
    """Get global settings instance (lazy initialization)."""
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reload_settings() -> None:
    """Reload settings (useful for testing)."""
    global _settings
    _settings = None


# Configure logging based on settings
def setup_logging():
    """Configure logging."""
    settings = get_settings()
    
    log_level = getattr(logging, settings.log_level.upper(), logging.INFO)
    
    # File handler
    file_handler = logging.FileHandler(settings.log_file)
    file_handler.setLevel(log_level)
    file_formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    file_handler.setFormatter(file_formatter)
    
    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(log_level)
    console_formatter = logging.Formatter(
        "%(asctime)s - %(levelname)s - %(message)s"
    )
    console_handler.setFormatter(console_formatter)
    
    # Root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    root_logger.addHandler(file_handler)
    root_logger.addHandler(console_handler)


if __name__ == "__main__":
    settings = get_settings()
    print("Configuration loaded:")
    print(f"  API Base URL: {settings.nvidia_api_base_url}")
    print(f"  Model: {settings.nvidia_model_name}")
    print(f"  Rate Limit: {settings.rate_limit_rpm} RPM")
    print(f"  Vector Store: {settings.vector_store_path}")
    print(f"  Best Practices: {settings.best_practices_path}")
    print(f"  Log Level: {settings.log_level}")
