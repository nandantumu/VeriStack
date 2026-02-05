<script lang="ts">
	let { title }: { title: string } = $props();
</script>

<div class="flex items-center justify-between border-b border-border px-6 py-4">
	<h1 class="text-2xl font-semibold">{title}</h1>
</div>
