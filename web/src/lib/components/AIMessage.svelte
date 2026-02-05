<script lang="ts">
	import {
		Message,
		MessageContent,
		MessageResponse
	} from '$lib/components/ai-elements/new-message';
	import {
		ChainOfThought,
		ChainOfThoughtHeader,
		ChainOfThoughtContent,
		ChainOfThoughtStep
	} from '$lib/components/ai-elements/chain-of-thought';
	import {
		Reasoning,
		ReasoningTrigger,
		ReasoningContent
	} from '$lib/components/ai-elements/reasoning';
	import {
		Sources,
		SourcesTrigger,
		SourcesContent,
		Source
	} from '$lib/components/ai-elements/sources';
	import { Lightbulb, Search, CheckCircle } from '@lucide/svelte';
	import type { Source as SourceType } from '$lib/api/chat';

	interface ToolCall {
		type: 'planning' | 'retrieval' | 'decision';
		label: string;
		description?: string;
		status?: 'complete' | 'active' | 'pending';
	}

	let {
		role,
		content,
		toolCalls,
		reasoning,
		sources,
		isStreaming = false
	}: {
		role: 'user' | 'assistant';
		content: string;
		toolCalls?: ToolCall[];
		reasoning?: string;
		sources?: SourceType[];
		isStreaming?: boolean;
	} = $props();

	function getToolCallIcon(type: string) {
		switch (type) {
			case 'planning':
				return Lightbulb;
			case 'retrieval':
				return Search;
			case 'decision':
				return CheckCircle;
			default:
				return Lightbulb;
		}
	}
</script>

<Message from={role}>
	<div class="flex w-full flex-col gap-3">
		{#if role === 'assistant' && toolCalls && toolCalls.length > 0}
			<ChainOfThought defaultOpen={false}>
				<ChainOfThoughtHeader>Tool Calls</ChainOfThoughtHeader>
				<ChainOfThoughtContent>
					{#each toolCalls as toolCall}
						{@const Icon = getToolCallIcon(toolCall.type)}
						<ChainOfThoughtStep
							icon={Icon}
							label={toolCall.label}
							description={toolCall.description}
							status={toolCall.status || 'complete'}
						/>
					{/each}
				</ChainOfThoughtContent>
			</ChainOfThought>
		{/if}

		{#if role === 'assistant' && reasoning}
			<Reasoning {isStreaming} defaultOpen={false}>
				<ReasoningTrigger>Reasoning</ReasoningTrigger>
				<ReasoningContent>
					<MessageResponse content={reasoning} />
				</ReasoningContent>
			</Reasoning>
		{/if}

		<MessageContent>
			{#if role === 'assistant'}
				{#if content}
					<MessageResponse {content} />
				{/if}
			{:else}
				<p class="whitespace-pre-wrap">{content}</p>
			{/if}
		</MessageContent>

		{#if role === 'assistant' && sources && sources.length > 0}
			<Sources defaultOpen={false}>
				<SourcesTrigger count={sources.length} />
				<SourcesContent>
					{#each sources as source}
						<Source
							title={`${source.filename} (Pages ${source.page_start}-${source.page_end})`}
							href="#"
							class="text-xs"
						/>
					{/each}
				</SourcesContent>
			</Sources>
		{/if}
	</div>
</Message>
