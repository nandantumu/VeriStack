<script lang="ts">
	import { onMount } from 'svelte';
	import { browser } from '$app/environment';
	import type { ChatMessage, AgenticEvent, Source } from '$lib/api';
	import { chatStream } from '$lib/api';
	import ChatMessageComponent from '$lib/components/ChatMessage.svelte';
	import Button from '$lib/components/ui/button.svelte';
	import Input from '$lib/components/ui/input.svelte';
	import Textarea from '$lib/components/ui/textarea.svelte';
	import Switch from '$lib/components/ui/switch.svelte';
	import Label from '$lib/components/ui/label.svelte';
	import Card from '$lib/components/ui/card.svelte';
	import CardContent from '$lib/components/ui/card-content.svelte';
	import Collapsible from '$lib/components/ui/collapsible.svelte';
	import Badge from '$lib/components/ui/badge.svelte';
	import Alert from '$lib/components/ui/alert.svelte';
	import AlertDescription from '$lib/components/ui/alert-description.svelte';
	import { Send, Bot } from 'lucide-svelte';

	let messages: ChatMessage[] = [];
	let currentInput = '';
	let agenticMode = false;
	let streaming = false;
	let currentResponse = '';
	let currentThinking = '';
	let currentSources: Source[] = [];
	let agenticStatus: string | null = null;
	let thinkingOpen = false;

	// #region agent log
	$: {
		if (browser) {
			const isDisabled = streaming || !currentInput.trim();
			fetch('http://localhost:8046/ingest/d2993660-6c36-4635-9d92-4df74cabe99d', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({
					location: '+page.svelte:reactive',
					message: 'Button state check',
					data: {
						currentInput: currentInput,
						currentInputTrimmed: currentInput.trim(),
						currentInputLength: currentInput.length,
						streaming: streaming,
						isDisabled: isDisabled,
						buttonDisabled: streaming || !currentInput.trim()
					},
					timestamp: Date.now(),
					sessionId: 'debug-session',
					runId: 'run1',
					hypothesisId: 'A'
				})
			}).catch(() => {});
		}
	}
	// #endregion

	async function sendMessage() {
		// #region agent log
		if (browser) {
			try {
				fetch('http://localhost:8046/ingest/d2993660-6c36-4635-9d92-4df74cabe99d', {
					method: 'POST',
					headers: { 'Content-Type': 'application/json' },
					body: JSON.stringify({
						location: '+page.svelte:sendMessage:entry',
						message: 'sendMessage called',
						data: {
							currentInput: currentInput,
							currentInputTrimmed: currentInput.trim(),
							streaming: streaming,
							willProceed: !!(currentInput.trim() && !streaming)
						},
						timestamp: Date.now(),
						sessionId: 'debug-session',
						runId: 'run1',
						hypothesisId: 'B'
					})
				}).catch((err) => {
					console.error('Log fetch error in sendMessage:', err);
				});
			} catch (err) {
				console.error('Log error in sendMessage:', err);
			}
		}
		// #endregion
		console.log('sendMessage - currentInput:', currentInput, 'streaming:', streaming);
		if (!currentInput.trim() || streaming) {
			console.log('sendMessage - early return, currentInput.trim():', currentInput.trim(), 'streaming:', streaming);
			return;
		}

		const userMessage: ChatMessage = {
			role: 'user',
			content: currentInput.trim()
		};

		messages = [...messages, userMessage];
		const query = currentInput.trim();
		currentInput = '';
		streaming = true;
		currentResponse = '';
		currentThinking = '';
		currentSources = [];
		agenticStatus = null;
		thinkingOpen = false;

		try {
			for await (const event of chatStream(query, agenticMode)) {
				if (event.type === 'error') {
					alert(`Error: ${event.error}`);
					break;
				} else if (event.type === 'response') {
					currentResponse += event.content;
				} else if (event.type === 'thinking') {
					currentThinking += event.content;
					thinkingOpen = true;
				} else if (event.type === 'sources') {
					currentSources = event.sources || [];
				} else if (agenticMode) {
					// Handle agentic events
					const agenticEvent = event as AgenticEvent;
					if (agenticEvent.type === 'planning') {
						if (agenticEvent.status === 'planning_query') {
							agenticStatus = '🔍 Planning query...';
						} else if (agenticEvent.data) {
							if (!agenticEvent.data.needs_retrieval) {
								agenticStatus = '💭 No retrieval needed - answering directly';
							} else {
								const strategy = agenticEvent.data.retrieval_strategy || 'single';
								agenticStatus = `📋 Strategy: ${strategy}`;
							}
						}
					} else if (agenticEvent.type === 'retrieval') {
						if (agenticEvent.status === 'retrieving') {
							const query = agenticEvent.query || '';
							const iteration = agenticEvent.iteration || 0;
							if (iteration > 0) {
								agenticStatus = `🔎 Retrieving (iteration ${iteration}): ${query.slice(0, 50)}...`;
							} else {
								agenticStatus = `🔎 Retrieving: ${query.slice(0, 50)}...`;
							}
						} else if (agenticEvent.chunks_count !== undefined) {
							agenticStatus = `✅ Retrieved ${agenticEvent.chunks_count} chunks`;
						}
					} else if (agenticEvent.type === 'decision') {
						const action = agenticEvent.data?.action || '';
						if (action === 'synthesize') {
							agenticStatus = '🧠 Synthesizing answer...';
						} else if (action === 'refine') {
							const refined = agenticEvent.data?.refined_query || '';
							agenticStatus = `🔄 Refining query: ${refined.slice(0, 50)}...`;
						}
					} else if (agenticEvent.type === 'synthesis_status') {
						agenticStatus = '🧠 Synthesizing answer...';
					}
				}
			}

			// Add assistant message
			const assistantMessage: ChatMessage = {
				role: 'assistant',
				content: currentResponse,
				thinking: currentThinking || undefined,
				sources: currentSources.length > 0 ? currentSources : undefined
			};

			messages = [...messages, assistantMessage];
		} catch (error) {
			alert(`Error: ${error instanceof Error ? error.message : String(error)}`);
		} finally {
			streaming = false;
			currentResponse = '';
			currentThinking = '';
			currentSources = [];
			agenticStatus = null;
		}
	}
</script>

<div class="flex h-full flex-col">
	<div class="border-b bg-background p-4">
		<div class="flex items-center justify-between">
			<h1 class="text-2xl font-bold">💬 Chat</h1>
			<div class="flex items-center gap-2">
				<Label for="agentic" class="text-sm">🤖 Agentic RAG</Label>
				<Switch id="agentic" bind:checked={agenticMode} disabled={streaming} />
			</div>
		</div>
		<p class="mt-1 text-sm text-muted-foreground">
			Ask questions about your documents using a self-hosted LLM.
		</p>
	</div>

	<div class="flex-1 overflow-auto p-4">
		{#if messages.length === 0}
			<div class="flex h-full items-center justify-center">
				<div class="text-center">
					<Bot class="mx-auto h-12 w-12 text-muted-foreground" />
					<p class="mt-4 text-lg text-muted-foreground">
						Start a conversation by asking a question about your documents.
					</p>
				</div>
			</div>
		{:else}
			<div class="space-y-4">
				{#each messages as message}
					<ChatMessageComponent {message} />
				{/each}

				{#if streaming}
					<Card>
						<CardContent class="p-4">
							<div class="mb-2">
								<Badge variant="secondary">Assistant</Badge>
							</div>
							{#if agenticStatus}
								<div class="mb-2 text-sm text-muted-foreground">{agenticStatus}</div>
							{/if}
							<div class="prose prose-sm max-w-none">
								{@html currentResponse.replace(/\n/g, '<br />')}
								<span class="animate-pulse">▌</span>
							</div>
							{#if currentThinking}
								<Collapsible bind:open={thinkingOpen} class="mt-4">
									<div slot="trigger">
										<span class="text-sm font-medium">🧠 Model Thinking</span>
									</div>
									<Textarea
										value={currentThinking + '▌'}
										readonly
										class="mt-2 min-h-[200px] font-mono text-xs"
									/>
								</Collapsible>
							{/if}
						</CardContent>
					</Card>
				{/if}
			</div>
		{/if}
	</div>

	<div class="border-t bg-background p-4">
		<form
			onsubmit={(e) => {
				// #region agent log
				if (browser) {
					try {
						fetch('http://localhost:8046/ingest/d2993660-6c36-4635-9d92-4df74cabe99d', {
							method: 'POST',
							headers: { 'Content-Type': 'application/json' },
							body: JSON.stringify({
								location: '+page.svelte:form:onsubmit',
								message: 'Form submitted',
								data: {
									currentInput: currentInput,
									streaming: streaming
								},
								timestamp: Date.now(),
								sessionId: 'debug-session',
								runId: 'run1',
								hypothesisId: 'C'
							})
						}).catch((err) => {
							console.error('Log fetch error:', err);
						});
					} catch (err) {
						console.error('Log error:', err);
					}
				}
				// #endregion
				e.preventDefault();
				console.log('Form submit - calling sendMessage, currentInput:', currentInput);
				sendMessage();
			}}
			class="flex gap-2"
		>
			<Input
				type="text"
				placeholder="Ask a question about your documents..."
				bind:value={currentInput}
				disabled={streaming}
				class="flex-1"
			/>
			<Button 
				type="submit" 
				disabled={streaming || !currentInput.trim()}
			>
				<Send class="h-4 w-4" />
			</Button>
		</form>
	</div>
</div>
