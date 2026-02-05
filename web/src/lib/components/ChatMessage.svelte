<script lang="ts">
	import { Card, CardContent } from '$lib/components/ui/card';
	import type { ComponentProps } from 'svelte';

	let {
		message,
		isUser = false,
		...restProps
	}: {
		message: string;
		isUser?: boolean;
	} & ComponentProps<typeof Card> = $props();
</script>

<div class="flex w-full {isUser ? 'justify-end' : 'justify-start'}">
	<Card
		class="max-w-[80%] {isUser
			? 'bg-primary text-primary-foreground'
			: 'bg-card text-card-foreground'}"
		{...restProps}
	>
		<CardContent class="px-6">
			<p class="whitespace-pre-wrap">{message}</p>
		</CardContent>
	</Card>
</div>
