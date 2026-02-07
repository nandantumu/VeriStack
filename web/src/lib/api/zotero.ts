// API client for Zotero integration

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export interface ZoteroItem {
    key: string;
    version: number;
    title?: string;
    authors: string[];
    venue?: string;
    year?: number;
    doi?: string;
    abstract?: string;
    item_type?: string;
    tags: string[];
    has_pdf: boolean;
    exists_in_veristack: boolean;
    veristack_document_id?: string;
}

export interface ZoteroImportResult {
    document_id: string;
    item_key: string;
    status: 'imported' | 'updated' | 'already_exists' | 'failed';
    message?: string;
}

/**
 * Search Zotero library
 */
export async function searchZoteroLibrary(query?: string, limit: number = 50): Promise<ZoteroItem[]> {
    try {
        const params = new URLSearchParams();
        if (query) params.append('query', query);
        params.append('limit', limit.toString());

        const url = `${API_URL}/zotero/search?${params.toString()}`;
        const response = await fetch(url, {
            signal: AbortSignal.timeout(60000)
        });

        if (!response.ok) {
            const errorText = await response.text();
            throw new Error(`Failed to search Zotero library: ${response.statusText} - ${errorText}`);
        }

        return await response.json();
    } catch (error) {
        console.error('Error searching Zotero library:', error);
        throw error;
    }
}

/**
 * Get a specific Zotero item by key
 */
export async function getZoteroItem(itemKey: string): Promise<ZoteroItem> {
    try {
        const response = await fetch(`${API_URL}/zotero/items/${itemKey}`, {
            signal: AbortSignal.timeout(5000)
        });

        if (!response.ok) {
            const errorText = await response.text();
            throw new Error(`Failed to fetch Zotero item: ${response.statusText} - ${errorText}`);
        }

        return await response.json();
    } catch (error) {
        console.error('Error fetching Zotero item:', error);
        throw error;
    }
}

/**
 * Import a single Zotero item into VeriStack
 */
export async function importZoteroItem(
    itemKey: string,
    updateIfExists: boolean = false
): Promise<ZoteroImportResult> {
    try {
        const response = await fetch(`${API_URL}/zotero/import/${itemKey}?update_if_exists=${updateIfExists}`, {
            method: 'POST',
            signal: AbortSignal.timeout(30000) // 30 second timeout for PDF download
        });

        if (!response.ok) {
            const errorText = await response.text();
            throw new Error(`Failed to import Zotero item: ${response.statusText} - ${errorText}`);
        }

        return await response.json();
    } catch (error) {
        console.error('Error importing Zotero item:', error);
        throw error;
    }
}

/**
 * Import multiple Zotero items in batch
 */
export async function importZoteroItemsBatch(
    itemKeys: string[],
    updateIfExists: boolean = false
): Promise<ZoteroImportResult[]> {
    try {
        const response = await fetch(`${API_URL}/zotero/import/batch`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                item_keys: itemKeys,
                update_if_exists: updateIfExists
            }),
            signal: AbortSignal.timeout(60000) // 60 second timeout for batch import
        });

        if (!response.ok) {
            const errorText = await response.text();
            throw new Error(`Failed to import Zotero items: ${response.statusText} - ${errorText}`);
        }

        return await response.json();
    } catch (error) {
        console.error('Error importing Zotero items batch:', error);
        throw error;
    }
}
