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
	import { X, ChevronDown, ChevronRight, Trash2 } from '@lucide/svelte';
	import PageHeader from '$lib/components/PageHeader.svelte';

	// Sample document data for visual shell
	let documents = $state([
		{
			id: 1,
			title: 'Adapt NC',
			authors: 'R. Tumu',
			year: '2026',
			status: 'Pending',
			pages: '32 pages',
			chunks: '40 chunks',
			error: null
		},
		{
			id: 2,
			title: 'Theoretical Foundations',
			authors: 'J. Shmit',
			year: '1947',
			status: 'Failed',
			pages: '26 pages',
			chunks: '40 chunks',
			error: 'Error message.'
		}
	]);

	let searchQuery = $state('');
	let expandedRows = $state<Set<number>>(new Set());

	function deleteDocument(id: number) {
		documents = documents.filter((doc) => doc.id !== id);
		// Also remove from expanded rows if it was expanded
		const newSet = new Set(expandedRows);
		newSet.delete(id);
		expandedRows = newSet;
	}
</script>

<div class="flex h-screen flex-col">
	<PageHeader title="Documents" />
	<!-- Search Bar -->
	<div class="p-4">
		<div class="relative">
			<Input
				type="text"
				placeholder="Search / Filter"
				bind:value={searchQuery}
				class="w-full pr-10"
			/>
			{#if searchQuery}
				<Button
					variant="ghost"
					size="icon"
					class="absolute top-1/2 right-1 h-7 w-7 -translate-y-1/2"
					onclick={() => (searchQuery = '')}
				>
					<X class="h-4 w-4" />
				</Button>
			{/if}
		</div>
	</div>

	<!-- Document Table -->
	<div class="flex-1 overflow-auto p-4">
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
								variant={doc.status === 'Failed'
									? 'destructive'
									: doc.status === 'Pending'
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
	</div>
</div>
