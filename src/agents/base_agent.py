"""
Base Agent Class for HydroPulse.
Provides common functionality for all agents.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from src.llm_client import GroqLLMClient


class BaseAgent(ABC):
    """Abstract base class for all agents."""
    
    def __init__(self, name: str, llm_client: Optional[GroqLLMClient] = None):
        """
        Initialize agent.
        
        Args:
            name: Agent name (e.g., "scout", "auditor", "skeptic", "gp")
            llm_client: GroqLLMClient instance (creates if None)
        """
        self.name = name
        self.llm_client = llm_client or GroqLLMClient()
    
    @abstractmethod
    def system_prompt(self) -> str:
        """
        Return system prompt for this agent.
        Defines role, constraints, and output format.
        """
        pass
    
    @abstractmethod
    def run(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Run the agent on input state.
        
        Args:
            state: Agent state dict containing inputs
        
        Returns:
            Updated state dict with agent outputs
        """
        pass
    
    def _call_llm(self, user_message: str, use_json: bool = False):
        """
        Call LLM with this agent's system prompt.
        
        Args:
            user_message: User message to send
            use_json: If True, request JSON response format
        
        Returns:
            LLM response (str or dict if use_json=True)
        """
        if use_json:
            return self.llm_client.invoke_json(
                system_prompt=self.system_prompt(),
                user_message=user_message,
            )
        else:
            return self.llm_client.invoke(
                system_prompt=self.system_prompt(),
                user_message=user_message,
            )
