import { test, expect } from '@playwright/test';

test.describe('Document Upload', () => {
	test.beforeEach(async ({ page }) => {
		// Navigate to any page - DocumentUpload is in the Sidebar which is on all pages
		await page.goto('/');
	});

	test('allows user to upload a PDF file', async ({ page }) => {
		// Create a test PDF file
		const fileContent = Buffer.from('PDF test content');
		const fileName = 'test.pdf';

		// Find the file input
		const fileInput = page.getByLabel(/upload pdf/i);

		// Upload the file
		await fileInput.setInputFiles({
			name: fileName,
			mimeType: 'application/pdf',
			buffer: fileContent,
		});

		// Wait for the upload button to be enabled
		const uploadButton = page.getByRole('button', { name: /upload/i });
		await expect(uploadButton).not.toBeDisabled();

		// Mock the API response
		// Match both localhost:8000 (default API) and any other host
		await page.route('**/upload', async (route) => {
			await route.fulfill({
				status: 200,
				contentType: 'application/json',
				body: JSON.stringify({
					id: '123',
					filename: fileName,
					file_path: '123.pdf',
					file_size: fileContent.length,
					status: 'pending',
					created_at: new Date().toISOString(),
				}),
			});
		});

		// Click the upload button
		await uploadButton.click();

		// Wait for success message
		await expect(
			page.getByText(/PDF uploaded successfully/i)
		).toBeVisible({ timeout: 5000 });

		// Verify the API was called
		await expect(page.getByText(/PDF uploaded successfully/i)).toBeVisible();
	});

	test('shows error for non-PDF files', async ({ page }) => {
		// Create a test text file
		const fileContent = Buffer.from('This is not a PDF');
		const fileName = 'test.txt';

		// Find the file input
		const fileInput = page.getByLabel(/upload pdf/i);

		// Upload the file
		await fileInput.setInputFiles({
			name: fileName,
			mimeType: 'text/plain',
			buffer: fileContent,
		});

		// Wait for the upload button to be enabled
		const uploadButton = page.getByRole('button', { name: /upload/i });
		await expect(uploadButton).not.toBeDisabled();

		// Click the upload button
		await uploadButton.click();

		// Wait for error message
		await expect(
			page.getByText(/only pdf files/i)
		).toBeVisible({ timeout: 2000 });
	});

	test('button is disabled when no file is selected', async ({ page }) => {
		const uploadButton = page.getByRole('button', { name: /upload/i });
		await expect(uploadButton).toBeDisabled();
	});

	test('button is disabled during upload', async ({ page }) => {
		// Create a test PDF file
		const fileContent = Buffer.from('PDF test content');
		const fileName = 'test.pdf';

		// Find the file input
		const fileInput = page.getByLabel(/upload pdf/i);

		// Upload the file
		await fileInput.setInputFiles({
			name: fileName,
			mimeType: 'application/pdf',
			buffer: fileContent,
		});

		// Wait for the upload button to be enabled
		const uploadButton = page.getByRole('button', { name: /upload/i });
		await expect(uploadButton).not.toBeDisabled();

		// Mock a slow API response
		await page.route('**/upload', async (route) => {
			// Delay the response
			await new Promise((resolve) => setTimeout(resolve, 1000));
			await route.fulfill({
				status: 200,
				contentType: 'application/json',
				body: JSON.stringify({
					id: '123',
					filename: fileName,
					file_path: '123.pdf',
					file_size: fileContent.length,
					status: 'pending',
					created_at: new Date().toISOString(),
				}),
			});
		});

		// Click the upload button
		await uploadButton.click();

		// Verify button shows "Uploading..." and is disabled
		await expect(page.getByText(/uploading/i)).toBeVisible();
		await expect(uploadButton).toBeDisabled();
	});
});
