"""LLM client for Ollama."""

import os
import httpx
from typing import AsyncGenerator, List, Dict, Tuple


class OllamaClient:
    """Client for Ollama LLM server."""
    
    def __init__(self, base_url: str = None, model_name: str = None):
        self.base_url = base_url or os.getenv("OLLAMA_URL", "http://localhost:11434")
        self.model_name = model_name or os.getenv("OLLAMA_MODEL", "llama3.2:14b")
    
    async def stream_chat(
        self,
        messages: List[Dict[str, str]],
        system_prompt: str = None
    ) -> AsyncGenerator[Tuple[str, str], None]:
        """
        Stream chat completion from Ollama with thinking tokens.
        
        Args:
            messages: List of message dicts with "role" and "content"
            system_prompt: Optional system prompt
        
        Yields:
            Tuples of (content_type, content) where content_type is either "thinking" or "response"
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
                    "stream": True,
                    "options": {
                        "num_predict": -1,  # Allow unlimited tokens for thinking
                    }
                }
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line:
                        try:
                            import json
                            data = json.loads(line)
                            
                            # Check for thinking tokens (some models use special fields)
                            # Ollama may expose thinking in different ways depending on the model
                            thinking_content = None
                            response_content = None
                            
                            # Check for explicit thinking field (if model supports it)
                            if "message" in data:
                                message = data["message"]
                                
                                # Some models expose thinking in a separate field
                                if "thinking" in message and message["thinking"]:
                                    thinking_content = message["thinking"]
                                
                                # Check for thinking tokens in content (models use various tags like <think>, <think>, etc.)
                                if "content" in message and message["content"]:
                                    content = message["content"]
                                    
                                    # Check if content contains thinking tags
                                    import re
                                    thinking_patterns = [
                                        r'<think>(.*?)</think>',
                                        r'<thinking>(.*?)</thinking>',
                                        r'<reasoning>(.*?)</reasoning>',
                                        r'<think>(.*?)</think>',
                                    ]
                                    
                                    found_thinking = False
                                    for pattern in thinking_patterns:
                                        matches = re.findall(pattern, content, re.DOTALL | re.IGNORECASE)
                                        if matches:
                                            if not thinking_content:
                                                thinking_content = ""
                                            thinking_content += "\n".join(matches)
                                            # Remove thinking tags from response
                                            content = re.sub(pattern, "", content, flags=re.DOTALL | re.IGNORECASE)
                                            found_thinking = True
                                    
                                    if found_thinking:
                                        response_content = content.strip() if content.strip() else None
                                    else:
                                        response_content = content
                            
                            # Yield thinking if present
                            if thinking_content:
                                yield ("thinking", thinking_content)
                            
                            # Yield response content if present
                            if response_content:
                                yield ("response", response_content)
                                
                        except json.JSONDecodeError:
                            continue
                        except Exception as e:
                            # Continue on other errors but log them
                            import logging
                            logging.warning(f"Error parsing Ollama response: {e}")
                            continue
