import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/svelte';
import ChatMessage from './ChatMessage.svelte';
import type { ChatMessage as ChatMessageType } from '$lib/api';

describe('ChatMessage Component', () => {
	const mockUserMessage: ChatMessageType = {
		role: 'user',
		content: 'Hello, how are you?'
	};

	const mockAssistantMessage: ChatMessageType = {
		role: 'assistant',
		content: 'I am doing well, thank you!',
		thinking: 'The user asked a simple greeting question.',
		sources: [
			{
				filename: 'document.pdf',
				page_start: 1,
				page_end: 2
			}
		]
	};

	it('renders user message', () => {
		render(ChatMessage, { props: { message: mockUserMessage } });
		expect(screen.getByText('You')).toBeInTheDocument();
		expect(screen.getByText('Hello, how are you?')).toBeInTheDocument();
	});

	it('renders assistant message', () => {
		render(ChatMessage, { props: { message: mockAssistantMessage } });
		expect(screen.getByText('Assistant')).toBeInTheDocument();
		expect(screen.getByText('I am doing well, thank you!')).toBeInTheDocument();
	});

	it('shows thinking process when available', () => {
		render(ChatMessage, { props: { message: mockAssistantMessage } });
		expect(screen.getByText(/Model Thinking/i)).toBeInTheDocument();
	});

	it('shows sources when available', () => {
		render(ChatMessage, { props: { message: mockAssistantMessage } });
		// Sources are in a collapsible, so we check for the trigger text which is always visible
		expect(screen.getByText(/Sources \(1\)/i)).toBeInTheDocument();
		// The actual source content is inside the collapsible which is closed by default
		// We can verify the structure exists by checking the trigger is present
	});

	it('does not show thinking when not provided', () => {
		const messageWithoutThinking: ChatMessageType = {
			role: 'assistant',
			content: 'Simple response'
		};
		render(ChatMessage, { props: { message: messageWithoutThinking } });
		expect(screen.queryByText(/Model Thinking/i)).not.toBeInTheDocument();
	});
});
