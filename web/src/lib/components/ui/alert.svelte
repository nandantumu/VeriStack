<script lang="ts">
	import { cn } from '$lib/utils';

	type Variant = 'default' | 'destructive';

	interface Props {
		variant?: Variant;
		class?: string;
	}

	export let variant: Variant = 'default';
	export let className: string = '';

	const variants: Record<Variant, string> = {
		default: 'bg-background text-foreground',
		destructive: 'border-destructive/50 text-destructive dark:border-destructive [&>svg]:text-destructive'
	};
</script>

<div
	role="alert"
	class={cn(
		'relative w-full rounded-lg border p-4 [&>svg~*]:pl-7 [&>svg+div]:translate-y-[-3px] [&>svg]:absolute [&>svg]:left-4 [&>svg]:top-4 [&>svg]:text-foreground',
		variants[variant],
		className
	)}
>
	<slot />
</div>
