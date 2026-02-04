import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/svelte';
import { fireEvent } from '@testing-library/dom';
import { tick } from 'svelte';
import userEvent from '@testing-library/user-event';
import DocumentUpload from '$lib/components/DocumentUpload.svelte';
import * as api from '$lib/api';
import { createFileList } from '../setup';

// Mock the API module
vi.mock('$lib/api', () => ({
	uploadPdf: vi.fn(),
	chatStream: vi.fn()
}));

describe('Component Integration Tests', () => {
	beforeEach(() => {
		vi.clearAllMocks();
	});

	describe('DocumentUpload', () => {
		it('allows user to upload a PDF file', async () => {
			const user = userEvent.setup();
			const mockDocument = {
				id: '123',
				filename: 'test.pdf',
				file_path: '123.pdf',
				file_size: 1024,
				status: 'pending' as const,
				created_at: new Date().toISOString()
			};

			(api.uploadPdf as any).mockResolvedValue(mockDocument);

			const { component } = render(DocumentUpload);
			await tick();

			const fileInput = screen.getByLabelText(/upload pdf/i) as HTMLInputElement;
			const file = new File(['test content'], 'test.pdf', { type: 'application/pdf' });

			// Try direct assignment first (some test environments allow this)
			const fileList = createFileList([file]);
			try {
				(fileInput as any).files = fileList;
			} catch {
				// Fallback to defineProperty if direct assignment doesn't work
				Object.defineProperty(fileInput, 'files', {
					get: () => fileList,
					configurable: true
				});
			}
			
			// Create a mock change event with the file input as target
			const changeEvent = new Event('change', { bubbles: true });
			Object.defineProperty(changeEvent, 'target', {
				value: fileInput,
				writable: false
			});
			
			// Manually call handleFileChange if we can access it, otherwise use fireEvent
			fireEvent.change(fileInput);
			await tick();

			const uploadButton = screen.getByRole('button', { name: /upload/i });
			await user.click(uploadButton);

			await waitFor(() => {
				expect(api.uploadPdf).toHaveBeenCalledTimes(1);
			});
		});

		it('shows error for non-PDF files', async () => {
			const user = userEvent.setup();
			render(DocumentUpload);
			await tick();

			const fileInput = screen.getByLabelText(/upload pdf/i) as HTMLInputElement;
			const file = new File(['test content'], 'test.txt', { type: 'text/plain' });

			// Use userEvent.upload which properly simulates file selection
			await user.upload(fileInput, file);
			await tick();
			
			// Manually trigger change event to ensure Svelte processes it
			fileInput.dispatchEvent(new Event('change', { bubbles: true }));
			await tick();

			// Wait for button to be enabled (give polling time to detect files)
			await waitFor(
				() => {
					const uploadButton = screen.getByRole('button', { name: /upload/i });
					expect(uploadButton).not.toBeDisabled();
				},
				{ timeout: 2000 }
			);

			const uploadButton = screen.getByRole('button', { name: /upload/i });
			await user.click(uploadButton);

			// Wait for error message to appear
			await waitFor(() => {
				expect(screen.getByText(/only pdf files/i)).toBeInTheDocument();
			});
		});
	});
});
