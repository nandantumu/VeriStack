export type ServiceStatus = 'healthy' | 'unhealthy' | 'unknown';

// Service configuration with default URLs
export interface ServiceConfig {
    name: string;
    defaultUrl: string;
    healthPath: string;
    envVar?: string;
}

// Default service configurations
const SERVICE_CONFIGS: Record<string, ServiceConfig> = {
    API: {
        name: 'API',
        defaultUrl: 'http://localhost:8000',
        healthPath: '/health',
        envVar: 'VITE_API_URL'
    },
    Embed: {
        name: 'Embed',
        defaultUrl: 'http://localhost:8080',
        healthPath: '/health',
        envVar: 'VITE_EMBED_URL'
    },
    Ollama: {
        name: 'Ollama',
        defaultUrl: 'http://localhost:11434',
        healthPath: '/api/version',
        envVar: 'VITE_OLLAMA_URL'
    },
    Postgres: {
        name: 'Postgres',
        defaultUrl: 'http://postgres:5432',
        healthPath: '/health',
        envVar: 'VITE_POSTGRES_URL'
    },
    Qdrant: {
        name: 'Qdrant',
        defaultUrl: 'http://localhost:6333',
        healthPath: '/healthz',
        envVar: 'VITE_QDRANT_URL'
    }
};

/**
 * Checks if a service health endpoint is responding
 * @param healthUrl - Full URL to the health endpoint
 * @returns 'healthy' if the service responds with 200, 'unhealthy' otherwise
 */
async function checkServiceHealth(healthUrl: string): Promise<'healthy' | 'unhealthy'> {
    try {
        const response = await fetch(healthUrl, { signal: AbortSignal.timeout(5000) });
        return response.ok ? 'healthy' : 'unhealthy';
    } catch (error) {
        return 'unhealthy';
    }
}

/**
 * Checks a service's health endpoint
 * @param serviceName - Name of the service (API, Embed, Ollama, Postgres, Qdrant)
 * @param baseUrl - Optional base URL. If not provided, uses the service's default URL or env var
 * @returns 'healthy' or 'unhealthy'
 */
export async function checkService(
    serviceName: string,
    baseUrl?: string
): Promise<'healthy' | 'unhealthy'> {
    const config = SERVICE_CONFIGS[serviceName];
    if (!config) {
        console.error(`Unknown service: ${serviceName}`);
        return 'unhealthy';
    }

    const serviceUrl = baseUrl || import.meta.env[config.envVar || ''] || config.defaultUrl;
    const healthUrl = `${serviceUrl}${config.healthPath}`;

    return checkServiceHealth(healthUrl);
}
