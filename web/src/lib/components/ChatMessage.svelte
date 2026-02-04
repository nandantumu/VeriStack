<script lang="ts">
	import type { ChatMessage, Source } from '$lib/api';
	import Card from './ui/card.svelte';
	import CardContent from './ui/card-content.svelte';
	import Collapsible from './ui/collapsible.svelte';
	import Textarea from './ui/textarea.svelte';
	import Badge from './ui/badge.svelte';

	export let message: ChatMessage;

	let thinkingOpen = false;
	let sourcesOpen = false;
</script>

<div class="mb-4">
	<Card class={message.role === 'user' ? 'bg-muted' : 'bg-background'}>
		<CardContent class="p-4">
			<div class="mb-2">
				<Badge variant={message.role === 'user' ? 'default' : 'secondary'}>
					{message.role === 'user' ? 'You' : 'Assistant'}
				</Badge>
			</div>
			<div class="prose prose-sm max-w-none">
				{@html message.content.replace(/\n/g, '<br />')}
			</div>

			{#if message.thinking}
				<Collapsible bind:open={thinkingOpen} class="mt-4">
					<div slot="trigger">
						<span class="text-sm font-medium">🧠 Model Thinking</span>
					</div>
					<Textarea
						value={message.thinking}
						readonly
						class="mt-2 min-h-[200px] font-mono text-xs"
					/>
				</Collapsible>
			{/if}

			{#if message.sources && message.sources.length > 0}
				<Collapsible bind:open={sourcesOpen} class="mt-4">
					<div slot="trigger">
						<span class="text-sm font-medium">📎 Sources ({message.sources.length})</span>
					</div>
					<div class="mt-2 space-y-2">
						{#each message.sources as source}
							<div class="rounded-md border p-2 text-sm">
								<span class="font-medium">{source.filename}</span>
								<span class="text-muted-foreground">
									{' '}(pages {source.page_start}-{source.page_end})
								</span>
							</div>
						{/each}
					</div>
				</Collapsible>
			{/if}
		</CardContent>
	</Card>
</div>
