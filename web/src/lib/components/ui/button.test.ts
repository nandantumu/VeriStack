import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/svelte';
import Button from './button.svelte';

describe('Button Component', () => {
	it('renders button', () => {
		const { container } = render(Button);
		const button = container.querySelector('button');
		expect(button).toBeInTheDocument();
	});

	it('applies default variant styles', () => {
		const { container } = render(Button, { props: {} });
		const button = container.querySelector('button');
		expect(button).toHaveClass('bg-primary');
	});

	it('applies destructive variant', () => {
		const { container } = render(Button, {
			props: { variant: 'destructive' }
		});
		const button = container.querySelector('button');
		expect(button).toHaveClass('bg-destructive');
	});

	it('applies outline variant', () => {
		const { container } = render(Button, {
			props: { variant: 'outline' }
		});
		const button = container.querySelector('button');
		expect(button).toHaveClass('border');
	});

	it('applies custom className', () => {
		const { container } = render(Button, {
			props: { className: 'custom-class' }
		});
		const button = container.querySelector('button');
		expect(button).toHaveClass('custom-class');
	});

	it('handles disabled state', () => {
		const { container } = render(Button, {
			props: { disabled: true }
		});
		const button = container.querySelector('button');
		expect(button).toBeDisabled();
	});
});
