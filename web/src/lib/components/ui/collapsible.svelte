<script lang="ts">
	import { cn } from '$lib/utils';
	import { ChevronDown } from 'lucide-svelte';

	export let open = false;
	export let className: string = '';
</script>

<div class={cn('w-full', className)}>
	<button
		class="flex w-full items-center justify-between rounded-md px-4 py-2 text-sm font-medium transition-colors hover:bg-accent hover:text-accent-foreground"
		onclick={() => (open = !open)}
	>
		<slot name="trigger" />
		<ChevronDown
			class={cn('h-4 w-4 transition-transform', open && 'rotate-180')}
		/>
	</button>
	{#if open}
		<div class="mt-2">
			<slot />
		</div>
	{/if}
</div>
