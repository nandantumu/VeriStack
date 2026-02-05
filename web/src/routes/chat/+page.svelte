<script lang="ts">
	import { Textarea } from '$lib/components/ui/textarea';
	import { Button } from '$lib/components/ui/button';
	import { Switch } from '$lib/components/ui/switch';
	import { ArrowUp } from '@lucide/svelte';
	import PageHeader from '$lib/components/PageHeader.svelte';
	import ChatMessage from '$lib/components/ChatMessage.svelte';

	let agenticRAG = $state(false);
	let message = $state('');
	let textareaRef = $state<HTMLTextAreaElement | null>(null);

	// Sample chat messages for visual shell
	const chatMessages = $state([
		{
			message: 'Hello! How can I help you today?',
			isUser: false
		},
		{
			message: 'What documents are available in the system?',
			isUser: true
		},
		{
			message:
				'Based on the documents in the system, you have access to several research papers including "Adapt NC" and "Theoretical Foundations". Would you like me to search for specific information in these documents?',
			isUser: false
		}
	]);

	function autoResize() {
		if (textareaRef) {
			textareaRef.style.height = 'auto';
			textareaRef.style.height = `${textareaRef.scrollHeight}px`;
		}
	}

	$effect(() => {
		if (message) {
			autoResize();
		}
	});
</script>

<div class="relative flex h-screen flex-col">
	<PageHeader title="Chat" />
	<!-- Main Content Area -->
	<div class="flex-1 overflow-auto p-6 pb-32">
		<div class="mx-auto max-w-4xl space-y-4">
			{#each chatMessages as chatMessage}
				<ChatMessage message={chatMessage.message} isUser={chatMessage.isUser} />
			{/each}
		</div>
	</div>

	<!-- Floating Input Bar -->
	<div class="absolute right-6 bottom-6 left-6 z-10">
		<div class="mb-3 flex items-center gap-3">
			<label class="flex cursor-pointer items-center gap-2">
				<Switch bind:checked={agenticRAG} />
				<span class="text-sm font-medium">Agentic RAG</span>
			</label>
		</div>
		<div class="flex items-end gap-2">
			<Textarea
				bind:ref={textareaRef}
				placeholder="Type your message..."
				bind:value={message}
				oninput={autoResize}
				class="max-h-48 min-h-[2.5rem] resize-none overflow-y-auto"
				rows={1}
			/>
			<Button size="icon" class="shrink-0 rounded-full">
				<ArrowUp class="h-5 w-5" />
			</Button>
		</div>
	</div>
</div>
