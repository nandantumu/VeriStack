---
name: Chat Interface Implementation
overview: Implement a fully functional chat interface with streaming responses, thinking display, source citations, and agentic RAG mode support, following the Streamlit prototype functionality.
todos: []
---

# Chat Interface Implementation Plan

## Overview

Transform the current chat page shell into a fully functional chat interface that supports:

- Streaming chat responses from the API
- Model thinking display (collapsible)
- Source citations with document/page references
- Agentic RAG mode with status updates
- Chat history management
- Error handling

## Architecture

```mermaid
flowchart TD
    A[User Input] --> B[Chat API Client]
    B --> C{Agentic Mode?}
    C -->|Yes| D["/chat/agentic"]
    C -->|No| E["/chat/stream"]
    D --> F[Stream Parser]
    E --> F
    F --> G[Event Handler]
    G --> H[Update UI State]
    H --> I[Display Response]
    H --> J[Display Thinking]
    H --> K[Display Sources]
    H --> L[Display Agentic Status]
```

## Implementation Steps

### 1. Create Chat API Client (`web/src/lib/api/chat.ts`)

Create a new API client module that handles:

- **`chatStream(query: string, agentic: boolean)`**: Main function to initiate chat
  - Takes query string and agentic mode flag
  - Returns an async generator that yields event tuples `(type, content)`
  - Handles both `/chat/stream` and `/chat/agentic` endpoints
  - Parses streaming responses (JSON events vs plain text)
  - Handles errors and network issues

Event types to handle:

- `"response"` - Streaming text content
- `"thinking"` - Model thinking process
- `"sources"` - Source citations
- `"planning"` - Agentic planning events
- `"retrieval"` - Agentic retrieval events
- `"decision"` - Agentic decision events
- `"synthesis_status"` - Agentic synthesis status
- `"error"` - Error messages

### 2. Update Chat Page State (`web/src/routes/chat/+page.svelte`)

Replace sample data with real state management:

**State Variables:**

- `messages: ChatMessage[]` - Array of chat messages with metadata
- `currentResponse: string` - Current streaming response text
- `currentThinking: string` - Current thinking text
- `currentSources: Source[]` - Current sources array
- `isStreaming: boolean` - Whether a response is being streamed
- `agenticStatus: string | null` - Current agentic RAG status message
- `error: string | null` - Error message if any

**ChatMessage Interface:**

```typescript
interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
  thinking?: string;
  sources?: Source[];
  timestamp?: Date;
}
```

**Source Interface:**

```typescript
interface Source {
  filename: string;
  page_start: number;
  page_end: number;
}
```

### 3. Implement Streaming Response Handler

Create `handleStreamResponse()` function:

- Calls `chatStream()` from API client
- Iterates through streamed events
- Updates UI state in real-time as events arrive
- Handles different event types appropriately
- Accumulates response text, thinking text, and sources
- Shows agentic status updates when in agentic mode
- Handles errors gracefully

### 4. Enhance ChatMessage Component (`web/src/lib/components/ChatMessage.svelte`)

Extend the component to support:

- **Thinking display**: Collapsible expander showing model thinking
- **Sources display**: List of source citations with document names and page ranges
- **Streaming indicator**: Show cursor/typing indicator while streaming
- **Markdown rendering**: Proper markdown support for response content

Props to add:

- `thinking?: string`
- `sources?: Source[]`
- `isStreaming?: boolean`

### 5. Create Agentic Status Component (Optional)

Create a new component or inline display for agentic RAG status:

- Shows current agentic operation (planning, retrieving, synthesizing)
- Updates in real-time as events arrive
- Displays query refinement information
- Shows iteration numbers for multi-step retrieval

### 6. Update Chat Input Handler

Modify the send button handler:

- Validate input (non-empty)
- Add user message to history immediately
- Clear input field
- Call streaming handler
- Disable input while streaming
- Show loading state

### 7. Add Chat History Persistence (Optional Enhancement)

Consider adding:

- LocalStorage persistence for chat history
- Session-based history (clears on refresh)
- Clear chat history button

### 8. Error Handling

Implement comprehensive error handling:

- Network errors
- API errors
- Streaming errors
- Display user-friendly error messages
- Allow retry on error

## File Changes

### New Files

- `web/src/lib/api/chat.ts` - Chat API client with streaming support

### Modified Files

- `web/src/routes/chat/+page.svelte` - Main chat page implementation
- `web/src/lib/components/ChatMessage.svelte` - Enhanced message component

## Key Implementation Details

### Streaming Response Parsing

The API returns:

- JSON lines for events: `{"type": "thinking", "content": "..."}`
- Plain text lines for response content
- Need to detect JSON vs plain text and parse accordingly

### Agentic Mode Differences

- Regular mode: Simple streaming with thinking and sources
- Agentic mode: Additional events for planning, retrieval, decision, synthesis
- Status updates should be shown prominently in agentic mode

### UI/UX Considerations

- Auto-scroll to bottom when new messages arrive
- Smooth streaming animation (typing cursor)
- Collapsible sections for thinking and sources
- Responsive design for mobile
- Keyboard shortcuts (Enter to send, Shift+Enter for new line)

## Testing Considerations

- Test with empty query
- Test with network errors
- Test streaming interruption
- Test both regular and agentic modes
- Test with documents that have sources and without
- Test thinking display when available and when not