# E2E Tests

This directory contains end-to-end tests using Playwright.

## Running Tests

```bash
# Run all E2E tests
npm run test:e2e

# Run tests in UI mode (interactive)
npm run test:e2e:ui

# Run tests in headed mode (see the browser)
npm run test:e2e:headed

# Debug tests
npm run test:e2e:debug
```

## Test Structure

- `document-upload.spec.ts` - Tests for the document upload functionality

## Configuration

The Playwright configuration is in `playwright.config.ts`. It automatically starts the dev server before running tests.

## Notes

- E2E tests use a real browser (Chromium) and can test file uploads properly
- The dev server must be running or will be started automatically
- Tests mock API responses to avoid requiring a running backend
