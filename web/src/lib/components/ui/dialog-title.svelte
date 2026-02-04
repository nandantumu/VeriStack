<script lang="ts">
	import { cn } from '$lib/utils';

	interface Props {
		class?: string;
	}

	export let className: string = '';
</script>

<h2 class={cn('text-lg font-semibold leading-none tracking-tight', className)}>
	<slot />
</h2>
