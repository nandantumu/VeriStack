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

/**
 * Stream chat response from the API
 * @param query - User's query message
 * @param agentic - Whether to use agentic RAG mode
 * @returns Async generator yielding event tuples (type, content)
 */
export async function* chatStream(
	query: string,
	agentic: boolean = false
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
			body: JSON.stringify({ message: query }),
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

		try {
			while (true) {
				const { done, value } = await reader.read();

				if (done) {
					// Process any remaining buffer
					if (buffer.trim()) {
						// Check if it's JSON
						if (buffer.trim().startsWith('{')) {
							try {
								const data = JSON.parse(buffer.trim());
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
											yield ['response', data];
										}
									}
								} else {
									if ('sources' in data) {
										sources = data;
										yield ['sources', data];
									} else if (data.type === 'thinking') {
										yield ['thinking', data.content || ''];
									}
								}
							} catch (e) {
								// Not valid JSON, treat as response
								yield ['response', buffer.trim()];
							}
						} else {
							yield ['response', buffer.trim()];
						}
					}
					break;
				}

				buffer += decoder.decode(value, { stream: true });
				const lines = buffer.split('\n');
				buffer = lines.pop() || ''; // Keep incomplete line in buffer

				for (const line of lines) {
					if (!line.trim()) continue;

					// Check if line is JSON
					if (line.trim().startsWith('{')) {
						try {
							const data = JSON.parse(line.trim());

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
										yield ['response', data];
									}
								}
							} else {
								// Regular RAG mode
								if ('sources' in data) {
									sources = data;
									yield ['sources', data];
								} else if (data.type === 'thinking') {
									yield ['thinking', data.content || ''];
								}
							}
						} catch (e) {
							// Not valid JSON, treat as response content
							yield ['response', line];
						}
					} else {
						// Plain text response content
						yield ['response', line];
					}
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
