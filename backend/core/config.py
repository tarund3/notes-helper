"""
Configuration management for Lecture Note Synthesizer
"""
import os
import yaml
from pathlib import Path
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)


class Config:
    """Configuration manager for the application"""
    
    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize configuration
        
        Args:
            config_path: Path to config file. If None, looks for config.yaml in project root
        """
        if config_path is None:
            # Look for config.yaml in project root
            project_root = Path(__file__).parent.parent.parent
            config_path = project_root / "config.yaml"
        
        self.config_path = Path(config_path)
        self._config = self._load_config()
    
    def _load_config(self) -> Dict[str, Any]:
        """Load configuration from YAML file"""
        if not self.config_path.exists():
            logger.warning(f"Config file not found at {self.config_path}, using defaults")
            return self._get_default_config()
        
        try:
            with open(self.config_path, 'r') as f:
                config = yaml.safe_load(f)
            
            # Expand environment variables
            config = self._expand_env_vars(config)
            return config
        
        except Exception as e:
            logger.error(f"Failed to load config from {self.config_path}: {e}")
            return self._get_default_config()
    
    def _expand_env_vars(self, obj: Any) -> Any:
        """Recursively expand environment variables in config"""
        if isinstance(obj, dict):
            return {k: self._expand_env_vars(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [self._expand_env_vars(item) for item in obj]
        elif isinstance(obj, str) and obj.startswith("${") and obj.endswith("}"):
            env_var = obj[2:-1]
            return os.getenv(env_var, obj)
        else:
            return obj
    
    def _get_default_config(self) -> Dict[str, Any]:
        """Get default configuration"""
        return {
            "models": {
                "whisper": {
                    "size": "small",
                    "compute_type": "int8",
                    "device": "auto"
                },
                "embedding": {
                    "name": "all-MiniLM-L6-v2",
                    "normalize": True,
                    "batch_size": 32
                },
                "faiss": {
                    "index_type": "flat",
                    "nlist": 100
                }
            },
            "text_processing": {
                "chunking": {
                    "max_tokens": 1500,
                    "overlap_tokens": 200,
                    "min_chunk_tokens": 100,
                    "strategy": "token_based"
                },
                "rag": {
                    "retrieval_k": 5,
                    "max_context_length": 4000
                }
            },
            "storage": {
                "upload_dir": "backend/data/raw",
                "processed_dir": "backend/data/processed",
                "index_dir": "backend/data/index",
                "cleanup_after_days": 30,
                "max_file_size_mb": 500
            },
            "api": {
                "host": "0.0.0.0",
                "port": 8000,
                "debug": False,
                "cors_origins": ["*"]
            },
            "frontend": {
                "port": 8501,
                "theme": "light"
            },
            "llm": {
                "mock": True
            },
            "processing": {
                "max_chunks_per_batch": 10,
                "flashcards": {
                    "max_cards": 20,
                    "min_cards": 10
                },
                "notes": {
                    "max_sections": 10,
                    "min_sections": 2
                }
            },
            "logging": {
                "level": "INFO",
                "format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
                "file": "logs/lecture_notes.log"
            },
            "development": {
                "debug": False,
                "skip_embeddings": False,
                "skip_indexing": False,
                "use_fast_models": False
            }
        }
    
    def get(self, key: str, default: Any = None) -> Any:
        """
        Get configuration value using dot notation
        
        Args:
            key: Configuration key (e.g., 'models.whisper.size')
            default: Default value if key not found
            
        Returns:
            Configuration value
        """
        keys = key.split('.')
        value = self._config
        
        try:
            for k in keys:
                value = value[k]
            return value
        except (KeyError, TypeError):
            return default
    
    def get_whisper_config(self) -> Dict[str, Any]:
        """Get Whisper model configuration"""
        return self.get("models.whisper", {})
    
    def get_embedding_config(self) -> Dict[str, Any]:
        """Get embedding model configuration"""
        return self.get("models.embedding", {})
    
    def get_faiss_config(self) -> Dict[str, Any]:
        """Get FAISS configuration"""
        return self.get("models.faiss", {})
    
    def get_chunking_config(self) -> Dict[str, Any]:
        """Get chunking configuration"""
        return self.get("text_processing.chunking", {})
    
    def get_rag_config(self) -> Dict[str, Any]:
        """Get RAG configuration"""
        return self.get("text_processing.rag", {})
    
    def get_storage_config(self) -> Dict[str, Any]:
        """Get storage configuration"""
        return self.get("storage", {})
    
    def get_api_config(self) -> Dict[str, Any]:
        """Get API configuration"""
        return self.get("api", {})
    
    def get_llm_config(self) -> Dict[str, Any]:
        """Get LLM configuration"""
        return self.get("llm", {})
    
    def get_processing_config(self) -> Dict[str, Any]:
        """Get processing configuration"""
        return self.get("processing", {})
    
    def get_development_config(self) -> Dict[str, Any]:
        """Get development configuration"""
        return self.get("development", {})
    
    def is_development(self) -> bool:
        """Check if running in development mode"""
        return self.get("development.debug", False)
    
    def is_mock_llm(self) -> bool:
        """Check if using mock LLM"""
        return self.get("llm.mock", True)
    
    def get_upload_dir(self) -> Path:
        """Get upload directory path"""
        upload_dir = self.get("storage.upload_dir", "backend/data/raw")
        return Path(upload_dir)
    
    def get_processed_dir(self) -> Path:
        """Get processed directory path"""
        processed_dir = self.get("storage.processed_dir", "backend/data/processed")
        return Path(processed_dir)
    
    def get_index_dir(self) -> Path:
        """Get index directory path"""
        index_dir = self.get("storage.index_dir", "backend/data/index")
        return Path(index_dir)
    
    def reload(self):
        """Reload configuration from file"""
        self._config = self._load_config()
        logger.info("Configuration reloaded")
    
    def save(self, config_path: Optional[str] = None):
        """Save current configuration to file"""
        if config_path is None:
            config_path = self.config_path
        
        config_path = Path(config_path)
        config_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(config_path, 'w') as f:
            yaml.dump(self._config, f, default_flow_style=False, indent=2)
        
        logger.info(f"Configuration saved to {config_path}")


# Global configuration instance
_config_instance: Optional[Config] = None


def get_config(config_path: Optional[str] = None) -> Config:
    """
    Get global configuration instance
    
    Args:
        config_path: Path to config file
        
    Returns:
        Config instance
    """
    global _config_instance
    
    if _config_instance is None:
        _config_instance = Config(config_path)
    
    return _config_instance


def reload_config():
    """Reload global configuration"""
    global _config_instance
    
    if _config_instance is not None:
        _config_instance.reload()
