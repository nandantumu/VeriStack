<script lang="ts">
	import { Textarea } from '$lib/components/ui/textarea';
	import { Button } from '$lib/components/ui/button';
	import { Switch } from '$lib/components/ui/switch';
	import { ArrowUp, Loader2, Trash2 } from '@lucide/svelte';
	import PageHeader from '$lib/components/PageHeader.svelte';
	import ChatMessage from '$lib/components/ChatMessage.svelte';
	import { chatStream, type Source, type ChatEventType } from '$lib/api/chat';
	import { onMount } from 'svelte';

	const STORAGE_KEY = 'veristack_chat_history';

	interface ChatMessage {
		role: 'user' | 'assistant';
		content: string;
		thinking?: string;
		sources?: Source[];
		timestamp?: Date;
	}

	let agenticRAG = $state(false);
	let message = $state('');
	let textareaRef = $state<HTMLTextAreaElement | null>(null);
	let messagesContainerRef = $state<HTMLDivElement | null>(null);

	// Chat state
	let messages = $state<ChatMessage[]>([]);
	let currentResponse = $state('');
	let currentThinking = $state('');
	let currentSources = $state<Source[] | undefined>(undefined);
	let isStreaming = $state(false);
	let agenticStatus = $state<string | null>(null);
	let error = $state<string | null>(null);

	// Load chat history from localStorage
	function loadChatHistory() {
		try {
			const stored = localStorage.getItem(STORAGE_KEY);
			if (stored) {
				const parsed = JSON.parse(stored);
				// Convert timestamp strings back to Date objects
				messages = parsed.map((msg: ChatMessage) => ({
					...msg,
					timestamp: msg.timestamp ? new Date(msg.timestamp) : undefined
				}));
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

	function scrollToBottom() {
		if (messagesContainerRef) {
			setTimeout(() => {
				messagesContainerRef?.scrollTo({
					top: messagesContainerRef.scrollHeight,
					behavior: 'smooth'
				});
			}, 100);
		}
	}

	async function handleStreamResponse(query: string) {
		isStreaming = true;
		error = null;
		currentResponse = '';
		currentThinking = '';
		currentSources = undefined;
		agenticStatus = null;

		// Add user message immediately
		messages = [
			...messages,
			{
				role: 'user',
				content: query,
				timestamp: new Date()
			}
		];
		scrollToBottom();

		try {
			for await (const [eventType, content] of chatStream(query, agenticRAG)) {
				if (eventType === 'response') {
					currentResponse += content as string;
					scrollToBottom();
				} else if (eventType === 'thinking') {
					currentThinking += content as string;
				} else if (eventType === 'sources') {
					const sourcesData = content as { sources?: Source[] };
					if (sourcesData.sources) {
						currentSources = sourcesData.sources;
					}
				} else if (eventType === 'planning') {
					const planningData = content as { status?: string; data?: any };
					if (planningData.status === 'planning_query') {
						agenticStatus = '🔍 Planning query...';
					} else if (planningData.data) {
						const planData = planningData.data;
						if (!planData.needs_retrieval) {
							agenticStatus = '💭 No retrieval needed - answering directly';
						} else {
							const strategy = planData.retrieval_strategy || 'single';
							agenticStatus = `📋 Strategy: ${strategy}`;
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
						if (iteration > 0) {
							agenticStatus = `🔎 Retrieving (iteration ${iteration}): ${query.slice(0, 50)}...`;
						} else {
							agenticStatus = `🔎 Retrieving: ${query.slice(0, 50)}...`;
						}
					} else if (retrievalData.chunks_count !== undefined) {
						agenticStatus = `✅ Retrieved ${retrievalData.chunks_count} chunks`;
					}
				} else if (eventType === 'decision') {
					const decisionData = content as { data?: { action?: string; refined_query?: string } };
					const data = decisionData.data || decisionData;
					if (data.action === 'synthesize') {
						agenticStatus = '🧠 Synthesizing answer...';
					} else if (data.action === 'refine') {
						const refined = data.refined_query || '';
						agenticStatus = `🔄 Refining query: ${refined.slice(0, 50)}...`;
					}
				} else if (eventType === 'synthesis_status') {
					agenticStatus = '🧠 Synthesizing answer...';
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
						thinking: currentThinking || undefined,
						sources: currentSources,
						timestamp: new Date()
					}
				];
			}

			// Clear agentic status
			agenticStatus = null;
		} catch (err) {
			error = err instanceof Error ? err.message : 'Failed to get response';
			messages = [
				...messages,
				{
					role: 'assistant',
					content: `Error: ${error}`,
					timestamp: new Date()
				}
			];
		} finally {
			isStreaming = false;
			currentResponse = '';
			currentThinking = '';
			currentSources = undefined;
			scrollToBottom();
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

	$effect(() => {
		scrollToBottom();
	});

	onMount(() => {
		loadChatHistory();
	});
</script>

<div class="relative flex h-screen flex-col">
	<PageHeader title="Chat" />
	<!-- Main Content Area -->
	<div bind:this={messagesContainerRef} class="flex-1 overflow-auto p-6 pb-32">
		<div class="mx-auto max-w-4xl space-y-4">
			{#if messages.length === 0}
				<div class="flex h-full items-center justify-center">
					<div class="text-center text-muted-foreground">
						<p class="text-lg font-medium">Start a conversation</p>
						<p class="text-sm">Ask questions about your documents</p>
					</div>
				</div>
			{:else}
				{#each messages as msg}
					<ChatMessage
						message={msg.content}
						isUser={msg.role === 'user'}
						thinking={msg.thinking}
						sources={msg.sources}
					/>
				{/each}
				{#if isStreaming}
					<div>
						{#if agenticStatus}
							<div class="mb-2 rounded-md bg-muted p-3 text-sm text-muted-foreground">
								{agenticStatus}
							</div>
						{/if}
						<ChatMessage
							message={currentResponse}
							isUser={false}
							thinking={currentThinking}
							sources={currentSources}
							isStreaming={true}
						/>
					</div>
				{/if}
			{/if}
		</div>
	</div>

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
