<script lang="ts">
	import { uploadPdf } from '$lib/api';
	import { onMount, onDestroy } from 'svelte';
	import { browser } from '$app/environment';
	import Button from './ui/button.svelte';
	import Alert from './ui/alert.svelte';
	import AlertDescription from './ui/alert-description.svelte';
	import { Upload, CheckCircle2, AlertCircle } from 'lucide-svelte';

	let uploading = false;
	let uploadSuccess = false;
	let uploadError: string | null = null;
	let fileInput: HTMLInputElement | null = null;
	let selectedFile: File | null = null;
	let fileCheckCounter = 0;
	let rafId: number | null = null;

	function handleFileChange(event: Event) {
		const target = event.target as HTMLInputElement;
		if (target?.files && target.files.length > 0) {
			selectedFile = target.files[0];
		} else {
			selectedFile = null;
		}
		fileCheckCounter++; // Trigger reactivity
	}

	function checkFiles() {
		fileCheckCounter++;
		rafId = requestAnimationFrame(checkFiles);
	}

	// Set up continuous checking for files (helps with test compatibility)
	onMount(() => {
		rafId = requestAnimationFrame(checkFiles);
	});

	onDestroy(() => {
		if (rafId !== null) {
			cancelAnimationFrame(rafId);
		}
	});

	// Reactive statement to check if files are available
	// fileCheckCounter forces re-evaluation
	// Check both selectedFile, fileInput.files, and by ID for maximum compatibility
	$: {
		fileCheckCounter; // Reference to trigger reactivity
		if (browser) {
			const inputById = document.getElementById('pdf-upload') as HTMLInputElement;
			hasFile = selectedFile !== null || 
			          (fileInput?.files && fileInput.files.length > 0) ||
			          (inputById?.files && inputById.files.length > 0);
		} else {
			hasFile = false;
		}
	}
	let hasFile = false;

	async function handleUpload() {
		// Check selectedFile first, then fallback to fileInput.files, then by ID
		let file = selectedFile;
		if (!file && fileInput?.files && fileInput.files.length > 0) {
			file = fileInput.files[0];
		}
		if (!file) {
			const inputById = document.getElementById('pdf-upload') as HTMLInputElement;
			if (inputById) {
				// Try accessing files property in multiple ways
				if ((inputById as any).files && (inputById as any).files.length > 0) {
					file = (inputById as any).files[0];
				} else if (inputById.files && inputById.files.length > 0) {
					file = inputById.files[0];
				}
			}
		}
		if (!file) return;
		if (!file.name.endsWith('.pdf')) {
			uploadError = 'Only PDF files are supported';
			return;
		}

		uploading = true;
		uploadSuccess = false;
		uploadError = null;

		try {
			await uploadPdf(file);
			uploadSuccess = true;
			uploadError = null;
			if (fileInput) fileInput.value = '';
			selectedFile = null;
			setTimeout(() => {
				uploadSuccess = false;
				window.dispatchEvent(new CustomEvent('document-uploaded'));
			}, 3000);
		} catch (error) {
			uploadError = error instanceof Error ? error.message : 'Upload failed';
			uploadSuccess = false;
		} finally {
			uploading = false;
		}
	}
</script>

<div class="space-y-4">
	<div class="space-y-2">
		<label for="pdf-upload" class="text-sm font-medium">Upload PDF</label>
		<input
			id="pdf-upload"
			type="file"
			accept=".pdf"
			bind:this={fileInput}
			disabled={uploading}
			class="cursor-pointer flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background file:border-0 file:bg-transparent file:text-sm file:font-medium placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
			on:change={handleFileChange}
		/>
	</div>

	<Button onclick={handleUpload} disabled={uploading} class="w-full">
		{#if uploading}
			Uploading...
		{:else}
			<Upload class="mr-2 h-4 w-4" />
			Upload
		{/if}
	</Button>

	{#if uploadSuccess}
		<Alert variant="default" class="bg-green-50 border-green-200">
			<CheckCircle2 class="h-4 w-4 text-green-600" />
			<AlertDescription class="text-green-800">
				PDF uploaded successfully! The document is being indexed and will be available shortly.
			</AlertDescription>
		</Alert>
	{/if}

	{#if uploadError}
		<Alert variant="destructive">
			<AlertCircle class="h-4 w-4" />
			<AlertDescription>{uploadError}</AlertDescription>
		</Alert>
	{/if}
</div>
