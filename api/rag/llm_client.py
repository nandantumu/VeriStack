"""LLM client for Ollama."""

import os
import httpx
from typing import AsyncGenerator, List, Dict


class OllamaClient:
    """Client for Ollama LLM server."""
    
    def __init__(self, base_url: str = None, model_name: str = None):
        self.base_url = base_url or os.getenv("OLLAMA_URL", "http://localhost:11434")
        self.model_name = model_name or os.getenv("OLLAMA_MODEL", "llama3.2:14b")
    
    async def stream_chat(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str = None
    ) -> AsyncGenerator[str, None]:
        """
        Stream chat completion from Ollama.
        
        Args:
            messages: List of message dicts with "role" and "content"
            system_prompt: Optional system prompt
        
        Yields:
            Chunks of text as they are generated
        """
        # Prepare messages
        full_messages = []
        if system_prompt:
            full_messages.append({"role": "system", "content": system_prompt})
        full_messages.extend(messages)
        
        async with httpx.AsyncClient(timeout=300.0) as client:
            async with client.stream(
                "POST",
                f"{self.base_url}/api/chat",
                json={
                    "model": self.model_name,
                    "messages": full_messages,
                    "stream": True
                }
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line:
                        try:
                            import json
                            data = json.loads(line)
                            if "message" in data and "content" in data["message"]:
                                content = data["message"]["content"]
                                if content:
                                    yield content
                        except json.JSONDecodeError:
                            continue
