<script lang="ts">
	import { onMount } from 'svelte';
	import type { Document, DocumentFilters } from '$lib/api';
	import { getDocuments } from '$lib/api';
	import DocumentCard from '$lib/components/DocumentCard.svelte';
	import Input from '$lib/components/ui/input.svelte';
	import Button from '$lib/components/ui/button.svelte';
	import Label from '$lib/components/ui/label.svelte';
	import Alert from '$lib/components/ui/alert.svelte';
	import AlertDescription from '$lib/components/ui/alert-description.svelte';
	import { Search, FileText } from 'lucide-svelte';

	let documents: Document[] = [];
	let loading = true;
	let searchQuery = '';
	let filterTag = '';
	let filterYear = '';

	async function loadDocuments() {
		loading = true;
		const filters: DocumentFilters = {};
		if (searchQuery) filters.search = searchQuery;
		if (filterTag) filters.tag = filterTag;
		if (filterYear) filters.year = parseInt(filterYear);

		documents = await getDocuments(filters);
		loading = false;
	}

	onMount(() => {
		loadDocuments();
	});

	function handleFilterChange() {
		loadDocuments();
	}
</script>

<div class="flex h-full flex-col">
	<div class="border-b bg-background p-4">
		<h1 class="text-2xl font-bold">📚 Document Management</h1>
		<p class="mt-1 text-sm text-muted-foreground">
			Browse, edit metadata, and manage tags for your documents.
		</p>
	</div>

	<div class="flex-1 overflow-auto p-4">
		<div class="mb-6 grid grid-cols-1 gap-4 md:grid-cols-3">
			<div>
				<Label for="search">🔍 Search</Label>
				<Input
					id="search"
					placeholder="Search by title, filename, or venue"
					bind:value={searchQuery}
					oninput={handleFilterChange}
				/>
			</div>
			<div>
				<Label for="tag">🏷️ Filter by tag</Label>
				<Input
					id="tag"
					placeholder="e.g., textbook"
					bind:value={filterTag}
					oninput={handleFilterChange}
				/>
			</div>
			<div>
				<Label for="year">📅 Filter by year</Label>
				<Input
					id="year"
					type="number"
					placeholder="e.g., 2024"
					bind:value={filterYear}
					oninput={handleFilterChange}
				/>
			</div>
		</div>

		{#if loading}
			<div class="flex items-center justify-center py-12">
				<div class="text-muted-foreground">Loading documents...</div>
			</div>
		{:else if documents.length === 0}
			<Alert>
				<FileText class="h-4 w-4" />
				<AlertDescription>
					No documents found. Upload some PDFs to get started!
				</AlertDescription>
			</Alert>
		{:else}
			<div class="mb-4">
				<p class="text-sm font-medium">Found {documents.length} document(s)</p>
			</div>
			<div class="space-y-4">
				{#each documents as doc}
					<DocumentCard document={doc} onUpdate={loadDocuments} />
				{/each}
			</div>
		{/if}
	</div>
</div>
