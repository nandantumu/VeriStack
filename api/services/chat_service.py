"""Chat service for RAG-based chat operations."""

import json
import logging
from typing import List, Dict, AsyncGenerator, Tuple
from rag.retriever import RAGRetriever
from rag.llm_client import OllamaClient
from constants import RAG_SYSTEM_PROMPT, DEFAULT_TOP_K, DEFAULT_RERANK_TOP_N

logger = logging.getLogger(__name__)


class ChatService:
    """Service for chat operations with RAG."""

    def __init__(self, retriever: RAGRetriever, llm_client: OllamaClient):
        self.retriever = retriever
        self.llm_client = llm_client

    def _build_context_from_chunks(self, chunks: List[Dict]) -> Tuple[str, List[Dict]]:
        """Build context string and sources list from retrieved chunks."""
        context_parts = []
        sources = []

        for chunk in chunks:
            page_info = f"pages {chunk['page_start']}-{chunk['page_end']}"
            context_parts.append(
                f"[From {chunk['filename']}, {page_info}]: {chunk['text']}"
            )
            sources.append(
                {
                    "filename": chunk["filename"],
                    "page_start": chunk["page_start"],
                    "page_end": chunk["page_end"],
                }
            )

        context = (
            "\n\n".join(context_parts)
            if context_parts
            else "No relevant documents found."
        )
        return context, sources

    @staticmethod
    def _build_user_message(query: str, context: str) -> str:
        """Build user message with context."""
        return f"""Context from documents:
{context}

User question: {query}

Please provide a helpful answer based on the context above."""

    async def retrieve_context(
        self,
        query: str,
        top_k: int = DEFAULT_TOP_K,
        rerank_top_n: int = DEFAULT_RERANK_TOP_N,
    ) -> Tuple[str, List[Dict]]:
        """Retrieve context for a query."""
        retrieved_chunks = await self.retriever.retrieve(
            query, top_k=top_k, rerank_top_n=rerank_top_n
        )
        return self._build_context_from_chunks(retrieved_chunks)

    async def stream_simple_chat(
        self,
        query: str,
        top_k: int = DEFAULT_TOP_K,
        rerank_top_n: int = DEFAULT_RERANK_TOP_N,
    ) -> AsyncGenerator[str, None]:
        """Stream a simple chat response without sources."""
        context, _ = await self.retrieve_context(query, top_k, rerank_top_n)
        user_message = self._build_user_message(query, context)

        async for content_type, content in self.llm_client.stream_chat(
            messages=[{"role": "user", "content": user_message}],
            system_prompt=RAG_SYSTEM_PROMPT,
        ):
            # For simple chat, only yield response content
            if content_type == "response":
                yield content

    async def stream_chat_with_sources(
        self,
        query: str,
        top_k: int = DEFAULT_TOP_K,
        rerank_top_n: int = DEFAULT_RERANK_TOP_N,
        conversation_history: List[Dict] = None,
    ) -> AsyncGenerator[str, None]:
        """Stream a chat response with sources and thinking."""

        context, sources = await self.retrieve_context(query, top_k, rerank_top_n)

        # Build user message with conversation history if provided
        if conversation_history:
            # Take last 3 exchanges for context
            recent_history = conversation_history[
                -6:
            ]  # Last 3 user + 3 assistant messages
            history_text = "\n".join(
                [
                    f"{msg.get('role', 'user')}: {msg.get('content', '')}"
                    for msg in recent_history
                ]
            )
            user_message = f"""Recent conversation:
{history_text}

Context from documents:
{context}

User question: {query}

Please provide a helpful answer based on the context above and conversation history."""
        else:
            user_message = self._build_user_message(query, context)

        # Send sources as JSON first (unified format with type field)
        sources_json = json.dumps({"type": "sources", "sources": sources}) + "\n"
        yield sources_json

        # Stream the response and thinking
        async for content_type, content in self.llm_client.stream_chat(
            messages=[{"role": "user", "content": user_message}],
            system_prompt=RAG_SYSTEM_PROMPT,
        ):
            if content_type == "thinking":
                thinking_json = (
                    json.dumps({"type": "thinking", "content": content}) + "\n"
                )
                yield thinking_json
            elif content_type == "response":
                yield content
