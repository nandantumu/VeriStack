import { describe, it, expect } from 'vitest';
import { cn } from './utils';

describe('cn utility', () => {
	it('should merge class names', () => {
		expect(cn('foo', 'bar')).toBe('foo bar');
	});

	it('should handle conditional classes', () => {
		expect(cn('foo', false && 'bar', 'baz')).toBe('foo baz');
	});

	it('should merge Tailwind classes correctly', () => {
		const result = cn('px-2 py-1', 'px-4');
		// tailwind-merge should deduplicate px-2 and keep px-4, order may vary
		expect(result).toContain('px-4');
		expect(result).toContain('py-1');
		expect(result).not.toContain('px-2');
	});

	it('should handle empty strings', () => {
		expect(cn('', 'foo', '')).toBe('foo');
	});
});
