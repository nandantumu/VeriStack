<script lang="ts">
	import { cn } from '$lib/utils';

	interface Props {
		class?: string;
	}

	export let className: string = '';
</script>

<p class={cn('text-sm text-muted-foreground', className)}>
	<slot />
</p>
