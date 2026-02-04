<script lang="ts">
	import { cn } from '$lib/utils';
	import { X } from 'lucide-svelte';
	import Button from './button.svelte';
	import { createEventDispatcher } from 'svelte';

	export let open = false;
	export let className: string = '';

	const dispatch = createEventDispatcher<{ close: void }>();

	function handleClose() {
		open = false;
		dispatch('close');
	}
</script>

{#if open}
	<div
		class="fixed inset-0 z-50 bg-background/80 backdrop-blur-sm data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0"
		onclick={handleClose}
		role="dialog"
		aria-modal="true"
	>
		<div
			class={cn(
				'fixed left-[50%] top-[50%] z-50 grid w-full max-w-lg translate-x-[-50%] translate-y-[-50%] gap-4 border bg-background p-6 shadow-lg duration-200 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95 data-[state=closed]:slide-out-to-left-1/2 data-[state=closed]:slide-out-to-top-[48%] data-[state=open]:slide-in-from-left-1/2 data-[state=open]:slide-in-from-top-[48%] sm:rounded-lg',
				className
			)}
			onclick={(e) => e.stopPropagation()}
		>
			<slot />
			<Button
				variant="ghost"
				size="icon"
				class="absolute right-4 top-4 rounded-sm opacity-70 ring-offset-background transition-opacity hover:opacity-100 focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2 disabled:pointer-events-none"
				onclick={handleClose}
			>
				<X class="h-4 w-4" />
				<span class="sr-only">Close</span>
			</Button>
		</div>
	</div>
{/if}
