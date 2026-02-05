<script lang="ts">
	import { Input } from '$lib/components/ui/input';
	import { Button } from '$lib/components/ui/button';
	import {
		Table,
		TableBody,
		TableCell,
		TableHead,
		TableHeader,
		TableRow
	} from '$lib/components/ui/table';
	import { Badge } from '$lib/components/ui/badge';
	import { X, ChevronDown, ChevronRight, Trash2, Loader2, Upload } from '@lucide/svelte';
	import PageHeader from '$lib/components/PageHeader.svelte';
	import {
		getDocuments,
		deleteDocument as deleteDocumentApi,
		uploadDocument,
		type Document
	} from '$lib/api/documents';
	import { onMount } from 'svelte';

	interface DisplayDocument {
		id: string | number;
		title: string;
		authors: string;
		year: string;
		status: string;
		statusRaw: 'pending' | 'processing' | 'indexed' | 'failed';
		pages?: string;
		chunks?: string;
		error?: string | null;
	}

	let documents = $state<DisplayDocument[]>([]);
	let loading = $state(false);
	let error = $state<string | null>(null);
	let searchQuery = $state('');
	let expandedRows = $state<Set<string | number>>(new Set());
	let searchTimeout: ReturnType<typeof setTimeout> | null = null;

	// Upload state
	let uploading = $state(false);
	let uploadError = $state<string | null>(null);
	let isDragging = $state(false);
	let fileInput: HTMLInputElement | null = null;

	// Transform API document to display format
	function transformDocument(doc: Document): DisplayDocument {
		// Format authors
		let authorsStr = 'N/A';
		if (doc.authors) {
			if (Array.isArray(doc.authors)) {
				authorsStr = doc.authors.join(', ');
			} else {
				authorsStr = doc.authors;
			}
		}

		// Format year
		let yearStr = 'N/A';
		if (doc.publication_year) {
			if (doc.publication_month) {
				yearStr = `${doc.publication_month}/${doc.publication_year}`;
			} else {
				yearStr = doc.publication_year.toString();
			}
		}

		// Format status (capitalize first letter)
		const statusStr = doc.status.charAt(0).toUpperCase() + doc.status.slice(1);

		// Format pages
		const pagesStr = doc.page_count
			? `${doc.page_count} page${doc.page_count !== 1 ? 's' : ''}`
			: undefined;

		return {
			id: doc.id,
			title: doc.title || doc.filename || 'Untitled',
			authors: authorsStr,
			year: yearStr,
			status: statusStr,
			statusRaw: doc.status,
			pages: pagesStr,
			chunks: undefined, // API doesn't provide chunk count directly
			error: doc.status === 'failed' ? 'Document processing failed' : null
		};
	}

	async function loadDocuments() {
		loading = true;
		error = null;
		try {
			const filters = searchQuery ? { search: searchQuery } : undefined;
			const apiDocs = await getDocuments(filters);
			documents = apiDocs.map(transformDocument);
		} catch (err) {
			error = err instanceof Error ? err.message : 'Failed to load documents';
			console.error('Error loading documents:', err);
		} finally {
			loading = false;
		}
	}

	async function deleteDocument(id: string | number) {
		if (!confirm('Are you sure you want to delete this document? This action cannot be undone.')) {
			return;
		}

		try {
			await deleteDocumentApi(id);
			// Remove from local state
			documents = documents.filter((doc) => doc.id !== id);
			// Also remove from expanded rows if it was expanded
			const newSet = new Set(expandedRows);
			newSet.delete(id);
			expandedRows = newSet;
		} catch (err) {
			error = err instanceof Error ? err.message : 'Failed to delete document';
			console.error('Error deleting document:', err);
		}
	}

	// Debounce search
	function handleSearchChange() {
		if (searchTimeout) {
			clearTimeout(searchTimeout);
		}
		searchTimeout = setTimeout(() => {
			loadDocuments();
		}, 300);
	}

	// Upload handlers
	async function handleFileUpload(file: File) {
		if (!file.name.toLowerCase().endsWith('.pdf')) {
			uploadError = 'Only PDF files are supported';
			return;
		}

		uploading = true;
		uploadError = null;

		try {
			await uploadDocument(file);
			// Reload documents after successful upload
			await loadDocuments();
		} catch (err) {
			uploadError = err instanceof Error ? err.message : 'Failed to upload document';
			console.error('Error uploading document:', err);
		} finally {
			uploading = false;
		}
	}

	function handleFileSelect(event: Event) {
		const target = event.target as HTMLInputElement;
		const file = target.files?.[0];
		if (file) {
			handleFileUpload(file);
		}
		// Reset input so the same file can be selected again
		if (target) {
			target.value = '';
		}
	}

	function handleDragOver(event: DragEvent) {
		event.preventDefault();
		event.stopPropagation();
		isDragging = true;
	}

	function handleDragLeave(event: DragEvent) {
		event.preventDefault();
		event.stopPropagation();
		isDragging = false;
	}

	function handleDrop(event: DragEvent) {
		event.preventDefault();
		event.stopPropagation();
		isDragging = false;

		const file = event.dataTransfer?.files[0];
		if (file) {
			handleFileUpload(file);
		}
	}

	function triggerFileInput() {
		fileInput?.click();
	}

	onMount(() => {
		loadDocuments();
	});
</script>

<div class="flex h-screen flex-col">
	<PageHeader title="Documents" />

	<!-- Upload Area -->
	<div class="px-4 pt-4">
		<div
			role="button"
			tabindex="0"
			class="relative rounded-lg border-2 border-dashed transition-colors {isDragging
				? 'border-primary bg-primary/5'
				: 'border-muted-foreground/25 hover:border-muted-foreground/50'}"
			ondragover={handleDragOver}
			ondragleave={handleDragLeave}
			ondrop={handleDrop}
			onkeydown={(e) => {
				if (e.key === 'Enter' || e.key === ' ') {
					e.preventDefault();
					triggerFileInput();
				}
			}}
		>
			<input
				type="file"
				accept=".pdf"
				class="hidden"
				bind:this={fileInput}
				onchange={handleFileSelect}
			/>
			<div class="flex flex-col items-center justify-center p-8 text-center">
				{#if uploading}
					<Loader2 class="mb-4 h-10 w-10 animate-spin text-primary" />
					<p class="text-sm font-medium">Uploading document...</p>
				{:else}
					<div class="mb-4 flex h-16 w-16 items-center justify-center rounded-full bg-muted">
						<Upload class="h-8 w-8 text-muted-foreground" />
					</div>
					<div class="mb-2">
						<p class="text-sm font-medium">
							Drag and drop a PDF file here, or
							<button
								type="button"
								class="text-primary underline hover:text-primary/80"
								onclick={triggerFileInput}
							>
								browse
							</button>
						</p>
					</div>
					<p class="text-xs text-muted-foreground">Only PDF files are supported</p>
				{/if}
				{#if uploadError}
					<div class="mt-4 rounded-md bg-destructive/10 p-3">
						<p class="text-sm text-destructive">{uploadError}</p>
					</div>
				{/if}
			</div>
		</div>
	</div>

	<!-- Search Bar -->
	<div class="p-4">
		<div class="relative">
			<Input
				type="text"
				placeholder="Search / Filter"
				bind:value={searchQuery}
				oninput={handleSearchChange}
				class="w-full pr-10"
			/>
			{#if searchQuery}
				<Button
					variant="ghost"
					size="icon"
					class="absolute top-1/2 right-1 h-7 w-7 -translate-y-1/2"
					onclick={() => {
						searchQuery = '';
						loadDocuments();
					}}
				>
					<X class="h-4 w-4" />
				</Button>
			{/if}
		</div>
	</div>

	<!-- Document Table -->
	<div class="flex-1 overflow-auto p-4">
		{#if loading}
			<div class="flex items-center justify-center py-12">
				<Loader2 class="h-6 w-6 animate-spin text-muted-foreground" />
				<span class="ml-2 text-muted-foreground">Loading documents...</span>
			</div>
		{:else if error}
			<div class="flex flex-col items-center justify-center py-12">
				<div class="mb-2 text-sm font-medium text-destructive">Error loading documents</div>
				<div class="mb-4 text-sm text-muted-foreground">{error}</div>
				<Button onclick={loadDocuments}>Retry</Button>
			</div>
		{:else if documents.length === 0}
			<div class="flex items-center justify-center py-12">
				<div class="text-center">
					<div class="mb-2 text-sm font-medium text-muted-foreground">No documents found</div>
					<div class="text-sm text-muted-foreground">
						{#if searchQuery}
							Try adjusting your search query.
						{:else}
							Upload some PDFs to get started.
						{/if}
					</div>
				</div>
			</div>
		{:else}
			<Table>
				<TableHeader>
					<TableRow>
						<TableHead class="w-12"></TableHead>
						<TableHead class="underline">Title</TableHead>
						<TableHead class="underline">Authors</TableHead>
						<TableHead class="underline">Year</TableHead>
						<TableHead class="underline">Status</TableHead>
					</TableRow>
				</TableHeader>
				<TableBody>
					{#each documents as doc}
						{@const isExpanded = expandedRows.has(doc.id)}
						<TableRow class={isExpanded ? 'bg-muted/30' : ''}>
							<TableCell>
								<Button
									variant="ghost"
									size="icon"
									class="h-6 w-6"
									onclick={() => {
										const newSet = new Set(expandedRows);
										if (isExpanded) {
											newSet.delete(doc.id);
										} else {
											newSet.add(doc.id);
										}
										expandedRows = newSet;
									}}
								>
									{#if isExpanded}
										<ChevronDown class="h-4 w-4" />
									{:else}
										<ChevronRight class="h-4 w-4" />
									{/if}
								</Button>
							</TableCell>
							<TableCell>
								<div class="font-medium">{doc.title}</div>
							</TableCell>
							<TableCell>{doc.authors}</TableCell>
							<TableCell>{doc.year}</TableCell>
							<TableCell>
								<Badge
									variant={doc.statusRaw === 'failed'
										? 'destructive'
										: doc.statusRaw === 'pending'
											? 'secondary'
											: 'default'}
								>
									{doc.status}
								</Badge>
							</TableCell>
						</TableRow>
						{#if isExpanded}
							<TableRow class="bg-muted/30">
								<TableCell colspan={5}>
									<div class="relative">
										<div class="space-y-3 px-6 py-4 pr-12">
											{#if doc.error}
												<div>
													<div class="mb-1 text-sm font-medium text-destructive">Error</div>
													<div class="text-sm text-destructive">{doc.error}</div>
												</div>
											{/if}
											<div class="grid grid-cols-2 gap-4">
												{#if doc.pages}
													<div>
														<div class="mb-1 text-sm font-medium text-muted-foreground">Pages</div>
														<div class="text-sm">{doc.pages}</div>
													</div>
												{/if}
												{#if doc.chunks}
													<div>
														<div class="mb-1 text-sm font-medium text-muted-foreground">Chunks</div>
														<div class="text-sm">{doc.chunks}</div>
													</div>
												{/if}
											</div>
										</div>
										<Button
											variant="ghost"
											size="icon"
											class="absolute top-4 right-4 text-destructive hover:bg-destructive/10 hover:text-destructive"
											onclick={() => deleteDocument(doc.id)}
										>
											<Trash2 class="h-4 w-4" />
										</Button>
									</div>
								</TableCell>
							</TableRow>
						{/if}
					{/each}
				</TableBody>
			</Table>
		{/if}
	</div>
</div>
