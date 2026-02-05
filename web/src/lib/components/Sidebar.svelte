<script lang="ts">
	import { page } from '$app/stores';
	import { goto } from '$app/navigation';
	import { Button } from '$lib/components/ui/button';

	let currentPath = $derived($page.url.pathname);
</script>

<div class="flex flex-col h-screen w-64 border-r-4 border-border bg-muted/30">
	<!-- Navigation -->
	<nav class="flex flex-col gap-2 p-4">
		<Button
			variant="ghost"
			class="justify-start {currentPath === '/documents' ? 'underline font-semibold' : ''}"
			onclick={() => goto('/documents')}
		>
			Documents
		</Button>
		<Button
			variant="ghost"
			class="justify-start {currentPath === '/chat' ? 'underline font-semibold' : ''}"
			onclick={() => goto('/chat')}
		>
			Chat
		</Button>
	</nav>

	<!-- Status Indicators -->
	<div class="mt-auto p-4 space-y-2 border-t border-border">
		<div class="text-sm">
			<div class="font-medium">Ollama Status</div>
		</div>
		<div class="text-sm">
			<div class="font-medium">DB Status</div>
		</div>
		<div class="text-sm">
			<div class="font-medium">API Status</div>
		</div>
	</div>
</div>
