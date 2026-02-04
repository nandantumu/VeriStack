<script lang="ts">
	import type { Document } from '$lib/api';
	import Card from './ui/card.svelte';
	import CardHeader from './ui/card-header.svelte';
	import CardTitle from './ui/card-title.svelte';
	import CardContent from './ui/card-content.svelte';
	import Badge from './ui/badge.svelte';
	import Button from './ui/button.svelte';
	import Input from './ui/input.svelte';
	import Dialog from './ui/dialog.svelte';
	import DialogContent from './ui/dialog-content.svelte';
	import DialogHeader from './ui/dialog-header.svelte';
	import DialogTitle from './ui/dialog-title.svelte';
	import DialogDescription from './ui/dialog-description.svelte';
	import Textarea from './ui/textarea.svelte';
	import Label from './ui/label.svelte';
	import Separator from './ui/separator.svelte';
	import {
		updateDocument,
		addDocumentTags,
		removeDocumentTags,
		deleteDocument
	} from '$lib/api';
	import { Edit, Tag, Trash2, X } from 'lucide-svelte';

	export let document: Document;
	export let onUpdate: (() => void) | undefined = undefined;

	let editing = false;
	let tagging = false;
	let deleting = false;

	let title = document.title || '';
	let authors = (document.authors || []).join(', ');
	let venue = document.venue || '';
	let pubMonth = document.publication_month?.toString() || '';
	let pubYear = document.publication_year?.toString() || '';
	let newTag = '';
	let currentTags = [...(document.tags || [])];

	$: {
		title = document.title || '';
		authors = (document.authors || []).join(', ');
		venue = document.venue || '';
		pubMonth = document.publication_month?.toString() || '';
		pubYear = document.publication_year?.toString() || '';
		currentTags = [...(document.tags || [])];
	}

	const statusEmoji: Record<string, string> = {
		pending: '⏳',
		processing: '🔄',
		indexed: '✅',
		failed: '❌'
	};

	async function handleUpdate() {
		const updateData: any = {};
		if (title) updateData.title = title;
		if (authors) updateData.authors = authors.split(',').map((a) => a.trim()).filter(Boolean);
		if (venue) updateData.venue = venue;
		if (pubMonth) updateData.publication_month = parseInt(pubMonth);
		if (pubYear) updateData.publication_year = parseInt(pubYear);

		const result = await updateDocument(document.id, updateData);
		if (result) {
			editing = false;
			onUpdate?.();
		}
	}

	async function handleAddTag() {
		if (!newTag.trim() || currentTags.includes(newTag.trim())) return;
		const result = await addDocumentTags(document.id, [newTag.trim()]);
		if (result) {
			currentTags = [...(result.tags || [])];
			newTag = '';
			onUpdate?.();
		}
	}

	async function handleRemoveTag(tag: string) {
		const result = await removeDocumentTags(document.id, [tag]);
		if (result) {
			currentTags = [...(result.tags || [])];
			onUpdate?.();
		}
	}

	async function handleDelete() {
		const success = await deleteDocument(document.id);
		if (success) {
			deleting = false;
			onUpdate?.();
		}
	}
</script>

<Card>
	<CardHeader>
		<CardTitle class="flex items-center gap-2">
			<span>{statusEmoji[document.status] || '❓'}</span>
			<span>{document.title || document.filename}</span>
		</CardTitle>
	</CardHeader>
	<CardContent class="space-y-4">
		<div class="space-y-1 text-sm">
			<div><strong>Filename:</strong> {document.filename}</div>
			<div><strong>Status:</strong> {document.status}</div>
			<div><strong>Pages:</strong> {document.page_count || 'N/A'}</div>
			{#if document.authors && document.authors.length > 0}
				<div><strong>Authors:</strong> {document.authors.join(', ')}</div>
			{/if}
			{#if document.venue}
				<div><strong>Venue:</strong> {document.venue}</div>
			{/if}
			{#if document.publication_year}
				<div>
					<strong>Published:</strong>
					{#if document.publication_month}
						{document.publication_month}/{document.publication_year}
					{:else}
						{document.publication_year}
					{/if}
				</div>
			{/if}
			{#if currentTags.length > 0}
				<div class="flex flex-wrap gap-2">
					<strong>Tags:</strong>
					{#each currentTags as tag}
						<Badge variant="secondary">{tag}</Badge>
					{/each}
				</div>
			{/if}
		</div>

		<Separator />

		<div class="flex flex-wrap gap-2">
			<Button variant="outline" size="sm" onclick={() => (editing = true)}>
				<Edit class="mr-2 h-4 w-4" />
				Edit Metadata
			</Button>
			<Button variant="outline" size="sm" onclick={() => (tagging = true)}>
				<Tag class="mr-2 h-4 w-4" />
				Manage Tags
			</Button>
			<Button variant="destructive" size="sm" onclick={() => (deleting = true)}>
				<Trash2 class="mr-2 h-4 w-4" />
				Delete
			</Button>
		</div>
	</CardContent>
</Card>

<!-- Edit Metadata Dialog -->
<Dialog bind:open={editing}>
	<DialogContent>
		<DialogHeader>
			<DialogTitle>Edit Metadata</DialogTitle>
			<DialogDescription>Update document metadata</DialogDescription>
		</DialogHeader>
		<div class="space-y-4">
			<div>
				<Label for="title">Title</Label>
				<Input id="title" bind:value={title} />
			</div>
			<div>
				<Label for="authors">Authors (comma-separated)</Label>
				<Input id="authors" bind:value={authors} />
			</div>
			<div>
				<Label for="venue">Venue</Label>
				<Input id="venue" bind:value={venue} />
			</div>
			<div class="grid grid-cols-2 gap-4">
				<div>
					<Label for="month">Month</Label>
					<Input
						id="month"
						type="number"
						min="1"
						max="12"
						bind:value={pubMonth}
						placeholder="1-12"
					/>
				</div>
				<div>
					<Label for="year">Year</Label>
					<Input
						id="year"
						type="number"
						min="1900"
						max="2100"
						bind:value={pubYear}
						placeholder="1900-2100"
					/>
				</div>
			</div>
			<div class="flex justify-end gap-2">
				<Button variant="outline" onclick={() => (editing = false)}>Cancel</Button>
				<Button onclick={handleUpdate}>Save</Button>
			</div>
		</div>
	</DialogContent>
</Dialog>

<!-- Manage Tags Dialog -->
<Dialog bind:open={tagging}>
	<DialogContent>
		<DialogHeader>
			<DialogTitle>Manage Tags</DialogTitle>
			<DialogDescription>Add or remove tags for this document</DialogDescription>
		</DialogHeader>
		<div class="space-y-4">
			<div class="flex gap-2">
				<Input
					placeholder="Enter tag name"
					bind:value={newTag}
					onkeydown={(e) => e.key === 'Enter' && handleAddTag()}
				/>
				<Button onclick={handleAddTag}>Add</Button>
			</div>
			{#if currentTags.length > 0}
				<div class="space-y-2">
					<Label>Current Tags</Label>
					<div class="flex flex-wrap gap-2">
						{#each currentTags as tag}
							<Badge variant="secondary" class="flex items-center gap-1">
								{tag}
								<button
									onclick={() => handleRemoveTag(tag)}
									class="ml-1 rounded-full hover:bg-destructive hover:text-destructive-foreground"
								>
									<X class="h-3 w-3" />
								</button>
							</Badge>
						{/each}
					</div>
				</div>
			{/if}
			<div class="flex justify-end">
				<Button variant="outline" onclick={() => (tagging = false)}>Close</Button>
			</div>
		</div>
	</DialogContent>
</Dialog>

<!-- Delete Confirmation Dialog -->
<Dialog bind:open={deleting}>
	<DialogContent>
		<DialogHeader>
			<DialogTitle>Delete Document</DialogTitle>
			<DialogDescription>
				Are you sure you want to delete "{document.title || document.filename}"? This action
				cannot be undone.
			</DialogDescription>
		</DialogHeader>
		<div class="flex justify-end gap-2">
			<Button variant="outline" onclick={() => (deleting = false)}>Cancel</Button>
			<Button variant="destructive" onclick={handleDelete}>Delete</Button>
		</div>
	</DialogContent>
</Dialog>
