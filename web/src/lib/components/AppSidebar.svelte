<script lang="ts">
	import * as Sidebar from '$lib/components/ui/sidebar';
	import { page } from '$app/stores';
	import { Circle } from '@lucide/svelte';
	import { checkService, type ServiceStatus } from '$lib/api/health';
	import { onMount } from 'svelte';

	let currentPath = $derived($page.url.pathname);

	type StatusType = 'healthy' | 'degraded' | 'unhealthy' | 'unknown';

	interface StatusItem {
		name: string;
		status: StatusType;
	}

	let statusItems = $state<StatusItem[]>([
		{ name: 'Ollama', status: 'unknown' },
		{ name: 'Postgres', status: 'unknown' },
		{ name: 'Qdrant', status: 'unknown' },
		{ name: 'Embed', status: 'unknown' },
		{ name: 'API', status: 'unknown' }
	]);

	async function checkHealth() {
		// Check all services directly in parallel
		const [ollamaStatus, postgresStatus, qdrantStatus, embedStatus, apiStatus] = await Promise.all([
			checkService('Ollama'),
			checkService('Postgres'),
			checkService('Qdrant'),
			checkService('Embed'),
			checkService('API')
		]);

		// Update all status items
		statusItems = statusItems.map((item) => {
			let serviceStatus: 'healthy' | 'unhealthy' | 'unknown' = 'unknown';

			switch (item.name) {
				case 'Ollama':
					serviceStatus = ollamaStatus === 'healthy' ? 'healthy' : 'unhealthy';
					break;
				case 'Postgres':
					serviceStatus = postgresStatus === 'healthy' ? 'healthy' : 'unhealthy';
					break;
				case 'Qdrant':
					serviceStatus = qdrantStatus === 'healthy' ? 'healthy' : 'unhealthy';
					break;
				case 'Embed':
					serviceStatus = embedStatus === 'healthy' ? 'healthy' : 'unhealthy';
					break;
				case 'API':
					serviceStatus = apiStatus === 'healthy' ? 'healthy' : 'unhealthy';
					break;
			}

			return { ...item, status: serviceStatus };
		});
	}

	onMount(() => {
		// Initial health check
		checkHealth();

		// Poll health endpoint every 10 seconds
		const interval = setInterval(checkHealth, 10000);

		return () => {
			clearInterval(interval);
		};
	});

	function getStatusColor(status: StatusType): string {
		switch (status) {
			case 'healthy':
				return 'text-muted-foreground';
			case 'degraded':
				return 'text-amber-500';
			case 'unhealthy':
				return 'text-destructive';
			case 'unknown':
				return 'text-muted-foreground';
			default:
				return 'text-muted-foreground';
		}
	}

	function getStatusIndicator(status: StatusType): string {
		switch (status) {
			case 'healthy':
				return 'bg-muted-foreground';
			case 'degraded':
				return 'bg-amber-500';
			case 'unhealthy':
				return 'bg-destructive';
			case 'unknown':
				return 'bg-muted-foreground';
			default:
				return 'bg-muted-foreground';
		}
	}
</script>

<Sidebar.Root>
	<Sidebar.Header>
		<div class="flex items-center gap-2 px-2 py-4">
			<Sidebar.Trigger class="md:hidden" />
			<Circle class="h-5 w-5" />
			<span class="font-semibold">VeriStack</span>
		</div>
	</Sidebar.Header>
	<Sidebar.Content>
		<Sidebar.Group>
			<Sidebar.Menu>
				<Sidebar.MenuItem>
					<Sidebar.MenuButton tooltipContent="Documents" isActive={currentPath === '/documents'}>
						{#snippet child({ props })}
							<a href="/documents" {...props}>
								<span>Documents</span>
							</a>
						{/snippet}
					</Sidebar.MenuButton>
				</Sidebar.MenuItem>
				<Sidebar.MenuItem>
					<Sidebar.MenuButton tooltipContent="Chat" isActive={currentPath === '/chat'}>
						{#snippet child({ props })}
							<a href="/chat" {...props}>
								<span>Chat</span>
							</a>
						{/snippet}
					</Sidebar.MenuButton>
				</Sidebar.MenuItem>
			</Sidebar.Menu>
		</Sidebar.Group>
	</Sidebar.Content>
	<Sidebar.Footer>
		<Sidebar.Group>
			<div class="space-y-2 px-2 py-1">
				{#each statusItems as item}
					<div class="flex items-center gap-2 text-sm">
						<div class="h-2 w-2 rounded-full {getStatusIndicator(item.status)}"></div>
						<span class="font-medium {getStatusColor(item.status)}">{item.name}</span>
					</div>
				{/each}
			</div>
		</Sidebar.Group>
	</Sidebar.Footer>
	<Sidebar.Rail />
</Sidebar.Root>
