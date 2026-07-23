"""
NVIDIA NIM Provider Wrapper

Handles:
- API communication with NVIDIA NIM
- Exponential backoff + retry logic
- Rate limiting (40 RPM constraint)
- Response validation
- Error handling and logging
"""

import os
import time
import random
import logging
import json
from typing import Any, Optional, Type, TypeVar
from functools import wraps

import requests
from pydantic import BaseModel
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class NIMRateLimitError(Exception):
    """Raised when rate limit (429) is encountered."""
    pass


class NIMAPIError(Exception):
    """Raised when NVIDIA NIM API returns error."""
    pass


class NIMProvider:
    """
    Wrapper for NVIDIA NIM API with exponential backoff and rate limiting.
    
    Constraints:
    - 40 RPM limit (1.5 requests per second)
    - Exponential backoff on 429 errors
    - Max retries per request: 3
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        api_base_url: Optional[str] = None,
        model_name: Optional[str] = None,
        rate_limit_rpm: int = 40,
        initial_backoff: float = 1.5,
        max_backoff: float = 60.0,
        max_retries: int = 3,
    ):
        """
        Initialize NVIDIA NIM provider.
        
        Args:
            api_key: NVIDIA API key (defaults to NVIDIA_API_KEY env var)
            api_base_url: NIM API base URL (defaults to env var)
            model_name: Model name (defaults to env var)
            rate_limit_rpm: Requests per minute limit (default: 40)
            initial_backoff: Initial backoff in seconds (default: 1.5)
            max_backoff: Maximum backoff in seconds (default: 60)
            max_retries: Maximum retry attempts (default: 3)
        """
        self.api_key = api_key or os.getenv("NVIDIA_API_KEY")
        self.api_base_url = api_base_url or os.getenv(
            "NVIDIA_API_BASE_URL",
            "https://integrate.api.nvidia.com/v1"
        )
        self.model_name = model_name or os.getenv(
            "NVIDIA_MODEL_NAME",
            "meta/llama-3.1-70b-instruct"
        )
        
        self.rate_limit_rpm = rate_limit_rpm
        self.initial_backoff = initial_backoff
        self.max_backoff = max_backoff
        self.max_retries = max_retries
        
        # Rate limiting tracking
        self.last_request_time = 0.0
        self.min_interval = 60.0 / rate_limit_rpm  # Minimum interval between requests
        
        if not self.api_key:
            raise ValueError("NVIDIA_API_KEY not set in environment or arguments")
        
        logger.info(f"Initialized NIMProvider with model: {self.model_name}")
    
    def _wait_for_rate_limit(self) -> None:
        """Ensure we respect the rate limit (40 RPM)."""
        elapsed = time.time() - self.last_request_time
        if elapsed < self.min_interval:
            wait_time = self.min_interval - elapsed
            logger.debug(f"Rate limit: waiting {wait_time:.2f}s")
            time.sleep(wait_time)
    
    def _exponential_backoff(self, attempt: int) -> float:
        """
        Calculate exponential backoff with jitter.
        
        Formula: min(max_backoff, initial_backoff * 2^attempt) + random(0, 1)
        
        Args:
            attempt: Retry attempt number (0-indexed)
        
        Returns:
            Backoff time in seconds
        """
        backoff = min(
            self.max_backoff,
            self.initial_backoff * (2 ** attempt)
        )
        jitter = random.uniform(0, 1)
        return backoff + jitter
    
    def _make_request(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.3,
        max_tokens: int = 2048,
    ) -> str:
        """
        Make a single request to NVIDIA NIM API.
        
        Args:
            system_prompt: System prompt for the model
            user_prompt: User message
            temperature: Sampling temperature (0.0-2.0)
            max_tokens: Maximum tokens in response
        
        Returns:
            Model response as string
        
        Raises:
            NIMRateLimitError: On 429 rate limit
            NIMAPIError: On other API errors
        """
        # Respect rate limit
        self._wait_for_rate_limit()
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        
        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "top_p": 0.9,
            "frequency_penalty": 0.0,
            "presence_penalty": 0.0,
        }
        
        try:
            logger.debug(f"Making request to {self.api_base_url}/chat/completions")
            response = requests.post(
                f"{self.api_base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=60,
            )
            
            self.last_request_time = time.time()
            
            # Handle rate limiting (429)
            if response.status_code == 429:
                logger.warning("Rate limited (429) by NVIDIA NIM API")
                raise NIMRateLimitError("Rate limit exceeded (429)")
            
            # Handle other errors
            if not response.ok:
                logger.error(
                    f"NVIDIA NIM API error {response.status_code}: {response.text}"
                )
                raise NIMAPIError(f"API error {response.status_code}: {response.text}")
            
            # Parse response
            response_json = response.json()
            if "choices" not in response_json or len(response_json["choices"]) == 0:
                raise NIMAPIError("Invalid response format from NVIDIA NIM")
            
            content = response_json["choices"][0].get("message", {}).get("content", "")
            logger.debug(f"Received response (length: {len(content)})")
            return content
        
        except requests.Timeout:
            logger.error("Request timeout to NVIDIA NIM API")
            raise NIMAPIError("Request timeout")
        except requests.RequestException as e:
            logger.error(f"Request error: {e}")
            raise NIMAPIError(f"Request error: {e}")
    
    def call(
        self,
        system_prompt: str,
        user_prompt: str,
        response_model: Optional[Type[T]] = None,
        temperature: float = 0.3,
        max_tokens: int = 2048,
    ) -> str | T:
        """
        Call NVIDIA NIM with automatic retry and rate limit handling.
        
        Implements exponential backoff with jitter on rate limits.
        Retries up to max_retries times before failing.
        
        Args:
            system_prompt: System message
            user_prompt: User message
            response_model: Optional Pydantic model to validate response
            temperature: Sampling temperature
            max_tokens: Max tokens in response
        
        Returns:
            Model response (string or parsed Pydantic model)
        
        Raises:
            NIMAPIError: If all retries exhausted
        """
        last_error = None
        
        for attempt in range(self.max_retries):
            try:
                response_text = self._make_request(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
                
                # If no response model, return raw text
                if response_model is None:
                    return response_text
                
                # Parse and validate response as Pydantic model
                try:
                    # Try to extract JSON from response
                    # (model might include explanation before/after JSON)
                    json_start = response_text.find("{")
                    json_end = response_text.rfind("}") + 1
                    
                    if json_start == -1 or json_end == 0:
                        raise ValueError("No JSON found in response")
                    
                    json_str = response_text[json_start:json_end]
                    json_obj = json.loads(json_str)
                    
                    # Validate against Pydantic model
                    parsed = response_model(**json_obj)
                    logger.info(f"Successfully parsed response as {response_model.__name__}")
                    return parsed
                
                except (json.JSONDecodeError, ValueError) as e:
                    logger.error(f"Failed to parse response as JSON: {e}")
                    if attempt == self.max_retries - 1:
                        raise NIMAPIError(f"Invalid JSON in response: {response_text}")
                    # Retry on JSON parse error
                    continue
            
            except NIMRateLimitError as e:
                last_error = e
                backoff_time = self._exponential_backoff(attempt)
                logger.warning(
                    f"Rate limited. Retry {attempt + 1}/{self.max_retries} "
                    f"after {backoff_time:.2f}s"
                )
                time.sleep(backoff_time)
            
            except NIMAPIError as e:
                last_error = e
                if attempt < self.max_retries - 1:
                    logger.error(f"API error (attempt {attempt + 1}): {e}")
                    # Retry with backoff
                    backoff_time = self._exponential_backoff(attempt)
                    time.sleep(backoff_time)
                else:
                    raise
        
        # All retries exhausted
        if last_error:
            raise last_error
        
        raise NIMAPIError("Unknown error after all retries")


# Singleton instance
_provider_instance: Optional[NIMProvider] = None


def get_nim_provider() -> NIMProvider:
    """Get or create singleton NIMProvider instance."""
    global _provider_instance
    if _provider_instance is None:
        _provider_instance = NIMProvider()
    return _provider_instance


def call_nim(
    system_prompt: str,
    user_prompt: str,
    response_model: Optional[Type[T]] = None,
    temperature: float = 0.3,
    max_tokens: int = 2048,
) -> str | T:
    """
    Convenience function to call NIM provider.
    
    Args:
        system_prompt: System message
        user_prompt: User message
        response_model: Optional Pydantic model for response validation
        temperature: Sampling temperature
        max_tokens: Max tokens in response
    
    Returns:
        Model response (string or parsed Pydantic model)
    """
    provider = get_nim_provider()
    return provider.call(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        response_model=response_model,
        temperature=temperature,
        max_tokens=max_tokens,
    )


if __name__ == "__main__":
    # Simple test
    provider = NIMProvider()
    
    response = provider.call(
        system_prompt="You are a helpful assistant.",
        user_prompt="What is 2 + 2?",
    )
    
    print(f"Response: {response}")
