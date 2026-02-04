<script lang="ts">
	import { cn } from '$lib/utils';

	interface Props {
		class?: string;
		orientation?: 'horizontal' | 'vertical';
	}

	export let className: string = '';
	export let orientation: 'horizontal' | 'vertical' = 'horizontal';
</script>

<div
	role="separator"
	aria-orientation={orientation}
	class={cn(
		'shrink-0 bg-border',
		orientation === 'horizontal' ? 'h-[1px] w-full' : 'h-full w-[1px]',
		className
	)}
/>
