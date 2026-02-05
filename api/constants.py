"""Constants used throughout the API."""

# System prompts
RAG_SYSTEM_PROMPT = """You are a helpful assistant that answers questions based on the provided document context.
Use the information from the documents to answer the user's question. If the information is not in the provided context, say so.
When referencing information, mention which document and pages it came from. Please use markdown formatting for the answer."""

# Default retrieval parameters
DEFAULT_TOP_K = 20
DEFAULT_RERANK_TOP_N = 5

# Health check timeouts
HEALTH_CHECK_TIMEOUT = 5.0
EMBED_DIMENSION_PROBE_TIMEOUT = 15.0
