// API client for documents

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export interface Document {
    id: string | number;
    filename: string;
    title?: string;
    authors?: string[] | string;
    venue?: string;
    publication_year?: number;
    publication_month?: number;
    status: 'pending' | 'processing' | 'indexed' | 'failed';
    page_count?: number;
    tags?: string[];
}

export interface DocumentFilters {
    tag?: string;
    venue?: string;
    year?: number;
    search?: string;
}

/**
 * Upload a PDF file
 */
export async function uploadDocument(file: File): Promise<Document> {
    try {
        const formData = new FormData();
        formData.append('file', file);

        const response = await fetch(`${API_URL}/upload`, {
            method: 'POST',
            body: formData,
            signal: AbortSignal.timeout(60000) // 60 second timeout for large files
        });

        if (!response.ok) {
            const errorText = await response.text();
            throw new Error(`Failed to upload document: ${response.statusText} - ${errorText}`);
        }

        return await response.json();
    } catch (error) {
        console.error('Error uploading document:', error);
        throw error;
    }
}

/**
 * Get all documents with optional filters
 */
export async function getDocuments(filters?: DocumentFilters): Promise<Document[]> {
    try {
        const params = new URLSearchParams();
        if (filters?.tag) params.append('tag', filters.tag);
        if (filters?.venue) params.append('venue', filters.venue);
        if (filters?.year) params.append('year', filters.year.toString());
        if (filters?.search) params.append('search', filters.search);

        const url = `${API_URL}/documents${params.toString() ? `?${params.toString()}` : ''}`;
        const response = await fetch(url, {
            signal: AbortSignal.timeout(10000)
        });

        if (!response.ok) {
            throw new Error(`Failed to fetch documents: ${response.statusText}`);
        }

        return await response.json();
    } catch (error) {
        console.error('Error fetching documents:', error);
        throw error;
    }
}

/**
 * Get a specific document by ID
 */
export async function getDocument(id: string | number): Promise<Document> {
    try {
        const response = await fetch(`${API_URL}/documents/${id}`, {
            signal: AbortSignal.timeout(10000)
        });

        if (!response.ok) {
            throw new Error(`Failed to fetch document: ${response.statusText}`);
        }

        return await response.json();
    } catch (error) {
        console.error('Error fetching document:', error);
        throw error;
    }
}

/**
 * Update document metadata
 */
export async function updateDocument(
    id: string | number,
    updateData: Partial<Document>
): Promise<Document> {
    try {
        const response = await fetch(`${API_URL}/documents/${id}`, {
            method: 'PUT',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(updateData),
            signal: AbortSignal.timeout(10000)
        });

        if (!response.ok) {
            throw new Error(`Failed to update document: ${response.statusText}`);
        }

        return await response.json();
    } catch (error) {
        console.error('Error updating document:', error);
        throw error;
    }
}

/**
 * Delete a document
 */
export async function deleteDocument(id: string | number): Promise<boolean> {
    try {
        const response = await fetch(`${API_URL}/documents/${id}`, {
            method: 'DELETE',
            signal: AbortSignal.timeout(10000)
        });

        if (!response.ok) {
            throw new Error(`Failed to delete document: ${response.statusText}`);
        }

        return true;
    } catch (error) {
        console.error('Error deleting document:', error);
        throw error;
    }
}

/**
 * Add tags to a document
 */
export async function addDocumentTags(id: string | number, tags: string[]): Promise<Document> {
    try {
        const response = await fetch(`${API_URL}/documents/${id}/tags/add`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ tags }),
            signal: AbortSignal.timeout(10000)
        });

        if (!response.ok) {
            throw new Error(`Failed to add tags: ${response.statusText}`);
        }

        return await response.json();
    } catch (error) {
        console.error('Error adding tags:', error);
        throw error;
    }
}

/**
 * Remove tags from a document
 */
export async function removeDocumentTags(id: string | number, tags: string[]): Promise<Document> {
    try {
        const response = await fetch(`${API_URL}/documents/${id}/tags/remove`, {
            method: 'DELETE',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ tags }),
            signal: AbortSignal.timeout(10000)
        });

        if (!response.ok) {
            throw new Error(`Failed to remove tags: ${response.statusText}`);
        }

        return await response.json();
    } catch (error) {
        console.error('Error removing tags:', error);
        throw error;
    }
}

export interface ProgressInfo {
    stage: string;
    progress: number;
    current?: number;
    total?: number;
    message?: string;
    error?: string;
    filename?: string;
    title?: string;
}

/**
 * Get processing progress for a document
 */
export async function getDocumentProgress(id: string | number): Promise<ProgressInfo> {
    try {
        const response = await fetch(`${API_URL}/documents/${id}/progress`, {
            signal: AbortSignal.timeout(5000)
        });

        if (!response.ok) {
            throw new Error(`Failed to fetch progress: ${response.statusText}`);
        }

        return await response.json();
    } catch (error) {
        console.error('Error fetching progress:', error);
        throw error;
    }
}
