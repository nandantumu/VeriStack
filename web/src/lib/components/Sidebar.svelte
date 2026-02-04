<script lang="ts">
	import { onMount } from 'svelte';
	import { page } from '$app/stores';
	import { checkApiHealth, getDocuments, type Document } from '$lib/api';
	import DocumentUpload from './DocumentUpload.svelte';
	import Button from './ui/button.svelte';
	import Alert from './ui/alert.svelte';
	import AlertDescription from './ui/alert-description.svelte';
	import Separator from './ui/separator.svelte';
	import Badge from './ui/badge.svelte';
	import { CheckCircle2, AlertCircle, MessageSquare, FileText } from 'lucide-svelte';

	let apiHealthy = false;
	let documents: Document[] = [];
	let loading = true;

	async function loadDocuments() {
		loading = true;
		documents = await getDocuments();
		loading = false;
	}

	async function checkHealth() {
		const health = await checkApiHealth();
		apiHealthy = health?.status === 'healthy';
	}

	onMount(() => {
		checkHealth();
		loadDocuments();
		const interval = setInterval(checkHealth, 30000); // Check every 30 seconds

		window.addEventListener('document-uploaded', loadDocuments);

		return () => {
			clearInterval(interval);
			window.removeEventListener('document-uploaded', loadDocuments);
		};
	});

	const statusEmoji: Record<string, string> = {
		pending: '⏳',
		processing: '🔄',
		indexed: '✅',
		failed: '❌'
	};
</script>

<div class="flex h-screen w-80 flex-col border-r bg-muted/40 p-4">
	<div class="mb-4">
		<h2 class="mb-2 text-lg font-semibold">📄 Documents</h2>
		{#if apiHealthy}
			<Alert variant="default" class="bg-green-50 border-green-200">
				<CheckCircle2 class="h-4 w-4 text-green-600" />
				<AlertDescription class="text-green-800">API is healthy</AlertDescription>
			</Alert>
		{:else}
			<Alert variant="destructive">
				<AlertCircle class="h-4 w-4" />
				<AlertDescription>API is not available</AlertDescription>
			</Alert>
		{/if}
	</div>

	<Separator class="mb-4" />

	<div class="mb-4">
		<h3 class="mb-2 text-sm font-medium">Upload PDF</h3>
		<DocumentUpload />
	</div>

	<Separator class="mb-4" />

	{#if $page.url.pathname === '/'}
		<div>
			<h3 class="mb-2 text-sm font-medium">Uploaded Documents</h3>
			{#if loading}
				<div class="text-sm text-muted-foreground">Loading...</div>
			{:else if documents.length === 0}
				<div class="text-sm text-muted-foreground">No documents uploaded yet.</div>
			{:else}
				<div class="space-y-2">
					{#each documents as doc}
						<div class="rounded-md border bg-background p-2 text-sm">
							<div class="flex items-center gap-2">
								<span>{statusEmoji[doc.status] || '❓'}</span>
								<span class="truncate font-medium">{doc.filename}</span>
							</div>
							<div class="mt-1 text-xs text-muted-foreground">
								Status: {doc.status} | Pages: {doc.page_count || 'N/A'}
							</div>
						</div>
					{/each}
				</div>
			{/if}
		</div>
	{/if}

	<Separator class="mt-auto mb-4" />

	<nav class="space-y-2">
		<a href="/">
			<Button
				variant={$page.url.pathname === '/' ? 'default' : 'ghost'}
				class="w-full justify-start"
			>
				<MessageSquare class="mr-2 h-4 w-4" />
				Chat
			</Button>
		</a>
		<a href="/documents">
			<Button
				variant={$page.url.pathname === '/documents' ? 'default' : 'ghost'}
				class="w-full justify-start"
			>
				<FileText class="mr-2 h-4 w-4" />
				Manage Documents
			</Button>
		</a>
	</nav>
</div>
