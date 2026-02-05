<script lang="ts">
	import { Card, CardContent } from '$lib/components/ui/card';
	import * as Collapsible from '$lib/components/ui/collapsible';
	import { Badge } from '$lib/components/ui/badge';
	import type { ComponentProps } from 'svelte';
	import { Brain, FileText, ChevronDown } from '@lucide/svelte';

	interface Source {
		filename: string;
		page_start: number;
		page_end: number;
	}

	let {
		message,
		isUser = false,
		thinking,
		sources,
		isStreaming = false,
		...restProps
	}: {
		message: string;
		isUser?: boolean;
		thinking?: string;
		sources?: Source[];
		isStreaming?: boolean;
	} & ComponentProps<typeof Card> = $props();
</script>

<div class="flex w-full {isUser ? 'justify-end' : 'justify-start'}">
	<Card
		class="max-w-[80%] {isUser
			? 'bg-primary text-primary-foreground'
			: 'bg-card text-card-foreground'}"
		{...restProps}
	>
		<CardContent class="px-6 py-4">
			<div class="space-y-3">
				<p class="whitespace-pre-wrap">
					{message}
					{#if isStreaming}
						<span class="inline-block h-4 w-0.5 animate-pulse bg-current">▌</span>
					{/if}
				</p>

				{#if !isUser && thinking}
					<Collapsible.Root>
						<Collapsible.Trigger
							class="group flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-sm font-medium transition-colors hover:bg-muted/50"
						>
							<Brain class="h-4 w-4" />
							<span>Model Thinking</span>
							<ChevronDown class="ml-auto h-4 w-4 transition-transform duration-200 group-data-[state=open]:rotate-180" />
						</Collapsible.Trigger>
						<Collapsible.Content class="mt-2 rounded-md border bg-muted/30 p-3">
							<pre class="whitespace-pre-wrap text-xs">{thinking}</pre>
						</Collapsible.Content>
					</Collapsible.Root>
				{/if}

				{#if !isUser && sources && sources.length > 0}
					<Collapsible.Root>
						<Collapsible.Trigger
							class="group flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-sm font-medium transition-colors hover:bg-muted/50"
						>
							<FileText class="h-4 w-4" />
							<span>Sources ({sources.length})</span>
							<ChevronDown class="ml-auto h-4 w-4 transition-transform duration-200 group-data-[state=open]:rotate-180" />
						</Collapsible.Trigger>
						<Collapsible.Content class="mt-2 space-y-2">
							{#each sources as source}
								<div class="rounded-md border bg-muted/30 p-2 text-sm">
									<div class="font-medium">{source.filename}</div>
									<div class="text-xs text-muted-foreground">
										Pages {source.page_start}-{source.page_end}
									</div>
								</div>
							{/each}
						</Collapsible.Content>
					</Collapsible.Root>
				{/if}
			</div>
		</CardContent>
	</Card>
</div>
