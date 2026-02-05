<script lang="ts">
	import { cn } from "$lib/utils";
	import { MessageBranchClass, setMessageBranchContext } from "./message-context.svelte.js";
	import type { Snippet } from "svelte";
	import type { HTMLAttributes } from "svelte/elements";

	interface Props extends HTMLAttributes<HTMLDivElement> {
		defaultBranch?: number;
		onBranchChange?: (branchIndex: number) => void;
		class?: string;
		children: Snippet;
	}

	let {
		defaultBranch = 0,
		onBranchChange,
		class: className,
		children,
		...restProps
	}: Props = $props();

	// Get the current defaultBranch value reactively
	const currentDefaultBranch = $derived(defaultBranch);

	// Create the branch context class with initial value
	const branchContext = new MessageBranchClass(currentDefaultBranch);

	// Update branch context if defaultBranch prop changes
	$effect(() => {
		branchContext.currentBranch = currentDefaultBranch;
	});

	// Set up the context
	setMessageBranchContext(branchContext);

	// Watch for branch changes and call the callback
	let previousBranch = $state(currentDefaultBranch);

	$effect.pre(() => {
		if (branchContext.currentBranch !== previousBranch) {
			previousBranch = branchContext.currentBranch;
			onBranchChange?.(branchContext.currentBranch);
		}
	});
</script>

<div class={cn("grid w-full gap-2 [&>div]:pb-0", className)} {...restProps}>
	{@render children()}
</div>
