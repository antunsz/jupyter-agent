"""
Configuration management for Jupyter Agent 2
Handles multiple AI providers and API key management
"""
import os
from typing import Dict, List, Optional
from dataclasses import dataclass
from enum import Enum
import litellm
from litellm import get_valid_models

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

class AIProvider(Enum):
    """Supported AI providers"""
    OPENAI = "openai"
    AZURE_OPENAI = "azure"
    ANTHROPIC = "anthropic"
    HUGGINGFACE = "huggingface"
    COHERE = "cohere"
    GOOGLE = "google"
    OLLAMA = "ollama"

@dataclass
class ProviderConfig:
    """Configuration for an AI provider"""
    name: str
    display_name: str
    api_key_env: str
    base_url_env: Optional[str] = None
    models: List[str] = None
    requires_api_key: bool = True
    
    def __post_init__(self):
        if self.models is None:
            self.models = []

# Provider configurations
PROVIDER_CONFIGS = {
    AIProvider.OPENAI: ProviderConfig(
        name="openai",
        display_name="OpenAI",
        api_key_env="OPENAI_API_KEY",
        models=[
            "gpt-4o",
            "gpt-4o-mini",
            "gpt-4-turbo",
            "gpt-3.5-turbo",
            "o1-preview",
            "o1-mini"
        ]
    ),
    AIProvider.AZURE_OPENAI: ProviderConfig(
        name="azure",
        display_name="Azure OpenAI",
        api_key_env="AZURE_OPENAI_API_KEY",
        base_url_env="AZURE_OPENAI_ENDPOINT",
        models=[
            "azure/gpt-4o",
            "azure/gpt-4-turbo",
            "azure/gpt-35-turbo"
        ]
    ),
    AIProvider.ANTHROPIC: ProviderConfig(
        name="anthropic",
        display_name="Anthropic",
        api_key_env="ANTHROPIC_API_KEY",
        models=[
            "claude-3-5-sonnet-20241022",
            "claude-3-5-haiku-20241022",
            "claude-3-opus-20240229"
        ]
    ),
    AIProvider.HUGGINGFACE: ProviderConfig(
        name="huggingface",
        display_name="Hugging Face",
        api_key_env="HF_TOKEN",
        models=[
            "Qwen/Qwen3-Coder-480B-A35B-Instruct:cerebras",
            "meta-llama/Llama-3.1-70B-Instruct",
            "microsoft/DialoGPT-medium"
        ]
    ),
    AIProvider.COHERE: ProviderConfig(
        name="cohere",
        display_name="Cohere",
        api_key_env="COHERE_API_KEY",
        models=[
            "command-r-plus",
            "command-r",
            "command"
        ]
    ),
    AIProvider.GOOGLE: ProviderConfig(
        name="google",
        display_name="Google AI",
        api_key_env="GOOGLE_API_KEY",
        models=[
            "gemini-1.5-pro",
            "gemini-1.5-flash",
            "gemini-pro"
        ]
    ),
    AIProvider.OLLAMA: ProviderConfig(
        name="ollama",
        display_name="Ollama (Local)",
        api_key_env="",
        base_url_env="OLLAMA_BASE_URL",
        requires_api_key=False,
        models=[
            "llama3.2",
            "codellama",
            "mistral",
            "qwen2.5-coder"
        ]
    )
}

class ConfigManager:
    """Manages configuration for AI providers and API keys"""
    
    def __init__(self):
        self.current_provider: Optional[AIProvider] = None
        self.current_model: Optional[str] = None
        self.api_keys: Dict[AIProvider, str] = {}
        self.base_urls: Dict[AIProvider, str] = {}
        
        # Load API keys from environment variables
        self._load_env_variables()
        
        # Set default provider and model if specified in environment
        default_provider = os.getenv("DEFAULT_PROVIDER")
        default_model = os.getenv("DEFAULT_MODEL")
        
        if default_provider:
            try:
                provider = AIProvider(default_provider.lower())
                self.set_current_provider(provider, default_model or "gpt-4o-mini")
            except ValueError:
                pass  # Invalid provider in env, ignore
    
    def _load_env_variables(self):
        """Load API keys and base URLs from environment variables"""
        env_mappings = {
            AIProvider.OPENAI: {
                "api_key": "OPENAI_API_KEY",
                "base_url": None
            },
            AIProvider.ANTHROPIC: {
                "api_key": "ANTHROPIC_API_KEY", 
                "base_url": None
            },
            AIProvider.GOOGLE: {
                "api_key": "GOOGLE_API_KEY",
                "base_url": None
            },
            AIProvider.AZURE_OPENAI: {
                "api_key": "AZURE_API_KEY",
                "base_url": "AZURE_API_BASE"
            },
            AIProvider.COHERE: {
                "api_key": "COHERE_API_KEY",
                "base_url": None
            },
            AIProvider.HUGGINGFACE: {
                "api_key": "HF_TOKEN",
                "base_url": None
            },
            AIProvider.OLLAMA: {
                "api_key": "",
                "base_url": "OLLAMA_BASE_URL"
            }
        }
        
        for provider, env_vars in env_mappings.items():
            # Load API key
            api_key = os.getenv(env_vars["api_key"])
            if api_key:
                self.api_keys[provider] = api_key
            
            # Load base URL if applicable
            if env_vars["base_url"]:
                base_url = os.getenv(env_vars["base_url"])
                if base_url:
                    self.base_urls[provider] = base_url
    
    def _load_from_env(self):
        """Load configuration from environment variables"""
        for provider, config in PROVIDER_CONFIGS.items():
            # Load API key
            if config.api_key_env:
                api_key = os.environ.get(config.api_key_env)
                if api_key:
                    self.api_keys[provider] = api_key
            
            # Load base URL if applicable
            if config.base_url_env:
                base_url = os.environ.get(config.base_url_env)
                if base_url:
                    self.base_urls[provider] = base_url
    
    def get_available_providers(self) -> List[AIProvider]:
        """Get list of providers that have valid configuration"""
        available = []
        for provider, config in PROVIDER_CONFIGS.items():
            if not config.requires_api_key:
                available.append(provider)
            elif provider in self.api_keys:
                available.append(provider)
        return available
    
    def get_provider_models(self, provider: AIProvider) -> List[str]:
        """Get available models for a provider"""
        if provider in PROVIDER_CONFIGS:
            return PROVIDER_CONFIGS[provider].models
        return []
    
    def set_api_key(self, provider: AIProvider, api_key: str):
        """Set API key for a provider"""
        self.api_keys[provider] = api_key
    
    def set_base_url(self, provider: AIProvider, base_url: str):
        """Set base URL for a provider"""
        self.base_urls[provider] = base_url
    
    def get_api_key(self, provider: AIProvider) -> Optional[str]:
        """Get API key for a provider"""
        return self.api_keys.get(provider)
    
    def get_base_url(self, provider: AIProvider) -> Optional[str]:
        """Get base URL for a provider"""
        return self.base_urls.get(provider)
    
    def set_current_provider(self, provider: AIProvider, model: str):
        """Set the current provider and model"""
        if provider not in self.get_available_providers():
            raise ValueError(f"Provider {provider.value} is not available (missing API key)")
        
        if model not in self.get_provider_models(provider):
            raise ValueError(f"Model {model} is not available for provider {provider.value}")
        
        self.current_provider = provider
        self.current_model = model
    
    def get_litellm_config(self) -> Dict:
        """Get configuration for LiteLLM"""
        config = PROVIDER_CONFIGS[self.current_provider]
        
        litellm_config = {
            "model": self.current_model,
            "api_key": self.get_api_key(self.current_provider)
        }
        
        # Add base URL if needed
        base_url = self.get_base_url(self.current_provider)
        if base_url:
            litellm_config["base_url"] = base_url
        
        # Add provider-specific configurations
        if self.current_provider == AIProvider.AZURE_OPENAI:
            litellm_config["api_version"] = os.environ.get("AZURE_OPENAI_API_VERSION", "2024-02-15-preview")
        
        return litellm_config
    
    def get_provider_display_name(self, provider: AIProvider) -> str:
        """Get display name for a provider"""
        return PROVIDER_CONFIGS[provider].display_name
    
    def is_provider_configured(self, provider: AIProvider) -> bool:
        """Check if a provider is properly configured"""
        config = PROVIDER_CONFIGS[provider]
        if not config.requires_api_key:
            return True
        return provider in self.api_keys
    
    def get_dynamic_models(self, provider: AIProvider) -> List[str]:
        """Get models dynamically from litellm for a specific provider"""
        try:
            config = PROVIDER_CONFIGS[provider]
            provider_name = config.name
            
            # Get valid models for the provider
            if provider == AIProvider.OLLAMA:
                # Ollama might need special handling as it's local
                return config.models  # Fall back to static list for now
            
            # Use litellm to get valid models
            valid_models = get_valid_models(
                check_provider_endpoint=True, 
                custom_llm_provider=provider_name
            )
            
            if valid_models and len(valid_models) > 0:
                return valid_models
            else:
                # Fall back to static configuration if no models found
                return config.models
                
        except Exception as e:
            print(f"Error fetching models for {provider.value}: {e}")
            # Fall back to static configuration on error
            return PROVIDER_CONFIGS[provider].models
    
    def get_all_models_for_provider(self, provider: AIProvider) -> List[str]:
        """Get all available models for a provider (combines static and dynamic)"""
        static_models = self.get_provider_models(provider)
        
        # Try to get dynamic models if provider is configured
        if self.is_provider_configured(provider):
            try:
                dynamic_models = self.get_dynamic_models(provider)
                # Combine and deduplicate models
                all_models = list(set(static_models + dynamic_models))
                # Sort to maintain consistent order
                return sorted(all_models)
            except Exception:
                # Fall back to static models on any error
                pass
        
        return static_models

# Global configuration instance
config_manager = ConfigManager()