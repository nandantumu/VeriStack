# Testing Guide

This document describes the testing setup for the VeriStack web application.

## Test Framework

We use:
- [Vitest](https://vitest.dev/) for unit and component testing
- [@testing-library/svelte](https://testing-library.com/docs/svelte-testing-library/intro/) for component testing
- [Playwright](https://playwright.dev/) for end-to-end (E2E) testing

## Running Tests

```bash
# Run all tests once
npm test

# Run tests in watch mode
npm run test:watch

# Run tests with UI
npm run test:ui

# Run tests with coverage
npm run test:coverage

# Run E2E tests
npm run test:e2e

# Run E2E tests in UI mode (interactive)
npm run test:e2e:ui

# Run E2E tests in headed mode (see the browser)
npm run test:e2e:headed

# Debug E2E tests
npm run test:e2e:debug
```

## Test Structure

```
web/
├── src/
│   ├── lib/
│   │   ├── api.test.ts              # API client tests
│   │   ├── utils.test.ts            # Utility function tests
│   │   └── components/
│   │       ├── ui/
│   │       │   └── button.test.ts   # UI component tests
│   │       └── ChatMessage.test.ts  # Feature component tests
│   └── tests/
│       ├── setup.ts                 # Test setup and mocks
│       └── integration/
│           └── chat-flow.test.ts   # Integration tests
├── e2e/
│   └── document-upload.spec.ts    # E2E tests for file upload
```

## Writing Tests

### Unit Tests

Test utility functions and API clients:

```typescript
import { describe, it, expect } from 'vitest';
import { cn } from './utils';

describe('cn utility', () => {
  it('should merge class names', () => {
    expect(cn('foo', 'bar')).toBe('foo bar');
  });
});
```

### Component Tests

Test Svelte components:

```typescript
import { render, screen } from '@testing-library/svelte';
import Button from './button.svelte';

it('renders button with text', () => {
  render(Button, { props: {}, children: 'Click me' });
  expect(screen.getByText('Click me')).toBeInTheDocument();
});
```

### Integration Tests

Test component interactions:

```typescript
import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import DocumentUpload from './DocumentUpload.svelte';

it('allows user to upload a file', async () => {
  const user = userEvent.setup();
  render(DocumentUpload);
  
  const fileInput = screen.getByLabelText(/upload/i);
  const file = new File(['content'], 'test.pdf', { type: 'application/pdf' });
  
  await user.upload(fileInput, file);
  await user.click(screen.getByRole('button', { name: /upload/i }));
  
  // Assert upload behavior
});
```

## Mocking

### Mocking API Calls

```typescript
import { vi } from 'vitest';
import * as api from '$lib/api';

vi.mock('$lib/api', () => ({
  uploadPdf: vi.fn(),
  getDocuments: vi.fn()
}));

// In your test
(api.uploadPdf as any).mockResolvedValue(mockDocument);
```

### Mocking Fetch

```typescript
global.fetch = vi.fn();

(global.fetch as any).mockResolvedValue({
  ok: true,
  json: async () => ({ data: 'test' })
});
```

## Best Practices

1. **Test user behavior, not implementation details**
   - Prefer `getByRole`, `getByLabelText` over `getByTestId`
   - Test what users see and interact with

2. **Keep tests isolated**
   - Each test should be independent
   - Use `beforeEach` to set up clean state

3. **Use descriptive test names**
   - Test names should describe what is being tested
   - Use `it('should ...')` or `it('allows user to ...')`

4. **Mock external dependencies**
   - Mock API calls, timers, and browser APIs
   - Keep tests fast and deterministic

5. **Test error cases**
   - Test both success and failure scenarios
   - Test edge cases and boundary conditions

## Coverage Goals

- Aim for >80% code coverage
- Focus on critical paths (API clients, business logic)
- UI components can have lower coverage if they're simple presentational components

## End-to-End (E2E) Tests

E2E tests use Playwright to test the application in a real browser environment. This is particularly useful for testing file uploads and other browser-specific functionality that's difficult to test with unit tests.

### Running E2E Tests

```bash
# Run all E2E tests
npm run test:e2e

# Run in UI mode for debugging
npm run test:e2e:ui

# Run in headed mode to see the browser
npm run test:e2e:headed
```

### Writing E2E Tests

E2E tests are located in the `e2e/` directory and use Playwright's API:

```typescript
import { test, expect } from '@playwright/test';

test('allows user to upload a PDF file', async ({ page }) => {
  await page.goto('/');
  
  const fileInput = page.getByLabel(/upload pdf/i);
  await fileInput.setInputFiles({
    name: 'test.pdf',
    mimeType: 'application/pdf',
    buffer: Buffer.from('PDF content'),
  });
  
  const uploadButton = page.getByRole('button', { name: /upload/i });
  await expect(uploadButton).not.toBeDisabled();
  await uploadButton.click();
  
  await expect(page.getByText(/PDF uploaded successfully/i)).toBeVisible();
});
```

### Mocking API Responses

E2E tests can mock API responses using Playwright's route interception:

```typescript
await page.route('**/upload', async (route) => {
  await route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ id: '123', filename: 'test.pdf' }),
  });
});
```

### Why E2E Tests?

E2E tests are used for:
- **File uploads**: Testing file input elements that are difficult to mock in unit tests
- **User workflows**: Testing complete user interactions across multiple components
- **Browser-specific features**: Testing features that require a real browser environment

**Note**: The integration tests in `src/tests/integration/chat-flow.test.ts` have limitations with file upload testing due to jsdom/happy-dom constraints. E2E tests provide a more reliable way to test file upload functionality.

## Continuous Integration

Tests should run automatically in CI/CD pipelines. Make sure all tests pass before merging PRs.

- Unit and component tests run quickly and should be part of every commit
- E2E tests may take longer and can be run on pull requests or scheduled runs
