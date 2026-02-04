import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import {
	checkApiHealth,
	uploadPdf,
	getDocuments,
	getDocument,
	updateDocument,
	deleteDocument,
	addDocumentTags,
	removeDocumentTags,
	chatStream
} from './api';
import type { HealthResponse, Document } from './api';

// Mock fetch globally
global.fetch = vi.fn();

describe('API Client', () => {
	beforeEach(() => {
		vi.clearAllMocks();
	});

	afterEach(() => {
		vi.restoreAllMocks();
	});

	describe('checkApiHealth', () => {
		it('should return health status when API is healthy', async () => {
			const mockResponse: HealthResponse = {
				status: 'healthy',
				services: {
					database: 'healthy',
					qdrant: 'healthy',
					embed: 'healthy',
					ollama: 'healthy'
				}
			};

			(global.fetch as any).mockResolvedValueOnce({
				ok: true,
				json: async () => mockResponse
			});

			const result = await checkApiHealth();
			expect(result).toEqual(mockResponse);
			expect(global.fetch).toHaveBeenCalledWith(
				expect.stringContaining('/health'),
				expect.objectContaining({ signal: expect.any(AbortSignal) })
			);
		});

		it('should return null when API is unavailable', async () => {
			(global.fetch as any).mockRejectedValueOnce(new Error('Network error'));

			const result = await checkApiHealth();
			expect(result).toBeNull();
		});

		it('should return null when response is not ok', async () => {
			(global.fetch as any).mockResolvedValueOnce({
				ok: false,
				status: 500
			});

			const result = await checkApiHealth();
			expect(result).toBeNull();
		});
	});

	describe('uploadPdf', () => {
		it('should upload a PDF file successfully', async () => {
			const mockDocument: Document = {
				id: '123',
				filename: 'test.pdf',
				file_path: '123.pdf',
				file_size: 1024,
				status: 'pending',
				created_at: new Date().toISOString()
			};

			(global.fetch as any).mockResolvedValueOnce({
				ok: true,
				json: async () => mockDocument
			});

			const file = new File(['test content'], 'test.pdf', { type: 'application/pdf' });
			const result = await uploadPdf(file);

			expect(result).toEqual(mockDocument);
			expect(global.fetch).toHaveBeenCalledWith(
				expect.stringContaining('/upload'),
				expect.objectContaining({
					method: 'POST',
					body: expect.any(FormData)
				})
			);
		});

		it('should throw error when upload fails', async () => {
			(global.fetch as any).mockResolvedValueOnce({
				ok: false,
				status: 400,
				text: async () => 'Bad Request'
			});

			const file = new File(['test'], 'test.pdf', { type: 'application/pdf' });
			await expect(uploadPdf(file)).rejects.toThrow();
		});
	});

	describe('getDocuments', () => {
		it('should fetch documents without filters', async () => {
			const mockDocuments: Document[] = [
				{
					id: '1',
					filename: 'doc1.pdf',
					file_path: '1.pdf',
					file_size: 1000,
					status: 'indexed',
					created_at: new Date().toISOString()
				}
			];

			(global.fetch as any).mockResolvedValueOnce({
				ok: true,
				json: async () => mockDocuments
			});

			const result = await getDocuments();
			expect(result).toEqual(mockDocuments);
		});

		it('should fetch documents with filters', async () => {
			const mockDocuments: Document[] = [];

			(global.fetch as any).mockResolvedValueOnce({
				ok: true,
				json: async () => mockDocuments
			});

			const result = await getDocuments({ tag: 'textbook', year: 2024 });
			expect(result).toEqual(mockDocuments);
			expect(global.fetch).toHaveBeenCalledWith(
				expect.stringMatching(/tag=textbook.*year=2024|year=2024.*tag=textbook/)
			);
		});

		it('should return empty array on error', async () => {
			(global.fetch as any).mockRejectedValueOnce(new Error('Network error'));

			const result = await getDocuments();
			expect(result).toEqual([]);
		});
	});

	describe('getDocument', () => {
		it('should fetch a single document', async () => {
			const mockDocument: Document = {
				id: '123',
				filename: 'test.pdf',
				file_path: '123.pdf',
				file_size: 1024,
				status: 'indexed',
				created_at: new Date().toISOString()
			};

			(global.fetch as any).mockResolvedValueOnce({
				ok: true,
				json: async () => mockDocument
			});

			const result = await getDocument('123');
			expect(result).toEqual(mockDocument);
		});

		it('should return null for 404', async () => {
			(global.fetch as any).mockResolvedValueOnce({
				ok: false,
				status: 404
			});

			const result = await getDocument('nonexistent');
			expect(result).toBeNull();
		});
	});

	describe('updateDocument', () => {
		it('should update document metadata', async () => {
			const mockDocument: Document = {
				id: '123',
				filename: 'test.pdf',
				file_path: '123.pdf',
				file_size: 1024,
				status: 'indexed',
				title: 'Updated Title',
				created_at: new Date().toISOString()
			};

			(global.fetch as any).mockResolvedValueOnce({
				ok: true,
				json: async () => mockDocument
			});

			const result = await updateDocument('123', { title: 'Updated Title' });
			expect(result).toEqual(mockDocument);
			expect(global.fetch).toHaveBeenCalledWith(
				expect.stringContaining('/documents/123'),
				expect.objectContaining({
					method: 'PUT',
					headers: { 'Content-Type': 'application/json' },
					body: JSON.stringify({ title: 'Updated Title' })
				})
			);
		});
	});

	describe('deleteDocument', () => {
		it('should delete a document', async () => {
			(global.fetch as any).mockResolvedValueOnce({
				ok: true
			});

			const result = await deleteDocument('123');
			expect(result).toBe(true);
			expect(global.fetch).toHaveBeenCalledWith(
				expect.stringContaining('/documents/123'),
				expect.objectContaining({ method: 'DELETE' })
			);
		});

		it('should return false on error', async () => {
			(global.fetch as any).mockRejectedValueOnce(new Error('Network error'));

			const result = await deleteDocument('123');
			expect(result).toBe(false);
		});
	});

	describe('addDocumentTags', () => {
		it('should add tags to a document', async () => {
			const mockDocument: Document = {
				id: '123',
				filename: 'test.pdf',
				file_path: '123.pdf',
				file_size: 1024,
				status: 'indexed',
				tags: ['textbook', 'math'],
				created_at: new Date().toISOString()
			};

			(global.fetch as any).mockResolvedValueOnce({
				ok: true,
				json: async () => mockDocument
			});

			const result = await addDocumentTags('123', ['math']);
			expect(result).toEqual(mockDocument);
		});
	});

	describe('removeDocumentTags', () => {
		it('should remove tags from a document', async () => {
			const mockDocument: Document = {
				id: '123',
				filename: 'test.pdf',
				file_path: '123.pdf',
				file_size: 1024,
				status: 'indexed',
				tags: ['textbook'],
				created_at: new Date().toISOString()
			};

			(global.fetch as any).mockResolvedValueOnce({
				ok: true,
				json: async () => mockDocument
			});

			const result = await removeDocumentTags('123', ['math']);
			expect(result).toEqual(mockDocument);
		});
	});
});
