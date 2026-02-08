"""Agentic RAG implementation with query planning and iterative retrieval."""

import json
import logging
import re
from typing import List, Dict, Optional, AsyncGenerator, Tuple
from rag.retriever import RAGRetriever
from rag.llm_client import OllamaClient

logger = logging.getLogger(__name__)

DEFAULT_MAX_ITERATIONS = 12
DEFAULT_MAX_RETRIEVAL_PER_STEP = 5
HISTORY_TURNS = 3
RETRIEVAL_TOP_K = 20
SYNTHESIS_CONTEXT_FALLBACK = "No relevant documents found."

PLANNER_SYSTEM_PROMPT = (
    "System Prompt: Planner. Decompose the question into atomic subgoals. "
    "Do NOT answer. Respond with valid JSON only."
)
EVIDENCE_EVALUATOR_SYSTEM_PROMPT = (
    "System Prompt: Evidence Evaluator. Judge sufficiency of evidence. "
    "Return Yes/No plus justification in valid JSON only."
)
RETRIEVAL_QUERY_SYSTEM_PROMPT = (
    "System Prompt: Retrieval Query Generator. Produce a short, focused search query. "
    "No explanation. Output only the query string."
)
ANSWER_SYNTHESIZER_SYSTEM_PROMPT = (
    "System Prompt: Answer Synthesizer. Use ONLY provided evidence, cite sources, "
    "and say if evidence is insufficient. Use markdown."
)

PLANNER_PROMPT_TEMPLATE = """Decompose the user question into atomic subgoals that can be individually satisfied.
Return JSON only. No prose outside JSON.

Format:
{{
  "subgoals": ["subgoal 1", "subgoal 2", "..."]
}}

User question: {query}

{history_section}"""

EVIDENCE_EVALUATOR_PROMPT_TEMPLATE = """Evaluate whether the evidence is sufficient to satisfy the current subgoal.
Return JSON only:
{{
    "sufficient": true/false,
    "justification": "brief explanation"
}}

User question: {query}
Current subgoal: {subgoal}

Evidence:
{evidence}"""

RETRIEVAL_QUERY_PROMPT_TEMPLATE = """Generate a short, focused search query to retrieve evidence for the subgoal.
Return only the query string.

User question: {query}
Current subgoal: {subgoal}
Existing evidence summary: {evidence_summary}"""

ANSWER_SYNTHESIZER_PROMPT_TEMPLATE = """Use ONLY the provided evidence to answer the user's question.
If evidence is insufficient, say so explicitly.
When referencing information, cite sources by filename and page range.

User question: {query}
Subgoals: {subgoals}

Evidence:
{context}"""


class AgenticRAGAgent:
    """
    Agentic RAG agent that can plan queries, perform iterative retrieval,
    and synthesize answers from multiple retrieval steps.
    """

    def __init__(
        self,
        retriever: RAGRetriever,
        llm_client: OllamaClient,
        max_iterations: int = DEFAULT_MAX_ITERATIONS,
        max_retrieval_per_step: int = DEFAULT_MAX_RETRIEVAL_PER_STEP,
    ):
        self.retriever = retriever
        self.llm_client = llm_client
        self.max_iterations = max_iterations
        self.max_retrieval_per_step = max_retrieval_per_step

    @staticmethod
    def _build_history_section(conversation_history: Optional[List[Dict]]) -> str:
        if not conversation_history:
            return ""
        recent_history = conversation_history[-HISTORY_TURNS:]
        history_context = "\n".join(
            [
                f"{msg.get('role', 'user')}: {msg.get('content', '')}"
                for msg in recent_history
            ]
        )
        if not history_context:
            return ""
        return f"Recent conversation:\n{history_context}\n\n"

    @staticmethod
    def _extract_json(full_response: str, fallback: Dict) -> Dict:
        try:
            json_match = re.search(
                r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", full_response, re.DOTALL
            )
            if json_match:
                return json.loads(json_match.group())
            return json.loads(full_response.strip())
        except json.JSONDecodeError:
            return fallback

    @staticmethod
    def _summarize_evidence(all_retrieved_contexts: List[Dict], limit: int = 3) -> str:
        if not all_retrieved_contexts:
            return "No evidence retrieved yet."
        lines = []
        for idx, ctx in enumerate(all_retrieved_contexts[:limit], 1):
            text = ctx.get("text", "")
            lines.append(f"{idx}. {text[:200]}...")
        return "\n".join(lines)

    def _build_context_and_sources(
        self, all_retrieved_contexts: List[Dict]
    ) -> Tuple[str, List[Dict]]:
        context_parts = []
        seen_chunks = set()
        sources = []

        logger.info(
            f"Starting deduplication: {len(all_retrieved_contexts)} total chunks retrieved"
        )
        logger.debug(
            "All retrieved contexts: "
            f"{[{'filename': ctx.get('filename'), 'page_start': ctx.get('page_start'), 'page_end': ctx.get('page_end')} for ctx in all_retrieved_contexts[:10]]}"
        )

        duplicate_count = 0
        processed_count = 0

        for idx, ctx in enumerate(all_retrieved_contexts):
            filename = ctx.get("filename", "unknown")
            page_start = ctx.get("page_start", 0)
            page_end = ctx.get("page_end", 0)
            chunk_key = (filename, page_start, page_end)

            logger.debug(
                f"Processing chunk {idx + 1}/{len(all_retrieved_contexts)}: "
                f"filename='{filename}', page_start={page_start}, page_end={page_end}, "
                f"chunk_key={chunk_key}"
            )

            if filename is None:
                logger.warning(f"Chunk {idx} has None filename, using 'unknown'")
                filename = "unknown"
            if page_start is None:
                logger.warning(f"Chunk {idx} has None page_start, using 0")
                page_start = 0
            if page_end is None:
                logger.warning(f"Chunk {idx} has None page_end, using 0")
                page_end = 0

            chunk_key = (filename, page_start, page_end)

            if chunk_key not in seen_chunks:
                seen_chunks.add(chunk_key)
                processed_count += 1
                page_info = f"pages {page_start}-{page_end}"
                context_parts.append(
                    f"[From {filename}, {page_info}]:\n{ctx.get('text', '')}"
                )
                sources.append(
                    {
                        "filename": filename,
                        "page_start": page_start,
                        "page_end": page_end,
                    }
                )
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

        if len(seen_chunks) != len(sources):
            logger.error(
                f"INCONSISTENCY DETECTED: seen_chunks size ({len(seen_chunks)}) != "
                f"sources size ({len(sources)})"
            )

        context = (
            "\n\n".join(context_parts) if context_parts else SYNTHESIS_CONTEXT_FALLBACK
        )
        logger.info(
            f"Context built: {len(context_parts)} unique context parts, total length: {len(context)}"
        )
        return context, sources

    async def _plan_subgoals(
        self, query: str, conversation_history: List[Dict] = None
    ) -> List[str]:
        history_section = self._build_history_section(conversation_history)
        planning_prompt = PLANNER_PROMPT_TEMPLATE.format(
            query=query, history_section=history_section
        )
        messages = [{"role": "user", "content": planning_prompt}]

        full_response = ""
        async for content_type, content in self.llm_client.stream_chat(
            messages=messages, system_prompt=PLANNER_SYSTEM_PROMPT
        ):
            if content_type == "response":
                full_response += content

        plan = self._extract_json(full_response, {"subgoals": []})
        subgoals = plan.get("subgoals") or []
        if not isinstance(subgoals, list):
            subgoals = []
        subgoals = [str(item).strip() for item in subgoals if str(item).strip()]
        return subgoals or [query]

    async def _evaluate_evidence(
        self, query: str, subgoal: str, all_retrieved_contexts: List[Dict]
    ) -> Dict:
        evidence = self._summarize_evidence(all_retrieved_contexts, limit=4)
        evaluator_prompt = EVIDENCE_EVALUATOR_PROMPT_TEMPLATE.format(
            query=query, subgoal=subgoal, evidence=evidence
        )
        messages = [{"role": "user", "content": evaluator_prompt}]

        full_response = ""
        async for content_type, content in self.llm_client.stream_chat(
            messages=messages, system_prompt=EVIDENCE_EVALUATOR_SYSTEM_PROMPT
        ):
            if content_type == "response":
                full_response += content

        return self._extract_json(
            full_response,
            {
                "sufficient": False,
                "justification": "Could not parse evidence evaluation.",
            },
        )

    async def _generate_retrieval_query(
        self, query: str, subgoal: str, all_retrieved_contexts: List[Dict]
    ) -> str:
        evidence_summary = self._summarize_evidence(all_retrieved_contexts, limit=3)
        retrieval_prompt = RETRIEVAL_QUERY_PROMPT_TEMPLATE.format(
            query=query, subgoal=subgoal, evidence_summary=evidence_summary
        )
        messages = [{"role": "user", "content": retrieval_prompt}]

        full_response = ""
        async for content_type, content in self.llm_client.stream_chat(
            messages=messages, system_prompt=RETRIEVAL_QUERY_SYSTEM_PROMPT
        ):
            if content_type == "response":
                full_response += content

        return full_response.strip() or subgoal

    async def process_query(
        self, query: str, conversation_history: List[Dict] = None
    ) -> AsyncGenerator[Tuple[str, Dict], None]:
        """
        Process a query using agentic RAG with subgoal planning and evidence checks.

        Yields:
            Tuples of (event_type, data) where event_type can be:
            - "planning": Query planning result
            - "retrieval": Retrieved chunks
            - "decision": Next action decision / evidence evaluation
            - "synthesis": Final answer
            - "thinking": LLM thinking process
        """
        # Step 1: Plan / decompose question into subgoals
        yield ("planning", {"status": "planning_subgoals"})
        subgoals = await self._plan_subgoals(query, conversation_history)
        yield ("planning", {"subgoals": subgoals})

        all_retrieved_contexts: List[Dict] = []
        current_index = 0
        iteration = 0

        while current_index < len(subgoals):
            if iteration >= self.max_iterations:
                yield (
                    "decision",
                    {
                        "action": "stop",
                        "reasoning": "Maximum iterations reached; proceeding to synthesis.",
                        "iteration": iteration,
                    },
                )
                break

            subgoal = subgoals[current_index]
            yield (
                "decision",
                {
                    "status": "evaluating_evidence",
                    "subgoal": subgoal,
                    "index": current_index,
                },
            )
            evaluation = await self._evaluate_evidence(
                query, subgoal, all_retrieved_contexts
            )
            yield ("decision", {"evidence_evaluation": evaluation, "subgoal": subgoal})

            if evaluation.get("sufficient") is True:
                current_index += 1
                yield (
                    "decision",
                    {"action": "advance_subgoal", "next_index": current_index},
                )
                continue

            iteration += 1
            retrieval_query = await self._generate_retrieval_query(
                query, subgoal, all_retrieved_contexts
            )
            yield (
                "decision",
                {
                    "action": "retrieve",
                    "subgoal": subgoal,
                    "query": retrieval_query,
                    "iteration": iteration,
                },
            )

            yield (
                "retrieval",
                {
                    "status": "retrieving",
                    "query": retrieval_query,
                    "subgoal": subgoal,
                    "iteration": iteration,
                },
            )
            chunks = await self.retriever.retrieve(
                retrieval_query,
                top_k=RETRIEVAL_TOP_K,
                rerank_top_n=self.max_retrieval_per_step,
            )
            all_retrieved_contexts.extend(chunks)
            yield (
                "retrieval",
                {
                    "chunks": chunks,
                    "query": retrieval_query,
                    "subgoal": subgoal,
                    "iteration": iteration,
                },
            )

        # Step 2: Final answer synthesis
        yield ("synthesis", {"status": "synthesizing"})

        context, sources = self._build_context_and_sources(all_retrieved_contexts)
        synthesis_prompt = ANSWER_SYNTHESIZER_PROMPT_TEMPLATE.format(
            query=query, subgoals=", ".join(subgoals), context=context
        )
        messages = [{"role": "user", "content": synthesis_prompt}]

        async for content_type, content in self.llm_client.stream_chat(
            messages=messages, system_prompt=ANSWER_SYNTHESIZER_SYSTEM_PROMPT
        ):
            if content_type == "thinking":
                yield ("thinking", content)
            elif content_type == "response":
                yield ("synthesis", content)

        # Yield sources at the end
        yield ("sources", {"sources": sources})
