"""Agentic RAG implementation with query planning and iterative retrieval."""

import json
import logging
import re
from typing import List, Dict, Optional, AsyncGenerator, Tuple
from rag.retriever import RAGRetriever
from rag.llm_client import OllamaClient

logger = logging.getLogger(__name__)


class AgenticRAGAgent:
    """
    Agentic RAG agent that can plan queries, perform iterative retrieval,
    and synthesize answers from multiple retrieval steps.
    """
    
    def __init__(
        self,
        retriever: RAGRetriever,
        llm_client: OllamaClient,
        max_iterations: int = 3,
        max_retrieval_per_step: int = 5
    ):
        self.retriever = retriever
        self.llm_client = llm_client
        self.max_iterations = max_iterations
        self.max_retrieval_per_step = max_retrieval_per_step
        
    async def _plan_query(self, query: str, conversation_history: List[Dict] = None) -> Dict:
        """
        Use LLM to plan the query - decompose if needed, determine retrieval strategy.
        
        Returns:
            Dict with "needs_retrieval", "sub_queries", "reasoning"
        """
        history_context = ""
        if conversation_history:
            recent_history = conversation_history[-3:]  # Last 3 exchanges
            history_context = "\n".join([
                f"{msg.get('role', 'user')}: {msg.get('content', '')}"
                for msg in recent_history
            ])
        
        # Build history section separately to avoid backslash in f-string expression
        history_section = ""
        if history_context:
            history_section = f"Recent conversation:\n{history_context}\n"
        
        planning_prompt = f"""You are a query planning agent. Analyze the user's question and determine:
1. Does this question require retrieving information from documents? (Some questions might be conversational or don't need retrieval)
2. If yes, should the query be decomposed into sub-queries? (Complex questions might need multiple retrieval steps)
3. What are the key information needs?

User question: {query}

{history_section}Respond in JSON format:
{{
    "needs_retrieval": true/false,
    "reasoning": "brief explanation",
    "sub_queries": ["query1", "query2", ...] or null if single query is sufficient,
    "retrieval_strategy": "single" or "iterative" or "multi_query"
}}

If needs_retrieval is false, you can answer directly without retrieval."""
        
        messages = [{"role": "user", "content": planning_prompt}]
        
        # Get planning response
        full_response = ""
        async for content_type, content in self.llm_client.stream_chat(
            messages=messages,
            system_prompt="You are a query planning assistant. Always respond with valid JSON only."
        ):
            if content_type == "response":
                full_response += content
        
        # Parse JSON response
        try:
            # Extract JSON from response (handle markdown code blocks)
            json_match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', full_response, re.DOTALL)
            if json_match:
                plan = json.loads(json_match.group())
            else:
                plan = json.loads(full_response.strip())
        except json.JSONDecodeError:
            # Fallback: assume retrieval is needed
            plan = {
                "needs_retrieval": True,
                "reasoning": "Could not parse planning response, defaulting to retrieval",
                "sub_queries": None,
                "retrieval_strategy": "single"
            }
        
        return plan
    
    async def _decide_next_action(
        self,
        query: str,
        retrieved_contexts: List[Dict],
        iteration: int,
        conversation_history: List[Dict] = None
    ) -> Dict:
        """
        Decide the next action: retrieve more, refine query, or synthesize answer.
        
        Returns:
            Dict with "action" (retrieve|synthesize|refine), "reasoning", "refined_query" (if refine)
        """
        if iteration >= self.max_iterations:
            return {
                "action": "synthesize",
                "reasoning": "Maximum iterations reached"
            }
        
        # Build context summary
        context_summary = ""
        if retrieved_contexts:
            context_summary = f"\nRetrieved {len(retrieved_contexts)} document chunks so far."
            context_summary += "\nSample information found:"
            for i, ctx in enumerate(retrieved_contexts[:2], 1):
                context_summary += f"\n{i}. {ctx.get('text', '')[:200]}..."
        
        decision_prompt = f"""You are an agentic RAG agent deciding the next action.

Original query: {query}
Current iteration: {iteration}/{self.max_iterations}
{context_summary}

Decide the next action:
1. "retrieve" - Need to retrieve more information (query is complex or current info insufficient)
2. "refine" - Need to refine the query based on what was found (with a refined_query field)
3. "synthesize" - Have enough information to answer

Respond in JSON format:
{{
    "action": "retrieve" | "refine" | "synthesize",
    "reasoning": "explanation",
    "refined_query": "new query" (only if action is "refine")
}}"""
        
        messages = [{"role": "user", "content": decision_prompt}]
        
        full_response = ""
        async for content_type, content in self.llm_client.stream_chat(
            messages=messages,
            system_prompt="You are a decision-making agent. Always respond with valid JSON only."
        ):
            if content_type == "response":
                full_response += content
        
        try:
            json_match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', full_response, re.DOTALL)
            if json_match:
                decision = json.loads(json_match.group())
            else:
                decision = json.loads(full_response.strip())
        except json.JSONDecodeError:
            # Default to synthesize if we have context, otherwise retrieve
            decision = {
                "action": "synthesize" if retrieved_contexts else "retrieve",
                "reasoning": "Could not parse decision, using default"
            }
        
        return decision
    
    async def _synthesize_answer(
        self,
        query: str,
        all_retrieved_contexts: List[Dict],
        conversation_history: List[Dict] = None
    ) -> str:
        """
        Synthesize final answer from all retrieved contexts.
        """
        # Build context from all retrieved chunks
        context_parts = []
        seen_chunks = set()  # Deduplicate
        
        for ctx in all_retrieved_contexts:
            chunk_key = (ctx.get('filename'), ctx.get('page_start'), ctx.get('page_end'))
            if chunk_key not in seen_chunks:
                seen_chunks.add(chunk_key)
                page_info = f"pages {ctx.get('page_start', 0)}-{ctx.get('page_end', 0)}"
                context_parts.append(
                    f"[From {ctx.get('filename', 'unknown')}, {page_info}]:\n{ctx.get('text', '')}"
                )
        
        context = "\n\n".join(context_parts) if context_parts else "No relevant documents found."
        
        history_context = ""
        if conversation_history:
            recent_history = conversation_history[-3:]
            history_context = "\n".join([
                f"{msg.get('role', 'user')}: {msg.get('content', '')}"
                for msg in recent_history
            ])
        
        # Build history section separately to avoid backslash in f-string expression
        history_section = ""
        if history_context:
            history_section = f"Recent conversation:\n{history_context}\n\n"
        
        synthesis_prompt = f"""You are a helpful assistant that answers questions based on retrieved document context.

{history_section}Context from documents:
{context}

User question: {query}

Provide a comprehensive answer based on the context above. If information is not in the context, say so clearly.
When referencing information, mention which document and pages it came from."""
        
        messages = [{"role": "user", "content": synthesis_prompt}]
        
        full_response = ""
        async for content_type, content in self.llm_client.stream_chat(
            messages=messages,
            system_prompt="You are a helpful assistant that answers questions based on document context. Please use markdown formatting for the answer."
        ):
            if content_type == "response":
                full_response += content
        
        return full_response
    
    async def process_query(
        self,
        query: str,
        conversation_history: List[Dict] = None
    ) -> AsyncGenerator[Tuple[str, Dict], None]:
        """
        Process a query using agentic RAG with iterative retrieval.
        
        Yields:
            Tuples of (event_type, data) where event_type can be:
            - "planning": Query planning result
            - "retrieval": Retrieved chunks
            - "decision": Next action decision
            - "synthesis": Final answer
            - "thinking": LLM thinking process
        """
        # Step 1: Plan the query
        yield ("planning", {"status": "planning_query"})
        plan = await self._plan_query(query, conversation_history)
        yield ("planning", plan)
        
        if not plan.get("needs_retrieval", True):
            # No retrieval needed, answer directly
            yield ("decision", {"action": "direct_answer", "reasoning": plan.get("reasoning", "")})
            messages = [{"role": "user", "content": query}]
            answer = ""
            async for content_type, content in self.llm_client.stream_chat(
                messages=messages,
                system_prompt="You are a helpful assistant."
            ):
                if content_type == "thinking":
                    yield ("thinking", content)
                elif content_type == "response":
                    answer += content
                    yield ("synthesis", content)
            # Yield empty sources since no retrieval was performed
            yield ("sources", {"sources": []})
            return
        
        # Step 2: Determine retrieval strategy
        sub_queries = plan.get("sub_queries")
        strategy = plan.get("retrieval_strategy", "single")
        
        all_retrieved_contexts = []
        current_query = query
        
        # Handle multi-query decomposition
        if strategy == "multi_query" and sub_queries:
            yield ("decision", {"action": "multi_query", "sub_queries": sub_queries})
            for sub_query in sub_queries:
                yield ("retrieval", {"status": "retrieving", "query": sub_query})
                chunks = await self.retriever.retrieve(
                    sub_query,
                    top_k=20,
                    rerank_top_n=self.max_retrieval_per_step
                )
                all_retrieved_contexts.extend(chunks)
                yield ("retrieval", {"chunks": chunks, "query": sub_query})
        
        # Iterative retrieval loop
        iteration = 0
        while iteration < self.max_iterations:
            iteration += 1
            
            # Retrieve for current query
            yield ("retrieval", {"status": "retrieving", "query": current_query, "iteration": iteration})
            chunks = await self.retriever.retrieve(
                current_query,
                top_k=20,
                rerank_top_n=self.max_retrieval_per_step
            )
            all_retrieved_contexts.extend(chunks)
            yield ("retrieval", {"chunks": chunks, "query": current_query, "iteration": iteration})
            
            # Decide next action
            yield ("decision", {"status": "deciding", "iteration": iteration})
            decision = await self._decide_next_action(
                query,
                all_retrieved_contexts,
                iteration,
                conversation_history
            )
            yield ("decision", decision)
            
            action = decision.get("action", "synthesize")
            
            if action == "synthesize":
                break
            elif action == "refine":
                current_query = decision.get("refined_query", current_query)
                yield ("decision", {"refined_query": current_query})
            elif action == "retrieve":
                # Continue with same query or try a variation
                continue
        
        # Step 3: Synthesize final answer
        yield ("synthesis", {"status": "synthesizing"})
        
        # Stream the synthesis
        context_parts = []
        seen_chunks = set()
        sources = []
        
        logger.info(f"Starting deduplication: {len(all_retrieved_contexts)} total chunks retrieved")
        logger.debug(f"All retrieved contexts: {[{'filename': ctx.get('filename'), 'page_start': ctx.get('page_start'), 'page_end': ctx.get('page_end')} for ctx in all_retrieved_contexts[:10]]}")
        
        duplicate_count = 0
        processed_count = 0
        
        for idx, ctx in enumerate(all_retrieved_contexts):
            filename = ctx.get('filename', 'unknown')
            page_start = ctx.get('page_start', 0)
            page_end = ctx.get('page_end', 0)
            chunk_key = (filename, page_start, page_end)
            
            # Log the chunk being processed
            logger.debug(
                f"Processing chunk {idx + 1}/{len(all_retrieved_contexts)}: "
                f"filename='{filename}', page_start={page_start}, page_end={page_end}, "
                f"chunk_key={chunk_key}"
            )
            
            # Check for None values that might cause issues
            if filename is None:
                logger.warning(f"Chunk {idx} has None filename, using 'unknown'")
                filename = 'unknown'
            if page_start is None:
                logger.warning(f"Chunk {idx} has None page_start, using 0")
                page_start = 0
            if page_end is None:
                logger.warning(f"Chunk {idx} has None page_end, using 0")
                page_end = 0
            
            # Rebuild chunk_key with validated values
            chunk_key = (filename, page_start, page_end)
            
            if chunk_key not in seen_chunks:
                seen_chunks.add(chunk_key)
                processed_count += 1
                page_info = f"pages {page_start}-{page_end}"
                context_parts.append(
                    f"[From {filename}, {page_info}]:\n{ctx.get('text', '')}"
                )
                sources.append({
                    "filename": filename,
                    "page_start": page_start,
                    "page_end": page_end
                })
                logger.debug(
                    f"Added unique chunk {processed_count}: {chunk_key} "
                    f"(text_length={len(ctx.get('text', ''))})"
                )
            else:
                duplicate_count += 1
                logger.debug(
                    f"Duplicate chunk detected (duplicate #{duplicate_count}): {chunk_key} "
                    f"- skipping"
                )
        
        logger.info(
            f"Deduplication complete: {processed_count} unique chunks, "
            f"{duplicate_count} duplicates removed, "
            f"{len(all_retrieved_contexts)} total processed"
        )
        logger.debug(f"Final sources list: {sources}")
        logger.debug(f"Seen chunks set size: {len(seen_chunks)}")
        logger.debug(f"Sources list size: {len(sources)}")
        
        # Verify consistency
        if len(seen_chunks) != len(sources):
            logger.error(
                f"INCONSISTENCY DETECTED: seen_chunks size ({len(seen_chunks)}) != "
                f"sources size ({len(sources)})"
            )
        
        context = "\n\n".join(context_parts) if context_parts else "No relevant documents found."
        
        logger.info(f"Context built: {len(context_parts)} unique context parts, total length: {len(context)}")
        
        history_context = ""
        if conversation_history:
            recent_history = conversation_history[-3:]
            history_context = "\n".join([
                f"{msg.get('role', 'user')}: {msg.get('content', '')}"
                for msg in recent_history
            ])
        
        # Build history section separately to avoid backslash in f-string expression
        history_section = ""
        if history_context:
            history_section = f"Recent conversation:\n{history_context}\n\n"
        
        synthesis_prompt = f"""You are a helpful assistant that answers questions based on retrieved document context.

{history_section}Context from documents:
{context}

User question: {query}

Provide a comprehensive answer based on the context above. If information is not in the context, say so clearly.
When referencing information, mention which document and pages it came from."""
        
        messages = [{"role": "user", "content": synthesis_prompt}]
        
        async for content_type, content in self.llm_client.stream_chat(
            messages=messages,
            system_prompt="You are a helpful assistant that answers questions based on document context. Please use markdown formatting for the answer."
        ):
            if content_type == "thinking":
                yield ("thinking", content)
            elif content_type == "response":
                yield ("synthesis", content)
        
        # Yield sources at the end
        yield ("sources", {"sources": sources})