FROM node:20-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy package files
COPY package*.json ./

# Install dependencies
RUN npm ci

# Copy the rest of the application (this will be overridden by bind mount in dev)
COPY . .

# Expose port (Vite dev server default is 5173, but we'll use 8501 to match docker-compose)
EXPOSE 8501

# Run dev server (host and port configured in vite.config.ts)
CMD ["npm", "run", "dev"]
