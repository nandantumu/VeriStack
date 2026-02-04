<script lang="ts">
	import { cn } from '$lib/utils';

	interface Props {
		class?: string;
	}

	export let className: string = '';
</script>

<div class={cn('text-sm [&_p]:leading-relaxed', className)}>
	<slot />
</div>
