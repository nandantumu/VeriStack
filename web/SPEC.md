# VeriStack Web Interface

A web interface for VeriStack that enables users to upload PDF documents, chat with their documents using an LLM, and manage their document library.

## Core Functions

### 1. Chat Interface

Query your documents using natural language.

#### Features:
- **Dual Chat Modes**:
  - **Standard RAG**: Direct question answering from your documents
  - **Agentic RAG**: Advanced mode with query planning and iterative retrieval
    - Automatic query planning and strategy selection
    - Multi-step retrieval with query refinement
    - Status updates showing the agent's workflow

- **Responses**: Get answers to questions about your documents
- **Model Thinking**: View the model's reasoning process (when available)
- **Source Citations**: See which documents and page ranges were used to generate each response
- **Chat History**: Maintains conversation context across multiple queries

### 2. Document Management

Manage your document library with metadata editing and organization.

#### Document Upload:
- **PDF Upload**: Upload PDF files
- **Automatic Processing**: Documents are automatically processed after upload
- **Status Tracking**: View document processing status (pending, processing, indexed, failed)
- **Page Count**: See the number of pages in each document

#### Document Browsing & Filtering:
- **Search**: Search documents by title, filename, or venue
- **Tag Filtering**: Filter documents by tags
- **Year Filtering**: Filter documents by publication year
- **Document List**: View all uploaded documents with their status

#### Metadata Management:
- **Edit Metadata**: Update document information including:
  - Title
  - Authors
  - Venue/publication venue
  - Publication date (month and year)

#### Tag Management:
- **Add Tags**: Add custom tags to organize documents
- **Remove Tags**: Remove tags from documents
- **Tag Display**: View all tags associated with each document

#### Document Deletion:
- **Delete Documents**: Remove documents from the system

### 3. User Interface

- **Sidebar Navigation**: Quick access to document upload and document list
- **Page Navigation**: Two main pages:
  - **💬 Chat**: Main chat interface
  - **📚 Manage Documents**: Document management interface
- **Status Indicators**: Visual indicators for document processing states
- **Expandable Sections**: Collapsible sections for thinking process and source citations
