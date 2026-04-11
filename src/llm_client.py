"""
Groq/Llama3 LLM Client for HydroPulse Agents.
Provides fast, free inference via Groq API.
"""

import json
import os
from typing import Any, Optional
from groq import Groq


class GroqLLMClient:
    """Wrapper for Groq API with Llama3 model."""
    
    def __init__(self, api_key: Optional[str] = None, model: str = "llama-3.1-70b-versatile"):
        """
        Initialize Groq client.
        
        Args:
            api_key: Groq API key (defaults to GROQ_API_KEY env var)
            model: Model to use (default: llama-3.1-70b-versatile)
        """
        self.api_key = api_key or os.getenv("GROQ_API_KEY")
        if not self.api_key:
            raise ValueError("GROQ_API_KEY environment variable not set")
        
        self.client = Groq(api_key=self.api_key)
        self.model = model
    
    def invoke(
        self,
        system_prompt: str,
        user_message: str,
        temperature: float = 0.7,
        max_tokens: int = 2000,
        response_format: Optional[dict] = None,
    ) -> str:
        """
        Send a message to Llama3 and get response.
        
        Args:
            system_prompt: System role/context for the agent
            user_message: User query/input
            temperature: Sampling temperature (0-2)
            max_tokens: Maximum response length
            response_format: Optional response format (e.g., {"type": "json_object"})
        
        Returns:
            LLM response as string
        """
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ]
        
        kwargs = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        
        if response_format:
            kwargs["response_format"] = response_format
        
        response = self.client.chat.completions.create(**kwargs)
        return response.choices[0].message.content
    
    def invoke_json(
        self,
        system_prompt: str,
        user_message: str,
        temperature: float = 0.3,
        max_tokens: int = 2000,
    ) -> dict:
        """
        Invoke LLM with JSON response format.
        
        Args:
            system_prompt: System role/context
            user_message: User query
            temperature: Sampling temperature
            max_tokens: Maximum response length
        
        Returns:
            Parsed JSON response
        """
        response = self.invoke(
            system_prompt=system_prompt,
            user_message=user_message,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
        )
        
        try:
            return json.loads(response)
        except json.JSONDecodeError:
            # If JSON parsing fails, try to extract JSON from the response
            import re
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
            raise ValueError(f"Failed to parse JSON response: {response}")


if __name__ == "__main__":
    # Test the client
    client = GroqLLMClient()
    
    response = client.invoke(
        system_prompt="You are a helpful assistant.",
        user_message="What is hydropower?",
    )
    print("Response:", response)
