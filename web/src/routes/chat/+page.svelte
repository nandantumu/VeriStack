<script lang="ts">
	import { Textarea } from '$lib/components/ui/textarea';
	import { Button } from '$lib/components/ui/button';
	import { Switch } from '$lib/components/ui/switch';
	import { ArrowUp, Loader2, Trash2 } from '@lucide/svelte';
	import PageHeader from '$lib/components/PageHeader.svelte';
	import AIMessage from '$lib/components/AIMessage.svelte';
	import {
		Conversation,
		ConversationContent,
		ConversationEmptyState,
		ConversationScrollButton
	} from '$lib/components/ai-elements/conversation';
	import { chatStream, type Source } from '$lib/api/chat';
	import { onMount } from 'svelte';

	const STORAGE_KEY = 'veristack_chat_history';

	interface ToolCall {
		type: 'planning' | 'retrieval' | 'decision';
		label: string;
		description?: string;
		status?: 'complete' | 'active' | 'pending';
	}

	interface ChatMessage {
		role: 'user' | 'assistant';
		content: string;
		toolCalls?: ToolCall[];
		reasoning?: string;
		sources?: Source[];
	}

	let agenticRAG = $state(true);
	let message = $state('');
	let textareaRef = $state<HTMLTextAreaElement | null>(null);
	let conversationRef = $state<HTMLDivElement | null>(null);

	// Chat state
	let messages = $state<ChatMessage[]>([]);
	let currentResponse = $state('');
	let currentToolCalls = $state<ToolCall[]>([]);
	let currentReasoning = $state('');
	let currentSources = $state<Source[] | undefined>(undefined);
	let isStreaming = $state(false);
	let error = $state<string | null>(null);

	// Load chat history from localStorage
	function loadChatHistory() {
		try {
			const stored = localStorage.getItem(STORAGE_KEY);
			if (stored) {
				const parsed = JSON.parse(stored);
				messages = parsed;
			}
		} catch (err) {
			console.error('Failed to load chat history:', err);
		}
	}

	// Save chat history to localStorage
	function saveChatHistory() {
		try {
			localStorage.setItem(STORAGE_KEY, JSON.stringify(messages));
		} catch (err) {
			console.error('Failed to save chat history:', err);
		}
	}

	// Clear chat history
	function clearChatHistory() {
		messages = [];
		localStorage.removeItem(STORAGE_KEY);
	}

	// Watch messages and save to localStorage
	$effect(() => {
		if (messages.length > 0) {
			saveChatHistory();
		}
	});

	function autoResize() {
		if (textareaRef) {
			textareaRef.style.height = 'auto';
			textareaRef.style.height = `${textareaRef.scrollHeight}px`;
		}
	}

	async function handleStreamResponse(query: string) {
		isStreaming = true;
		error = null;
		currentResponse = '';
		currentToolCalls = [];
		currentReasoning = '';
		currentSources = undefined;

		// Add user message immediately
		messages = [
			...messages,
			{
				role: 'user',
				content: query
			}
		];

		// Extract conversation history for context (role and content only, excluding metadata)
		const conversationHistory = messages.slice(0, -1).map((msg) => ({
			role: msg.role,
			content: msg.content
		}));

		try {
			for await (const [eventType, content] of chatStream(query, agenticRAG, conversationHistory)) {
				if (eventType === 'response') {
					currentResponse += content as string;
				} else if (eventType === 'thinking') {
					currentReasoning += content as string;
				} else if (eventType === 'planning') {
					const planningData = content as { status?: string; data?: any };
					if (planningData.status === 'planning_query') {
						currentToolCalls = [
							...currentToolCalls,
							{
								type: 'planning',
								label: 'Planning Query',
								description: 'Analyzing the query to determine retrieval strategy',
								status: 'active'
							}
						];
					} else if (planningData.data) {
						const planData = planningData.data;
						const existingPlanning = currentToolCalls.find((tc) => tc.type === 'planning');
						if (existingPlanning) {
							existingPlanning.status = 'complete';
							if (!planData.needs_retrieval) {
								existingPlanning.description = 'No retrieval needed - answering directly';
							} else {
								const strategy = planData.retrieval_strategy || 'single';
								existingPlanning.description = `Strategy: ${strategy}`;
							}
							currentToolCalls = [...currentToolCalls];
						}
					}
				} else if (eventType === 'retrieval') {
					const retrievalData = content as {
						status?: string;
						query?: string;
						iteration?: number;
						chunks_count?: number;
					};
					if (retrievalData.status === 'retrieving') {
						const query = retrievalData.query || '';
						const iteration = retrievalData.iteration || 0;
						const existingRetrieval = currentToolCalls.find(
							(tc) => tc.type === 'retrieval' && tc.description?.includes(query.slice(0, 50))
						);
						if (!existingRetrieval) {
							currentToolCalls = [
								...currentToolCalls,
								{
									type: 'retrieval',
									label: iteration > 0 ? `Retrieval (Iteration ${iteration})` : 'Retrieval',
									description: query.slice(0, 100),
									status: 'active'
								}
							];
						}
					} else if (retrievalData.chunks_count !== undefined) {
						const query = retrievalData.query || '';
						const existingRetrieval = currentToolCalls.find(
							(tc) => tc.type === 'retrieval' && tc.status === 'active'
						);
						if (existingRetrieval) {
							existingRetrieval.status = 'complete';
							existingRetrieval.description = `Query: "${query}" → Retrieved ${retrievalData.chunks_count} chunks`;
							currentToolCalls = [...currentToolCalls];
						}
					}
				} else if (eventType === 'decision') {
					const decisionData = content as { data?: { action?: string; refined_query?: string; reasoning?: string } };
					const data =
						decisionData.data || (decisionData as { action?: string; refined_query?: string; reasoning?: string });
					
					let description = data?.reasoning || undefined;
					if (data?.action === 'refine' && data?.refined_query) {
						description = `New query: "${data.refined_query}"`;
						if (data.reasoning) {
							description += ` (${data.reasoning})`;
						}
					}
					
					currentToolCalls = [
						...currentToolCalls,
						{
							type: 'decision',
							label: data?.action === 'synthesize' ? 'Decision: Synthesize' : data?.action === 'refine' ? 'Decision: Refine Query' : 'Decision: Continue',
							description,
							status: 'complete'
						}
					];
				} else if (eventType === 'sources') {
					const sourcesData = content as { sources?: Source[] };
					if (sourcesData.sources) {
						currentSources = sourcesData.sources;
					}
				} else if (eventType === 'error') {
					error = content as string;
					break;
				}
			}

			// Add assistant message to history
			if (currentResponse || error) {
				messages = [
					...messages,
					{
						role: 'assistant',
						content: currentResponse || error || 'No response received',
						toolCalls: agenticRAG && currentToolCalls.length > 0 ? currentToolCalls : undefined,
						reasoning: currentReasoning || undefined,
						sources: currentSources
					}
				];
			}
		} catch (err) {
			error = err instanceof Error ? err.message : 'Failed to get response';
			messages = [
				...messages,
				{
					role: 'assistant',
					content: `Error: ${error}`
				}
			];
		} finally {
			isStreaming = false;
			currentResponse = '';
			currentToolCalls = [];
			currentReasoning = '';
			currentSources = undefined;
		}
	}

	async function handleSend() {
		const query = message.trim();
		if (!query || isStreaming) return;

		message = '';
		if (textareaRef) {
			textareaRef.style.height = 'auto';
		}

		await handleStreamResponse(query);
	}

	function handleKeyDown(event: KeyboardEvent) {
		if (event.key === 'Enter' && !event.shiftKey) {
			event.preventDefault();
			handleSend();
		}
	}

	$effect(() => {
		if (message) {
			autoResize();
		}
	});

	onMount(() => {
		loadChatHistory();
	});
</script>

<div class="relative flex h-screen flex-col">
	<PageHeader title="Chat" />
	<!-- Main Content Area -->
	<Conversation bind:ref={conversationRef} class="flex-1 pb-32">
		<ConversationContent class="mx-auto w-full max-w-5xl space-y-4 px-6">
			{#if messages.length === 0 && !isStreaming}
				<ConversationEmptyState
					title="Start a conversation"
					description="Ask questions about your documents"
				/>
			{/if}
			{#each messages as msg}
				<AIMessage
					role={msg.role}
					content={msg.content}
					toolCalls={msg.toolCalls}
					reasoning={msg.reasoning}
					sources={msg.sources}
				/>
			{/each}
			{#if isStreaming}
				<AIMessage
					role="assistant"
					content={currentResponse}
					toolCalls={agenticRAG && currentToolCalls.length > 0 ? currentToolCalls : undefined}
					reasoning={currentReasoning}
					sources={currentSources}
					{isStreaming}
				/>
			{/if}
		</ConversationContent>
		<ConversationScrollButton />
	</Conversation>

	<!-- Floating Input Bar -->
	<div class="absolute right-6 bottom-6 left-6 z-10">
		<div class="mb-3 flex items-center justify-between gap-3">
			<label class="flex cursor-pointer items-center gap-2">
				<Switch bind:checked={agenticRAG} disabled={isStreaming} />
				<span class="text-sm font-medium">Agentic RAG</span>
			</label>
			{#if messages.length > 0}
				<Button
					variant="ghost"
					size="sm"
					onclick={clearChatHistory}
					disabled={isStreaming}
					class="text-muted-foreground hover:text-foreground"
				>
					<Trash2 class="mr-2 h-4 w-4" />
					Clear History
				</Button>
			{/if}
		</div>
		<div class="flex items-end gap-2">
			<Textarea
				bind:ref={textareaRef}
				placeholder="Type your message..."
				bind:value={message}
				oninput={autoResize}
				onkeydown={handleKeyDown}
				disabled={isStreaming}
				class="max-h-48 min-h-[2.5rem] resize-none overflow-y-auto"
				rows={1}
			/>
			<Button
				size="icon"
				class="shrink-0 rounded-full"
				onclick={handleSend}
				disabled={isStreaming || !message.trim()}
			>
				{#if isStreaming}
					<Loader2 class="h-5 w-5 animate-spin" />
				{:else}
					<ArrowUp class="h-5 w-5" />
				{/if}
			</Button>
		</div>
	</div>
</div>
