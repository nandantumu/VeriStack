<script lang="ts">
	import { Input } from '$lib/components/ui/input';
	import { Textarea } from '$lib/components/ui/textarea';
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
	import { Progress } from '$lib/components/ui/progress';
	import {
		X,
		ChevronDown,
		ChevronRight,
		Trash2,
		Loader2,
		Upload,
		Edit2,
		Save,
		X as XIcon,
		Plus
	} from '@lucide/svelte';
	import PageHeader from '$lib/components/PageHeader.svelte';
	import {
		getDocuments,
		deleteDocument as deleteDocumentApi,
		uploadDocument,
		updateDocument,
		addDocumentTags,
		removeDocumentTags,
		getDocumentProgress,
		type Document,
		type ProgressInfo
	} from '$lib/api/documents';
	import { onMount, onDestroy } from 'svelte';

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
		original: Document; // Store original document data for expanded view
	}

	let documents = $state<DisplayDocument[]>([]);
	let loading = $state(false);
	let error = $state<string | null>(null);
	let searchQuery = $state('');
	let expandedRows = $state<Set<string | number>>(new Set());
	let searchTimeout: ReturnType<typeof setTimeout> | null = null;
	let editingRows = $state<Set<string | number>>(new Set());
	let editingTags = $state<Set<string | number>>(new Set());

	// Edit state for each document
	let editValues = $state<
		Record<
			string | number,
			{
				title: string;
				authors: string;
				venue: string;
				publication_month: string;
				publication_year: string;
			}
		>
	>({});

	// Tag management state
	let newTagInputs = $state<Record<string | number, string>>({});

	// Upload state
	let uploading = $state(false);
	let uploadError = $state<string | null>(null);
	let isDragging = $state(false);
	let fileInput: HTMLInputElement | null = null;

	// Progress tracking state
	type ProcessingState = ProgressInfo;
	let processingDocuments = $state<Map<string | number, ProcessingState>>(new Map());
	let progressPollIntervals = $state<Map<string | number, ReturnType<typeof setInterval>>>(
		new Map()
	);

	function upsertProcessingDocument(documentId: string | number, update: Partial<ProcessingState>) {
		const existing = processingDocuments.get(documentId) ?? {};
		const merged = { ...existing, ...update } as ProcessingState;
		const newMap = new Map(processingDocuments);
		newMap.set(documentId, merged);
		processingDocuments = newMap;
	}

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
			error: doc.status === 'failed' ? 'Document processing failed' : null,
			original: doc // Store original document for expanded view
		};
	}

	async function loadDocuments() {
		loading = true;
		error = null;
		try {
			const filters = searchQuery ? { search: searchQuery } : undefined;
			const apiDocs = await getDocuments(filters);
			documents = apiDocs.map(transformDocument);

			// Start tracking progress for any pending or processing documents
			for (const doc of apiDocs) {
				if (doc.status === 'pending' || doc.status === 'processing') {
					// Check if we're already tracking this document
					if (!progressPollIntervals.has(doc.id)) {
						// Initialize progress tracking
						startProgressPolling(doc.id);
					}
				} else if (doc.status === 'indexed' || doc.status === 'failed') {
					// Stop tracking completed/failed documents
					stopProgressPolling(doc.id);
				}
			}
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

	// Progress polling
	function startProgressPolling(documentId: string | number) {
		// Clear any existing interval for this document
		const existing = progressPollIntervals.get(documentId);
		if (existing) {
			clearInterval(existing);
		}

		// Fetch initial progress immediately
		getDocumentProgress(documentId)
			.then((progress) => {
				upsertProcessingDocument(documentId, progress);
				// If already completed, don't start polling
				if (
					progress.stage === 'completed' ||
					progress.stage === 'failed' ||
					progress.stage === 'indexed'
				) {
					return;
				}
			})
			.catch((err) => {
				console.error(`Error fetching initial progress for document ${documentId}:`, err);
				// Still set a pending state so user sees something
				upsertProcessingDocument(documentId, {
					stage: 'pending',
					progress: 0.0,
					message: 'Waiting to start processing'
				});
			});

		// Start polling
		const interval = setInterval(async () => {
			try {
				// If the document is no longer pending/processing, stop polling.
				// This avoids extra API calls once the status is already finalized.
				const doc = documents.find((d) => d.id === documentId);
				if (doc && doc.statusRaw !== 'pending' && doc.statusRaw !== 'processing') {
					clearInterval(interval);
					progressPollIntervals.delete(documentId);

					const updatedMap = new Map(processingDocuments);
					updatedMap.delete(documentId);
					processingDocuments = updatedMap;
					return;
				}

				const progress = await getDocumentProgress(documentId);
				upsertProcessingDocument(documentId, progress);

				// Stop polling if completed or failed
				if (
					progress.stage === 'completed' ||
					progress.stage === 'failed' ||
					progress.stage === 'indexed'
				) {
					clearInterval(interval);
					progressPollIntervals.delete(documentId);
					// Reload documents to get updated status
					await loadDocuments();
					// Remove from processing after a delay
					setTimeout(() => {
						const updatedMap = new Map(processingDocuments);
						updatedMap.delete(documentId);
						processingDocuments = updatedMap;
					}, 3000);
				}
			} catch (err) {
				console.error(`Error fetching progress for document ${documentId}:`, err);
				// Don't stop polling on error, might be temporary
			}
		}, 1000); // Poll every second

		progressPollIntervals.set(documentId, interval);
	}

	function stopProgressPolling(documentId: string | number) {
		const interval = progressPollIntervals.get(documentId);
		if (interval) {
			clearInterval(interval);
			progressPollIntervals.delete(documentId);
		}
		processingDocuments.delete(documentId);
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
			const document = await uploadDocument(file);
			const displayTitle = document.title || document.filename || file.name;
			// Start tracking progress
			upsertProcessingDocument(document.id, {
				stage: 'pending',
				progress: 0.0,
				message: 'Waiting to start processing',
				filename: document.filename || file.name,
				title: displayTitle
			});
			startProgressPolling(document.id);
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

	// Edit functions
	function startEditing(docId: string | number, orig: Document) {
		editingRows = new Set(editingRows).add(docId);
		editValues = {
			...editValues,
			[docId]: {
				title: orig.title || '',
				authors: Array.isArray(orig.authors) ? orig.authors.join(', ') : orig.authors || '',
				venue: orig.venue || '',
				publication_month: orig.publication_month?.toString() || '',
				publication_year: orig.publication_year?.toString() || ''
			}
		};
	}

	function cancelEditing(docId: string | number) {
		const newSet = new Set(editingRows);
		newSet.delete(docId);
		editingRows = newSet;
		const newValues = { ...editValues };
		delete newValues[docId];
		editValues = newValues;
	}

	async function saveEditing(docId: string | number) {
		const values = editValues[docId];
		if (!values) return;

		const updateData: Partial<Document> = {};

		if (values.title) updateData.title = values.title;
		if (values.authors) {
			updateData.authors = values.authors
				.split(',')
				.map((a) => a.trim())
				.filter((a) => a);
		}
		if (values.venue) updateData.venue = values.venue;
		if (values.publication_month) {
			updateData.publication_month = parseInt(values.publication_month);
		}
		if (values.publication_year) {
			updateData.publication_year = parseInt(values.publication_year);
		}

		try {
			await updateDocument(docId, updateData);
			await loadDocuments(); // Reload to get updated data
			cancelEditing(docId);
		} catch (err) {
			error = err instanceof Error ? err.message : 'Failed to update document';
			console.error('Error updating document:', err);
		}
	}

	function toggleTagEditing(docId: string | number) {
		if (editingTags.has(docId)) {
			const newSet = new Set(editingTags);
			newSet.delete(docId);
			editingTags = newSet;
			const newInputs = { ...newTagInputs };
			delete newInputs[docId];
			newTagInputs = newInputs;
		} else {
			editingTags = new Set(editingTags).add(docId);
			if (!newTagInputs[docId]) {
				newTagInputs = { ...newTagInputs, [docId]: '' };
			}
		}
	}

	async function addTag(docId: string | number) {
		const tag = newTagInputs[docId]?.trim();
		if (!tag) return;

		try {
			await addDocumentTags(docId, [tag]);
			newTagInputs[docId] = '';
			await loadDocuments(); // Reload to get updated tags
		} catch (err) {
			error = err instanceof Error ? err.message : 'Failed to add tag';
			console.error('Error adding tag:', err);
		}
	}

	async function removeTag(docId: string | number, tag: string) {
		try {
			await removeDocumentTags(docId, [tag]);
			await loadDocuments(); // Reload to get updated tags
		} catch (err) {
			error = err instanceof Error ? err.message : 'Failed to remove tag';
			console.error('Error removing tag:', err);
		}
	}

	onMount(() => {
		loadDocuments();
	});

	// Cleanup intervals on unmount
	onDestroy(() => {
		for (const interval of progressPollIntervals.values()) {
			clearInterval(interval);
		}
		progressPollIntervals.clear();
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

			<!-- Progress indicators for processing documents -->
			{#if processingDocuments.size > 0}
				<div class="space-y-2 px-4 pb-4">
					{#each Array.from(processingDocuments.entries()) as [docId, progress]}
						{@const stageLabels = {
							parsing: 'Parsing document',
							chunking: 'Chunking document',
							embedding: 'Embedding chunks',
							completed: 'Completed',
							failed: 'Failed',
							pending: 'Waiting to start'
						}}
						{@const stageLabel =
							stageLabels[progress.stage as keyof typeof stageLabels] || progress.stage}
						{@const linkedDoc = documents.find((d) => d.id === docId)}
						{@const displayName =
							progress.title ||
							progress.filename ||
							linkedDoc?.title ||
							linkedDoc?.original.filename ||
							`Document ${docId}`}
						<div class="rounded-lg border bg-card p-3">
							{#if displayName}
								<div class="mb-1 flex items-center justify-between gap-2">
									<span class="truncate text-sm font-semibold" title={displayName}>
										{displayName}
									</span>
								</div>
							{/if}
							<div class="mb-2 flex items-center justify-between">
								<span class="text-sm font-medium">{stageLabel}</span>
								<span class="text-xs text-muted-foreground">
									{Math.round(progress.progress * 100)}%
									{#if progress.current !== undefined && progress.total !== undefined}
										({progress.current}/{progress.total})
									{/if}
								</span>
							</div>
							<div class="mb-1">
								<Progress
									value={progress.progress * 100}
									max={100}
									class={progress.stage === 'failed'
										? 'bg-destructive/20 [&_[data-slot="progress-indicator"]]:bg-destructive'
										: progress.stage === 'completed'
											? 'bg-green-500/20 [&_[data-slot="progress-indicator"]]:bg-green-500'
											: ''}
								/>
							</div>
							{#if progress.message}
								<p class="text-xs text-muted-foreground">{progress.message}</p>
							{/if}
							{#if progress.error}
								<p class="mt-1 text-xs text-destructive">{progress.error}</p>
							{/if}
						</div>
					{/each}
				</div>
			{/if}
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
						<TableHead class="w-24 underline">Year</TableHead>
						<TableHead class="w-28 underline">Status</TableHead>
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
							<TableCell class="max-w-xs">
								<div class="truncate font-medium" title={doc.title}>{doc.title}</div>
							</TableCell>
							<TableCell class="max-w-xs">
								<div class="truncate" title={doc.authors}>{doc.authors}</div>
							</TableCell>
							<TableCell class="whitespace-nowrap">{doc.year}</TableCell>
							<TableCell>
								{@const progress = processingDocuments.get(doc.id)}
								{#if doc.statusRaw === 'pending' || doc.statusRaw === 'processing'}
									<div class="w-32 space-y-1">
										<div
											class="flex items-center justify-between text-[11px] text-muted-foreground"
										>
											<span>
												{#if progress?.stage}
													{progress.stage.charAt(0).toUpperCase() + progress.stage.slice(1)}
												{:else}
													Queued
												{/if}
											</span>
											<span>
												{progress ? `${Math.round(progress.progress * 100)}%` : '…'}
											</span>
										</div>
										<Progress value={(progress?.progress ?? 0) * 100} max={100} class="h-1.5" />
										{#if progress?.message}
											<p class="truncate text-[11px] text-muted-foreground">{progress.message}</p>
										{/if}
									</div>
								{:else}
									<Badge variant={doc.statusRaw === 'failed' ? 'destructive' : 'default'}>
										{doc.status}
									</Badge>
								{/if}
							</TableCell>
						</TableRow>
						{#if isExpanded}
							{@const orig = doc.original}
							<TableRow class="bg-muted/30">
								<TableCell colspan={5} class="max-w-0">
									{@const isEditing = editingRows.has(doc.id)}
									{@const editVals = editValues[doc.id] || {
										title: '',
										authors: '',
										venue: '',
										publication_month: '',
										publication_year: ''
									}}
									<div class="relative max-w-full overflow-hidden">
										<div class="space-y-3 px-6 py-4 pr-12">
											{#if isEditing}
												<!-- Edit Mode -->
												<div class="min-w-0">
													<div class="mb-1 text-sm font-medium text-muted-foreground">Title</div>
													<Input
														bind:value={editVals.title}
														placeholder="Enter title"
														class="w-full"
													/>
												</div>
												<div class="min-w-0">
													<div class="mb-1 text-sm font-medium text-muted-foreground">Filename</div>
													<div class="text-sm text-wrap text-muted-foreground">
														{orig.filename || 'N/A'}
													</div>
												</div>
												<div class="min-w-0">
													<div class="mb-1 text-sm font-medium text-muted-foreground">
														Authors (comma-separated)
													</div>
													<Input
														bind:value={editVals.authors}
														placeholder="e.g., John Doe, Jane Smith"
														class="w-full"
													/>
												</div>
												<div class="grid grid-cols-2 gap-4">
													<div>
														<div class="mb-1 text-sm font-medium text-muted-foreground">Venue</div>
														<Input
															bind:value={editVals.venue}
															placeholder="Enter venue"
															class="w-full"
														/>
													</div>
													<div>
														<div class="mb-1 text-sm font-medium text-muted-foreground">
															Publication Month
														</div>
														<Input
															type="number"
															bind:value={editVals.publication_month}
															placeholder="1-12"
															min="1"
															max="12"
															class="w-full"
														/>
													</div>
													<div>
														<div class="mb-1 text-sm font-medium text-muted-foreground">
															Publication Year
														</div>
														<Input
															type="number"
															bind:value={editVals.publication_year}
															placeholder="e.g., 2024"
															min="1900"
															max="2100"
															class="w-full"
														/>
													</div>
													<div>
														<div class="mb-1 text-sm font-medium text-muted-foreground">Status</div>
														<div class="text-sm">{doc.status}</div>
													</div>
												</div>
												<div class="flex gap-2 pt-2">
													<Button size="sm" onclick={() => saveEditing(doc.id)}>
														<Save class="mr-2 h-4 w-4" />
														Save
													</Button>
													<Button size="sm" variant="outline" onclick={() => cancelEditing(doc.id)}>
														<XIcon class="mr-2 h-4 w-4" />
														Cancel
													</Button>
												</div>
											{:else}
												<!-- Display Mode -->
												<div class="flex items-start justify-between">
													<div class="flex-1 space-y-3">
														<div class="min-w-0">
															<div class="mb-1 text-sm font-medium text-muted-foreground">
																Title
															</div>
															<div class="text-sm font-medium text-wrap">{orig.title || 'N/A'}</div>
														</div>
														<div class="min-w-0">
															<div class="mb-1 text-sm font-medium text-muted-foreground">
																Filename
															</div>
															<div class="text-sm text-wrap">{orig.filename || 'N/A'}</div>
														</div>
														<div class="min-w-0">
															<div class="mb-1 text-sm font-medium text-muted-foreground">
																Authors
															</div>
															<div class="text-sm text-wrap">
																{#if orig.authors}
																	{#if Array.isArray(orig.authors)}
																		{orig.authors.join(', ') || 'N/A'}
																	{:else}
																		{orig.authors || 'N/A'}
																	{/if}
																{:else}
																	N/A
																{/if}
															</div>
														</div>
														<div class="grid grid-cols-2 gap-4">
															<div>
																<div class="mb-1 text-sm font-medium text-muted-foreground">
																	Venue
																</div>
																<div class="text-sm">{orig.venue || 'N/A'}</div>
															</div>
															<div>
																<div class="mb-1 text-sm font-medium text-muted-foreground">
																	Publication Date
																</div>
																<div class="text-sm">
																	{#if orig.publication_year}
																		{#if orig.publication_month}
																			{orig.publication_month}/{orig.publication_year}
																		{:else}
																			{orig.publication_year}
																		{/if}
																	{:else}
																		N/A
																	{/if}
																</div>
															</div>
															<div>
																<div class="mb-1 text-sm font-medium text-muted-foreground">
																	Status
																</div>
																<div class="text-sm">{doc.status}</div>
															</div>
															{#if doc.pages}
																<div>
																	<div class="mb-1 text-sm font-medium text-muted-foreground">
																		Pages
																	</div>
																	<div class="text-sm">{doc.pages}</div>
																</div>
															{/if}
														</div>
													</div>
													<Button
														variant="ghost"
														size="sm"
														class="ml-4"
														onclick={() => startEditing(doc.id, orig)}
													>
														<Edit2 class="mr-2 h-4 w-4" />
														Edit
													</Button>
												</div>
											{/if}

											<!-- Tags Section -->
											<div class="border-t pt-3">
												<div class="mb-2 flex items-center justify-between">
													<div class="text-sm font-medium text-muted-foreground">Tags</div>
													{#if !editingTags.has(doc.id)}
														<Button
															variant="ghost"
															size="sm"
															onclick={() => toggleTagEditing(doc.id)}
														>
															<Edit2 class="mr-2 h-4 w-4" />
															Manage Tags
														</Button>
													{/if}
												</div>
												{#if editingTags.has(doc.id)}
													<div class="space-y-2">
														<div class="flex gap-2">
															<Input
																bind:value={newTagInputs[doc.id]}
																placeholder="Enter tag name"
																class="flex-1"
																onkeydown={(e) => {
																	if (e.key === 'Enter') {
																		e.preventDefault();
																		addTag(doc.id);
																	}
																}}
															/>
															<Button size="sm" onclick={() => addTag(doc.id)}>
																<Plus class="h-4 w-4" />
															</Button>
															<Button
																size="sm"
																variant="outline"
																onclick={() => toggleTagEditing(doc.id)}
															>
																<XIcon class="h-4 w-4" />
															</Button>
														</div>
														{#if orig.tags && orig.tags.length > 0}
															<div class="flex flex-wrap gap-1">
																{#each orig.tags as tag}
																	<Badge variant="secondary" class="text-xs">
																		{tag}
																		<Button
																			variant="ghost"
																			size="icon"
																			class="ml-1 h-4 w-4 p-0 hover:bg-destructive/10"
																			onclick={() => removeTag(doc.id, tag)}
																		>
																			<X class="h-3 w-3" />
																		</Button>
																	</Badge>
																{/each}
															</div>
														{/if}
													</div>
												{:else if orig.tags && orig.tags.length > 0}
													<div class="flex flex-wrap gap-1">
														{#each orig.tags as tag}
															<Badge variant="secondary" class="text-xs">{tag}</Badge>
														{/each}
													</div>
												{:else}
													<div class="text-sm text-muted-foreground">None</div>
												{/if}
											</div>

											{#if doc.error}
												<div>
													<div class="mb-1 text-sm font-medium text-destructive">Error</div>
													<div class="text-sm text-destructive">{doc.error}</div>
												</div>
											{/if}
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
