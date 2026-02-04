<script lang="ts">
	import { cn } from '$lib/utils';
	import { browser } from '$app/environment';

	export let className: string = '';
	export let value: string = '';
	
	let inputElement: HTMLInputElement;
	export { inputElement as this };

	// #region agent log
	$: {
		if (browser && inputElement) {
			fetch('http://localhost:8046/ingest/d2993660-6c36-4635-9d92-4df74cabe99d', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({
					location: 'input.svelte:reactive',
					message: 'Input element value check',
					data: {
						inputElementValue: inputElement?.value || 'null',
						inputElementValueLength: inputElement?.value?.length || 0
					},
					timestamp: Date.now(),
					sessionId: 'debug-session',
					runId: 'run1',
					hypothesisId: 'E'
				})
			}).catch(() => {});
		}
	}

	function handleInput(e: Event) {
		// #region agent log
		if (browser) {
			const target = e.target as HTMLInputElement;
			fetch('http://localhost:8046/ingest/d2993660-6c36-4635-9d92-4df74cabe99d', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({
					location: 'input.svelte:handleInput',
					message: 'Input oninput event',
					data: {
						targetValue: target?.value || 'null',
						targetValueLength: target?.value?.length || 0
					},
					timestamp: Date.now(),
					sessionId: 'debug-session',
					runId: 'run1',
					hypothesisId: 'F'
				})
			}).catch(() => {});
		}
		// #endregion
	}
	// #endregion
</script>

<input
	bind:this={inputElement}
	bind:value
	oninput={handleInput}
	class={cn(
		'flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background file:border-0 file:bg-transparent file:text-sm file:font-medium placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50',
		className
	)}
	{...$$restProps}
/>
