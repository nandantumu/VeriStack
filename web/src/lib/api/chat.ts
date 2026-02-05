// API client for chat functionality

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export interface Source {
	filename: string;
	page_start: number;
	page_end: number;
}

export type ChatEventType =
	| 'response'
	| 'thinking'
	| 'sources'
	| 'planning'
	| 'retrieval'
	| 'decision'
	| 'synthesis_status'
	| 'error';

export type ChatEvent = [ChatEventType, string | object];

export interface ConversationMessage {
	role: 'user' | 'assistant';
	content: string;
}

/**
 * Stream chat response from the API
 * @param query - User's query message
 * @param agentic - Whether to use agentic RAG mode
 * @param conversationHistory - Previous conversation messages for context
 * @returns Async generator yielding event tuples (type, content)
 */
export async function* chatStream(
	query: string,
	agentic: boolean = false,
	conversationHistory?: ConversationMessage[]
): AsyncGenerator<ChatEvent, void, unknown> {
	if (!query.trim()) {
		yield ['error', 'Query cannot be empty'];
		return;
	}

	const endpoint = agentic ? `${API_URL}/chat/agentic` : `${API_URL}/chat/stream`;

	try {
		const response = await fetch(endpoint, {
			method: 'POST',
			headers: {
				'Content-Type': 'application/json'
			},
			body: JSON.stringify({
				message: query,
				conversation_history: conversationHistory
			}),
			signal: AbortSignal.timeout(300000) // 5 minute timeout
		});

		if (!response.ok) {
			const errorText = await response.text();
			yield ['error', `API error: ${response.statusText} - ${errorText}`];
			return;
		}

		if (!response.body) {
			yield ['error', 'No response body received'];
			return;
		}

		const reader = response.body.getReader();
		const decoder = new TextDecoder();
		let buffer = '';
		let sources: any = null;

		/**
		 * Try to parse a line as JSON event.
		 * Returns the parsed event data if successful, null otherwise.
		 */
		function tryParseJsonEvent(line: string): any | null {
			const trimmed = line.trim();
			if (!trimmed.startsWith('{')) {
				return null;
			}

			try {
				const data = JSON.parse(trimmed);
				return data;
			} catch (e) {
				return null;
			}
		}

		/**
		 * Process a parsed JSON event and yield the appropriate event type.
		 */
		function* processJsonEvent(data: any): Generator<ChatEvent, void, unknown> {
			if (agentic) {
				const eventType = data.type;
				if (eventType === 'sources') {
					sources = data;
					yield ['sources', data];
				} else if (eventType === 'planning') {
					yield ['planning', data];
				} else if (eventType === 'retrieval') {
					yield ['retrieval', data];
				} else if (eventType === 'decision') {
					yield ['decision', data];
				} else if (eventType === 'thinking') {
					yield ['thinking', data.content || ''];
				} else if (eventType === 'synthesis') {
					if ('status' in data) {
						yield ['synthesis_status', data.status];
					} else {
						// Synthesis content should be plain text, not JSON
						yield ['response', data];
					}
				}
			} else {
				// Regular RAG mode (unified format: also supports type field)
				if (data.type === 'sources' || 'sources' in data) {
					sources = data;
					yield ['sources', data];
				} else if (data.type === 'thinking') {
					yield ['thinking', data.content || ''];
				}
			}
		}

		try {
			while (true) {
				const { done, value } = await reader.read();

				if (done) {
					// Process any remaining buffer
					if (buffer) {
						const jsonEvent = tryParseJsonEvent(buffer);
						if (jsonEvent) {
							yield* processJsonEvent(jsonEvent);
						} else {
							// Remaining buffer is response content (preserve as-is, no trailing newline needed)
							yield ['response', buffer];
						}
					}
					break;
				}

				buffer += decoder.decode(value, { stream: true });

				// Process complete lines (delimited by \n)
				// We need to preserve newlines in response content while still detecting JSON events
				let newlineIndex = buffer.indexOf('\n');

				while (newlineIndex !== -1) {
					const line = buffer.substring(0, newlineIndex);
					buffer = buffer.substring(newlineIndex + 1); // Remove the line and the newline

					// Try to parse as JSON event
					const jsonEvent = tryParseJsonEvent(line);
					if (jsonEvent) {
						// It's a JSON event - yield it
						yield* processJsonEvent(jsonEvent);
					} else {
						// It's response content - preserve the newline
						// Empty lines are important for markdown formatting, so don't skip them
						yield ['response', line + '\n'];
					}

					newlineIndex = buffer.indexOf('\n');
				}
			}

			// Return sources at the end if we haven't yielded them yet
			if (sources) {
				yield ['sources', sources];
			}
		} finally {
			reader.releaseLock();
		}
	} catch (error) {
		if (error instanceof Error) {
			if (error.name === 'AbortError') {
				yield ['error', 'Request timeout'];
			} else {
				yield ['error', error.message];
			}
		} else {
			yield ['error', 'Unknown error occurred'];
		}
	}
}
