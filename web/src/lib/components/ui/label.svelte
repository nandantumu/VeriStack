<script lang="ts">
	import { cn } from '$lib/utils';
	import type { LabelHTMLAttributes } from 'svelte/elements';

	interface Props extends LabelHTMLAttributes<HTMLLabelElement> {
		class?: string;
	}

	export let className: string = '';
</script>

<label
	class={cn(
		'text-sm font-medium leading-none peer-disabled:cursor-not-allowed peer-disabled:opacity-70',
		className
	)}
	{...$$restProps}
>
	<slot />
</label>
