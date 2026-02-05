# Chat Interface Response Specification

This document specifies the format and structure of responses from the VeriStack chat API endpoints.

## Overview

The VeriStack API provides three chat endpoints, all of which return streaming responses:

1. **`POST /chat`** - Simple RAG chat (streams response text only)
2. **`POST /chat/stream`** - RAG chat with sources and thinking (streams response, thinking, and sources)
3. **`POST /chat/agentic`** - Agentic RAG with query planning (streams planning, retrieval, decision, thinking, synthesis, and sources)

All endpoints return `text/plain` content with a mix of JSON lines (for structured data) and plain text lines (for response content).

## Response Format

### Content Type
- **Media Type**: `text/plain`
- **Encoding**: UTF-8
- **Streaming**: Server-Sent Events (SSE) compatible

### Line-Based Protocol
Responses are line-delimited. Each line is either:
- **JSON object** (starts with `{`) - Contains structured event data
- **Plain text** - Contains response content chunks

Lines are terminated with `\n` (newline character).

### Markdown and Newline Preservation
- **Response content supports Markdown formatting** - The LLM is instructed to use markdown formatting in responses
- **Newlines are preserved** - Response content may contain newlines (`\n`) for proper markdown rendering (e.g., code blocks, lists, paragraphs)
- **Empty lines are preserved** - Empty lines in response content are important for markdown formatting and are not stripped
- **JSON events are single-line** - JSON events must be on a single line (no newlines within the JSON)
- **Response content spans multiple lines** - Response content can span multiple lines, with each line (including empty lines) being part of the content

## Endpoint Specifications

### 1. `POST /chat` - Simple RAG Chat

**Purpose**: Basic RAG chat without metadata (sources, thinking, etc.)

**Request**:
```json
{
  "message": "What is the main topic of the paper?"
}
```

**Response Format**:
- Streams only response content as plain text lines
- No JSON metadata
- No sources or thinking tokens

**Example Response**:
```
The main topic of the paper is machine learning applications in natural language processing.
It discusses various approaches to...
```

---

### 2. `POST /chat/stream` - RAG Chat with Sources

**Purpose**: RAG chat with source citations and thinking tokens

**Request**:
```json
{
  "message": "What is the main topic of the paper?"
}
```

**Response Format**:
1. **Sources** (JSON, sent first):
   ```json
   {"sources": [{"filename": "paper.pdf", "page_start": 1, "page_end": 2}]}
   ```
2. **Thinking tokens** (JSON, optional):
   ```json
   {"type": "thinking", "content": "The user is asking about..."}
   ```
3. **Response content** (plain text, streamed):
   ```
   The main topic of the paper is...
   ```

**Event Types**:
- `sources` - JSON object with `{"sources": [...]}`
- `thinking` - JSON object with `{"type": "thinking", "content": "..."}`
- `response` - Plain text lines (not JSON)

**Example Response Stream**:
```
{"sources": [{"filename": "paper.pdf", "page_start": 1, "page_end": 2}, {"filename": "paper.pdf", "page_start": 3, "page_end": 4}]}
{"type": "thinking", "content": "I need to analyze the question..."}
The main topic of the paper is machine learning applications.
It covers several key areas including...
```

---

### 3. `POST /chat/agentic` - Agentic RAG Chat

**Purpose**: Advanced RAG with query planning, iterative retrieval, and decision-making

**Request**:
```json
{
  "message": "Compare the methodologies in papers A and B"
}
```

**Response Format**:
The response contains multiple event types in sequence, each as a JSON line:

#### Event Types

##### `planning`
Query planning phase - analyzes the query and determines retrieval strategy.

**Status Update**:
```json
{"type": "planning", "status": "planning_query"}
```

**Planning Result**:
```json
{
  "type": "planning",
  "needs_retrieval": true,
  "retrieval_strategy": "multi_query",
  "sub_queries": ["methodology in paper A", "methodology in paper B"],
  "reasoning": "Need to retrieve information about both papers separately"
}
```

**Fields**:
- `status` (optional): `"planning_query"` - indicates planning is in progress
- `needs_retrieval` (boolean): Whether retrieval is needed
- `retrieval_strategy` (string): Strategy type (`"single"`, `"iterative"`, `"multi_query"`)
- `sub_queries` (array, optional): List of sub-queries for multi-query strategy
- `reasoning` (string, optional): Brief explanation of the planning decision

**Note**: The planning result is sent as a flat JSON object (not nested under a `data` key).

---

##### `retrieval`
Document retrieval phase - fetches relevant chunks.

**Status Update**:
```json
{
  "type": "retrieval",
  "status": "retrieving",
  "query": "methodology in paper A",
  "iteration": 1
}
```

**Retrieval Result**:
```json
{
  "type": "retrieval",
  "chunks": [
    {
      "text": "Paper A uses a supervised learning approach...",
      "page_start": 5,
      "page_end": 7,
      "filename": "paper_a.pdf",
      "score": 0.92
    }
  ],
  "query": "methodology in paper A",
  "iteration": 1
}
```

**Multi-Query Retrieval** (no iteration):
```json
{
  "type": "retrieval",
  "chunks": [...],
  "query": "methodology in paper A"
}
```

**Fields**:
- `status` (optional): `"retrieving"` - indicates retrieval in progress
- `query` (string): The query used for retrieval
- `iteration` (number, optional): Iteration number (1-indexed) - only present for iterative retrieval
- `chunks` (array): Array of retrieved chunk objects
  - `text` (string): Chunk text content
  - `page_start` (number): Starting page number
  - `page_end` (number): Ending page number
  - `filename` (string): Source document filename
  - `score` (number, optional): Relevance score

---

##### `decision`
Decision-making phase - determines next action (synthesize, refine, etc.).

**Status Update**:
```json
{
  "type": "decision",
  "data": {
    "status": "deciding",
    "iteration": 1
  }
}
```

**Decision Result**:
```json
{
  "type": "decision",
  "data": {
    "action": "synthesize"
  }
}
```

**Multi-Query Decision**:
```json
{
  "type": "decision",
  "data": {
    "action": "multi_query",
    "sub_queries": ["query 1", "query 2"]
  }
}
```

**Refine Decision**:
```json
{
  "type": "decision",
  "data": {
    "action": "refine",
    "refined_query": "comparison of methodologies"
  }
}
```

**Direct Answer Decision** (no retrieval needed):
```json
{
  "type": "decision",
  "data": {
    "action": "direct_answer",
    "reasoning": "Question can be answered without retrieval"
  }
}
```

**Refined Query Update**:
```json
{
  "type": "decision",
  "data": {
    "refined_query": "updated query text"
  }
}
```

**Fields**:
- `data` (object): Decision data
  - `status` (optional, string): `"deciding"` - indicates decision is in progress
  - `iteration` (optional, number): Iteration number when deciding
  - `action` (string): Action to take (`"synthesize"`, `"refine"`, `"retrieve"`, `"multi_query"`, `"direct_answer"`)
  - `refined_query` (string, optional): Refined query if action is `"refine"` or standalone update
  - `sub_queries` (array, optional): List of sub-queries for `"multi_query"` action
  - `reasoning` (string, optional): Reasoning for the decision

---

##### `thinking`
Model thinking/reasoning tokens (internal reasoning process).

```json
{
  "type": "thinking",
  "content": "I need to compare the two methodologies..."
}
```

**Fields**:
- `content` (string): The thinking/reasoning text

**Note**: Thinking tokens are streamed incrementally. Multiple `thinking` events may be sent.

---

##### `synthesis`
Final response synthesis phase.

**Status Update**:
```json
{
  "type": "synthesis",
  "status": "synthesizing"
}
```

**Response Content** (streamed as plain text, not JSON):
```
The methodologies in paper A and paper B differ in several key ways...
```

**Note**: 
- When `status` is present in JSON, it's a status update
- Response content is streamed as **plain text lines** (not JSON), not as part of the `synthesis` JSON object
- Multiple plain text lines form the complete response

---

##### `sources`
Source citations for the response.

```json
{
  "sources": [
    {
      "filename": "paper_a.pdf",
      "page_start": 5,
      "page_end": 7
    },
    {
      "filename": "paper_b.pdf",
      "page_start": 3,
      "page_end": 5
    }
  ]
}
```

**Fields**:
- `sources` (array): Array of source objects
  - `filename` (string): Name of the source document
  - `page_start` (number): Starting page number (1-indexed)
  - `page_end` (number): Ending page number (1-indexed)

**Note**: Sources are typically sent at the end of the stream, but may also appear earlier.

---

##### `error`
Error event (sent when an error occurs).

```json
{
  "type": "error",
  "message": "Retrieval error: Collection not found"
}
```

**Fields**:
- `message` (string): Error message

---

## Source Object Specification

All source objects follow this structure:

```typescript
interface Source {
  filename: string;      // Document filename (e.g., "paper.pdf")
  page_start: number;   // Starting page (1-indexed)
  page_end: number;     // Ending page (1-indexed)
}
```

**Example**:
```json
{
  "filename": "research_paper.pdf",
  "page_start": 10,
  "page_end": 12
}
```

## Response Parsing Rules

### JSON Detection
- A line is considered JSON if it **starts with `{`** (after trimming whitespace)
- JSON lines must be valid JSON objects
- If JSON parsing fails, the line is treated as plain text response content
- JSON events are always on a single line (no embedded newlines)

### Plain Text Detection
- Lines that don't start with `{` are treated as plain text response content
- Lines that start with `{` but fail JSON parsing are also treated as plain text
- **Empty lines are preserved** - They are part of the response content (important for markdown)
- Plain text lines are concatenated with their newlines preserved to form the complete response
- The final line of response content may not have a trailing newline (if it's the last chunk)

### Event Type Determination

For **agentic mode** (`/chat/agentic`):
- Check `data.type` field in JSON objects
- Valid types: `"planning"`, `"retrieval"`, `"decision"`, `"thinking"`, `"synthesis"`, `"sources"`, `"error"`

For **stream mode** (`/chat/stream`):
- Check for `"sources"` key (indicates sources event)
- Check for `data.type === "thinking"` (indicates thinking event)
- Otherwise, treat as response content

## Example Complete Response Streams

### Example 1: Simple RAG (`/chat`)
```
The main topic of the paper is machine learning.

It discusses various neural network architectures, including:

- Convolutional Neural Networks (CNNs)
- Recurrent Neural Networks (RNNs)
- Transformer architectures

The paper presents experimental results showing significant improvements...
```

**Note**: The response contains newlines and markdown formatting (bulleted list). All newlines are preserved.

### Example 2: Stream with Sources (`/chat/stream`)
```
{"sources": [{"filename": "paper.pdf", "page_start": 1, "page_end": 2}]}
{"type": "thinking", "content": "The user is asking about the main topic..."}
The main topic of the paper is **machine learning**.

It discusses various neural network architectures:

1. CNNs for image processing
2. RNNs for sequence modeling
3. Transformers for language understanding
```

**Note**: The response contains markdown formatting (bold text, numbered list). Newlines between lines are preserved.

### Example 3: Agentic RAG (`/chat/agentic`)
```
{"type": "planning", "status": "planning_query"}
{"type": "planning", "needs_retrieval": true, "retrieval_strategy": "multi_query", "sub_queries": ["methodology in paper A", "methodology in paper B"], "reasoning": "Need to retrieve information about both papers"}
{"type": "decision", "data": {"action": "multi_query", "sub_queries": ["methodology in paper A", "methodology in paper B"]}}
{"type": "retrieval", "status": "retrieving", "query": "methodology in paper A"}
{"type": "retrieval", "chunks": [...], "query": "methodology in paper A"}
{"type": "retrieval", "status": "retrieving", "query": "methodology in paper B"}
{"type": "retrieval", "chunks": [...], "query": "methodology in paper B"}
{"type": "retrieval", "status": "retrieving", "query": "Compare methodologies", "iteration": 1}
{"type": "retrieval", "chunks": [...], "query": "Compare methodologies", "iteration": 1}
{"type": "decision", "data": {"status": "deciding", "iteration": 1}}
{"type": "decision", "data": {"action": "synthesize"}}
{"type": "synthesis", "status": "synthesizing"}
{"type": "thinking", "content": "I need to compare the methodologies..."}
The methodologies in paper A and paper B differ in several ways:

## Paper A
- Uses a **supervised learning** approach
- Trains on labeled datasets
- Achieves 95% accuracy

## Paper B
- Employs an **unsupervised method**
- Uses clustering techniques
- Focuses on feature extraction

```python
# Example code from the papers
def train_model(data):
    return model.fit(data)
```

{"sources": [{"filename": "paper_a.pdf", "page_start": 5, "page_end": 7}, {"filename": "paper_b.pdf", "page_start": 3, "page_end": 5}]}
```

**Note**: 
- In the example above, `{"type": "retrieval", "chunks": [...]}` shows that chunks data may be included. In practice, the chunks array may be omitted or truncated for brevity in the stream.
- The synthesis content contains markdown formatting (headers, lists, code blocks) with preserved newlines.

## Error Handling

### HTTP Errors
- **400 Bad Request**: Invalid request (e.g., empty message)
- **500 Internal Server Error**: Server-side error (e.g., retrieval failure)

### Stream Errors
Errors in the stream are sent as JSON:
```json
{"type": "error", "message": "Error description"}
```

After an error event, the stream may continue or terminate depending on the error severity.

## Implementation Notes

1. **Buffering**: Clients should buffer incomplete lines until a newline is received
2. **Timeout**: Recommended timeout is 5 minutes (300 seconds) for long queries
3. **Encoding**: All content is UTF-8 encoded
4. **Line Endings**: Lines are terminated with `\n` (LF), not `\r\n` (CRLF)
5. **Empty Lines**: Empty lines in response content should **NOT** be ignored - they are important for markdown formatting (paragraph breaks, list spacing, etc.)
6. **Newline Preservation**: When parsing response content, preserve the newline character that delimited each line (except for the final line if it doesn't have one)
7. **Markdown Rendering**: Response content should be rendered as markdown (not plain text) to properly display formatting, code blocks, lists, etc.
8. **Ordering**: Events generally follow this order:
   - Planning → Retrieval → Decision → Thinking → Synthesis → Sources
   - However, events may interleave (e.g., thinking tokens during synthesis)

## Frontend Integration

The frontend should:
1. Read the stream line-by-line
2. Detect JSON vs plain text
3. Parse JSON events and extract event types
4. Accumulate plain text for response content
5. Handle thinking tokens separately from response content
6. Display sources at the end
7. Show tool calls (planning, retrieval, decision) as they arrive
8. Handle errors gracefully

See `web/src/lib/api/chat.ts` for reference implementation.
