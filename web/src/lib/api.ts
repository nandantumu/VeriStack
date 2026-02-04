const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export interface HealthResponse {
	status: string;
	services: {
		database: string;
		qdrant: string;
		embed: string;
		ollama: string;
	};
}

export interface Document {
	id: string;
	filename: string;
	file_path: string;
	file_size: number;
	status: 'pending' | 'processing' | 'indexed' | 'failed';
	title?: string;
	authors?: string[];
	venue?: string;
	publication_month?: number;
	publication_year?: number;
	tags?: string[];
	page_count?: number;
	created_at: string;
}

export interface DocumentFilters {
	tag?: string;
	venue?: string;
	year?: number;
	search?: string;
}

export interface DocumentUpdate {
	title?: string;
	authors?: string[];
	venue?: string;
	publication_month?: number;
	publication_year?: number;
}

export interface Source {
	filename: string;
	page_start: number;
	page_end: number;
}

export interface ChatMessage {
	role: 'user' | 'assistant';
	content: string;
	thinking?: string;
	sources?: Source[];
}

export interface AgenticEvent {
	type: 'planning' | 'retrieval' | 'decision' | 'thinking' | 'synthesis' | 'sources' | 'synthesis_status';
	status?: string;
	content?: string;
	data?: any;
	query?: string;
	iteration?: number;
	chunks_count?: number;
	sources?: Source[];
}

export async function checkApiHealth(): Promise<HealthResponse | null> {
	try {
		const controller = new AbortController();
		const timeoutId = setTimeout(() => controller.abort(), 5000);
		const response = await fetch(`${API_URL}/health`, { signal: controller.signal });
		clearTimeout(timeoutId);
		if (response.ok) {
			return await response.json();
		}
		return null;
	} catch (error) {
		console.error('Health check failed:', error);
		return null;
	}
}

export async function uploadPdf(file: File): Promise<Document | null> {
	try {
		const formData = new FormData();
		formData.append('file', file);

		const response = await fetch(`${API_URL}/upload`, {
			method: 'POST',
			body: formData
		});

		if (!response.ok) {
			const error = await response.text();
			throw new Error(`Upload failed: ${error}`);
		}

		return await response.json();
	} catch (error) {
		console.error('Upload failed:', error);
		throw error;
	}
}

export async function getDocuments(filters?: DocumentFilters): Promise<Document[]> {
	try {
		const params = new URLSearchParams();
		if (filters?.tag) params.append('tag', filters.tag);
		if (filters?.venue) params.append('venue', filters.venue);
		if (filters?.year) params.append('year', filters.year.toString());
		if (filters?.search) params.append('search', filters.search);

		const url = `${API_URL}/documents${params.toString() ? `?${params.toString()}` : ''}`;
		const response = await fetch(url);

		if (!response.ok) {
			throw new Error(`Failed to fetch documents: ${response.statusText}`);
		}

		return await response.json();
	} catch (error) {
		console.error('Failed to fetch documents:', error);
		return [];
	}
}

export async function getDocument(documentId: string): Promise<Document | null> {
	try {
		const response = await fetch(`${API_URL}/documents/${documentId}`);

		if (!response.ok) {
			if (response.status === 404) return null;
			throw new Error(`Failed to fetch document: ${response.statusText}`);
		}

		return await response.json();
	} catch (error) {
		console.error('Failed to fetch document:', error);
		return null;
	}
}

export async function updateDocument(
	documentId: string,
	updateData: DocumentUpdate
): Promise<Document | null> {
	try {
		const response = await fetch(`${API_URL}/documents/${documentId}`, {
			method: 'PUT',
			headers: {
				'Content-Type': 'application/json'
			},
			body: JSON.stringify(updateData)
		});

		if (!response.ok) {
			throw new Error(`Failed to update document: ${response.statusText}`);
		}

		return await response.json();
	} catch (error) {
		console.error('Failed to update document:', error);
		return null;
	}
}

export async function addDocumentTags(documentId: string, tags: string[]): Promise<Document | null> {
	try {
		const response = await fetch(`${API_URL}/documents/${documentId}/tags/add`, {
			method: 'POST',
			headers: {
				'Content-Type': 'application/json'
			},
			body: JSON.stringify({ tags })
		});

		if (!response.ok) {
			throw new Error(`Failed to add tags: ${response.statusText}`);
		}

		return await response.json();
	} catch (error) {
		console.error('Failed to add tags:', error);
		return null;
	}
}

export async function removeDocumentTags(
	documentId: string,
	tags: string[]
): Promise<Document | null> {
	try {
		const response = await fetch(`${API_URL}/documents/${documentId}/tags/remove`, {
			method: 'DELETE',
			headers: {
				'Content-Type': 'application/json'
			},
			body: JSON.stringify({ tags })
		});

		if (!response.ok) {
			throw new Error(`Failed to remove tags: ${response.statusText}`);
		}

		return await response.json();
	} catch (error) {
		console.error('Failed to remove tags:', error);
		return null;
	}
}

export async function deleteDocument(documentId: string): Promise<boolean> {
	try {
		const response = await fetch(`${API_URL}/documents/${documentId}`, {
			method: 'DELETE'
		});

		if (!response.ok) {
			throw new Error(`Failed to delete document: ${response.statusText}`);
		}

		return true;
	} catch (error) {
		console.error('Failed to delete document:', error);
		return false;
	}
}

export async function* chatStream(
	query: string,
	agentic: boolean = false
): AsyncGenerator<AgenticEvent | { type: 'response'; content: string } | { type: 'error'; error: string }, void, unknown> {
	try {
		const endpoint = agentic ? `${API_URL}/chat/agentic` : `${API_URL}/chat/stream`;
		const response = await fetch(endpoint, {
			method: 'POST',
			headers: {
				'Content-Type': 'application/json'
			},
			body: JSON.stringify({ message: query })
		});

		if (!response.ok) {
			throw new Error(`Chat failed: ${response.statusText}`);
		}

		const reader = response.body?.getReader();
		if (!reader) {
			throw new Error('No response body');
		}

		const decoder = new TextDecoder();
		let buffer = '';

		while (true) {
			const { done, value } = await reader.read();
			if (done) break;

			buffer += decoder.decode(value, { stream: true });
			const lines = buffer.split('\n');
			buffer = lines.pop() || '';

			for (const line of lines) {
				if (!line.trim()) continue;

				// Check if it's JSON (starts with {)
				if (line.trim().startsWith('{')) {
					try {
						const data = JSON.parse(line);
						if (agentic) {
							// Handle agentic RAG events
							const eventType = data.type;
							if (eventType === 'planning') {
								yield { type: 'planning', ...data };
							} else if (eventType === 'retrieval') {
								yield { type: 'retrieval', ...data };
							} else if (eventType === 'decision') {
								yield { type: 'decision', data: data.data || data };
							} else if (eventType === 'thinking') {
								yield { type: 'thinking', content: data.content || '' };
							} else if (eventType === 'synthesis') {
								if (data.status) {
									yield { type: 'synthesis_status', status: data.status };
								}
							} else if (eventType === 'sources') {
								yield { type: 'sources', sources: data.sources || [] };
							}
						} else {
							// Regular RAG mode
							if (data.sources) {
								yield { type: 'sources', sources: data.sources };
							} else if (data.type === 'thinking') {
								yield { type: 'thinking', content: data.content || '' };
							}
						}
					} catch (e) {
						// Not valid JSON, treat as response text
						if (line.trim()) {
							yield { type: 'response', content: line };
						}
					}
				} else {
					// Regular response content
					if (line.trim()) {
						yield { type: 'response', content: line };
					}
				}
			}
		}

		// Process remaining buffer
		if (buffer.trim()) {
			if (buffer.trim().startsWith('{')) {
				try {
					const data = JSON.parse(buffer);
					if (data.sources) {
						yield { type: 'sources', sources: data.sources };
					}
				} catch {
					yield { type: 'response', content: buffer };
				}
			} else {
				yield { type: 'response', content: buffer };
			}
		}
	} catch (error) {
		yield { type: 'error', error: error instanceof Error ? error.message : String(error) };
	}
}
