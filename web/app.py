"""Streamlit web UI for VeriStack."""

import os
import streamlit as st
import requests
from typing import List, Dict, Optional

# Configuration
API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(
    page_title="VeriStack - Self-Hosted RAG",
    page_icon="📚",
    layout="wide"
)

st.title("📚 VeriStack - Self-Hosted RAG Stack")
st.markdown("Upload PDFs and chat with your documents using a self-hosted LLM.")

# Page navigation
page = st.sidebar.selectbox("Navigation", ["💬 Chat", "📚 Manage Documents"])


# Initialize session state
if "messages" not in st.session_state:
    st.session_state.messages = []
if "sources" not in st.session_state:
    st.session_state.sodurces = []
if "agentic_mode" not in st.session_state:
    st.session_state.agentic_mode = False


def check_api_health():
    """Check if API is available."""
    try:
        response = requests.get(f"{API_URL}/health", timeout=5)
        return response.status_code == 200
    except Exception:
        return False


def upload_pdf(file) -> Dict:
    """Upload a PDF file."""
    try:
        files = {"file": (file.name, file.read(), "application/pdf")}
        response = requests.post(f"{API_URL}/upload", files=files, timeout=60)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        st.error(f"Upload failed: {str(e)}")
        return {}


def get_documents(tag: Optional[str] = None, venue: Optional[str] = None, year: Optional[int] = None, search: Optional[str] = None) -> List[Dict]:
    """Get list of uploaded documents with optional filtering."""
    try:
        params = {}
        if tag:
            params["tag"] = tag
        if venue:
            params["venue"] = venue
        if year:
            params["year"] = year
        if search:
            params["search"] = search
        
        response = requests.get(f"{API_URL}/documents", params=params, timeout=5)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        st.error(f"Failed to fetch documents: {str(e)}")
        return []


def get_document(document_id: str) -> Dict:
    """Get a specific document by ID."""
    try:
        response = requests.get(f"{API_URL}/documents/{document_id}", timeout=5)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        st.error(f"Failed to fetch document: {str(e)}")
        return {}


def update_document(document_id: str, update_data: Dict) -> Dict:
    """Update document metadata."""
    try:
        response = requests.put(f"{API_URL}/documents/{document_id}", json=update_data, timeout=10)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        st.error(f"Failed to update document: {str(e)}")
        return {}


def update_document_tags(document_id: str, tags: List[str]) -> Dict:
    """Update document tags."""
    try:
        response = requests.put(f"{API_URL}/documents/{document_id}/tags", json={"tags": tags}, timeout=10)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        st.error(f"Failed to update tags: {str(e)}")
        return {}


def add_document_tags(document_id: str, tags: List[str]) -> Dict:
    """Add tags to a document."""
    try:
        response = requests.post(f"{API_URL}/documents/{document_id}/tags/add", json={"tags": tags}, timeout=10)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        st.error(f"Failed to add tags: {str(e)}")
        return {}


def remove_document_tags(document_id: str, tags: List[str]) -> Dict:
    """Remove tags from a document."""
    try:
        response = requests.delete(f"{API_URL}/documents/{document_id}/tags/remove", json={"tags": tags}, timeout=10)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        st.error(f"Failed to remove tags: {str(e)}")
        return {}


def delete_document(document_id: str) -> bool:
    """Delete a document."""
    try:
        response = requests.delete(f"{API_URL}/documents/{document_id}", timeout=10)
        response.raise_for_status()
        return True
    except Exception as e:
        st.error(f"Failed to delete document: {str(e)}")
        return False


def chat_stream(query: str, agentic: bool = False):
    """Stream chat response. Yields tuples of (type, content) where type is 'thinking', 'response', or 'sources'."""
    try:
        endpoint = f"{API_URL}/chat/agentic" if agentic else f"{API_URL}/chat/stream"
        response = requests.post(
            endpoint,
            json={"message": query},
            stream=True,
            timeout=300
        )
        response.raise_for_status()
        
        sources = None
        
        for line in response.iter_lines():
            if line:
                line_str = line.decode('utf-8')
                import json
                
                # Check if this is JSON (sources, thinking, or agentic events)
                if line_str.startswith('{'):
                    try:
                        data = json.loads(line_str)
                        
                        if agentic:
                            # Handle agentic RAG events
                            event_type = data.get("type")
                            if event_type == "planning":
                                yield ("planning", data)
                            elif event_type == "retrieval":
                                yield ("retrieval", data)
                            elif event_type == "decision":
                                yield ("decision", data)
                            elif event_type == "thinking":
                                yield ("thinking", data.get("content", ""))
                            elif event_type == "synthesis":
                                # Synthesis can be status or content
                                if "status" in data:
                                    yield ("synthesis_status", data.get("status"))
                                # If it's content, it will come as a non-JSON line
                            elif event_type == "sources":
                                sources = data
                                yield ("sources", data)
                        else:
                            # Regular RAG mode
                            if "sources" in data:
                                sources = data
                                yield ("sources", data)
                            elif data.get("type") == "thinking":
                                yield ("thinking", data.get("content", ""))
                    except:
                        # Not valid JSON, treat as regular response
                        yield ("response", line_str)
                else:
                    # Regular response content (for both modes)
                    if agentic:
                        # In agentic mode, non-JSON lines are synthesis content
                        yield ("response", line_str)
                    else:
                        yield ("response", line_str)
        
        # Return sources at the end if we haven't yielded them yet
        if sources:
            yield ("sources", sources)
            
    except Exception as e:
        st.error(f"Chat failed: {str(e)}")
        yield ("error", str(e))


# Sidebar for uploads and document list
with st.sidebar:
    st.header("📄 Documents")
    
    # Check API health
    if not check_api_health():
        st.error("⚠️ API is not available. Make sure the backend is running.")
    else:
        st.success("✅ API is healthy")
    
    st.divider()
    
    # File upload
    st.subheader("Upload PDF")
    uploaded_file = st.file_uploader(
        "Choose a PDF file",
        type=["pdf"],
        help="Upload a PDF file to be indexed and made searchable"
    )
    
    if uploaded_file is not None:
        if st.button("Upload", type="primary"):
            with st.spinner("Uploading and indexing PDF..."):
                result = upload_pdf(uploaded_file)
                if result:
                    st.success(f"✅ Uploaded: {result['filename']}")
                    st.info("The document is being indexed. It will be available for chat shortly.")
                    st.rerun()
    
    st.divider()
    
    # Document list (only show in chat page)
    if page == "💬 Chat":
        st.subheader("Uploaded Documents")
        documents = get_documents()
        
        if documents:
            for doc in documents:
                status_emoji = {
                    "pending": "⏳",
                    "processing": "🔄",
                    "indexed": "✅",
                    "failed": "❌"
                }.get(doc["status"], "❓")
                
                st.text(f"{status_emoji} {doc['filename']}")
                st.caption(f"Status: {doc['status']} | Pages: {doc.get('page_count', 'N/A')}")
        else:
            st.info("No documents uploaded yet.")


# Main content based on selected page
if page == "💬 Chat":
    # Main chat interface
    col1, col2 = st.columns([3, 1])
    with col1:
        st.header("💬 Chat")
    with col2:
        agentic_mode = st.toggle(
            "🤖 Agentic RAG",
            value=st.session_state.agentic_mode,
            help="Enable agentic RAG with query planning and iterative retrieval"
        )
        st.session_state.agentic_mode = agentic_mode

    # Display chat history
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
        
        # Show thinking if available
        if message.get("thinking"):
            with st.expander("🧠 Model Thinking", expanded=False):
                st.text_area(
                    "Thinking process",
                    value=message["thinking"],
                    height=200,
                    disabled=True,
                    label_visibility="collapsed",
                    key=f"thinking_{id(message)}"
                )
        
        # Show sources if available
        if message.get("sources"):
            with st.expander("📎 Sources"):
                for source in message["sources"]:
                    st.text(f"{source['filename']} (pages {source['page_start']}-{source['page_end']})")

    # Chat input
    if prompt := st.chat_input("Ask a question about your documents..."):
        # Add user message to history
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        
        # Generate and stream response
        with st.chat_message("assistant"):
            message_placeholder = st.empty()
            thinking_placeholder = st.empty()
            full_response = ""
            sources = None
            thinking_text = ""
            
            # Use message count to create unique keys
            message_key = f"msg_{len(st.session_state.messages)}"
            thinking_update_counter = 0
            
            # Agentic RAG status tracking
            if agentic_mode:
                agentic_status = st.empty()
            else:
                agentic_status = None
            
            try:
                for chunk_type, chunk_content in chat_stream(prompt, agentic=agentic_mode):
                    if agentic_mode and agentic_status:
                        # Handle agentic RAG events
                        if chunk_type == "planning":
                            if isinstance(chunk_content, dict):
                                # Planning events come as {"type": "planning", "status": ...} or {"type": "planning", "data": ...}
                                if "status" in chunk_content:
                                    status = chunk_content.get("status", "")
                                    if status == "planning_query":
                                        agentic_status.info("🔍 Planning query...")
                                elif "data" in chunk_content:
                                    plan_data = chunk_content.get("data", {})
                                    if not plan_data.get("needs_retrieval", True):
                                        agentic_status.success("💭 No retrieval needed - answering directly")
                                    else:
                                        strategy = plan_data.get("retrieval_strategy", "single")
                                        agentic_status.info(f"📋 Strategy: {strategy}")
                        
                        elif chunk_type == "retrieval":
                            if isinstance(chunk_content, dict):
                                # Retrieval events come as {"type": "retrieval", "status": ..., "query": ...} or {"type": "retrieval", "chunks_count": ...}
                                status = chunk_content.get("status", "")
                                if status == "retrieving":
                                    query = chunk_content.get("query", "")
                                    iteration = chunk_content.get("iteration", 0)
                                    if iteration:
                                        agentic_status.info(f"🔎 Retrieving (iteration {iteration}): {query[:50]}...")
                                    else:
                                        agentic_status.info(f"🔎 Retrieving: {query[:50]}...")
                                elif "chunks_count" in chunk_content:
                                    count = chunk_content.get("chunks_count", 0)
                                    agentic_status.success(f"✅ Retrieved {count} chunks")
                        
                        elif chunk_type == "decision":
                            if isinstance(chunk_content, dict):
                                # Decision events come as {"type": "decision", "data": {...}} or direct data
                                data = chunk_content.get("data", chunk_content)
                                action = data.get("action", "")
                                if action == "synthesize":
                                    agentic_status.info("🧠 Synthesizing answer...")
                                elif action == "refine":
                                    refined = data.get("refined_query", "")
                                    agentic_status.info(f"🔄 Refining query: {refined[:50]}...")
                        
                        elif chunk_type == "synthesis_status":
                            if agentic_status:
                                agentic_status.info("🧠 Synthesizing answer...")
                    
                    # Common handling for thinking and response
                    if chunk_type == "thinking":
                        thinking_text += chunk_content
                        thinking_update_counter += 1
                        # Update thinking display
                        with thinking_placeholder.container():
                            with st.expander("🧠 Model Thinking", expanded=True):
                                st.text_area(
                                    "Thinking process",
                                    value=thinking_text + "▌",
                                    height=200,
                                    disabled=True,
                                    label_visibility="collapsed",
                                    key=f"{message_key}_thinking_{thinking_update_counter}"
                                )
                    elif chunk_type == "response" and chunk_content:
                        full_response += chunk_content
                        message_placeholder.markdown(full_response + "▌")
                    elif chunk_type == "sources":
                        sources = chunk_content
                    elif chunk_type == "error":
                        st.error(f"Error: {chunk_content}")
                        break
                
                # Clear agentic status at the end
                if agentic_mode and agentic_status:
                    agentic_status.empty()
                
                # Final update without cursor
                message_placeholder.markdown(full_response)
                
                # Final thinking display
                if thinking_text:
                    with thinking_placeholder.container():
                        with st.expander("🧠 Model Thinking", expanded=False):
                            st.text_area(
                                "Thinking process",
                                value=thinking_text,
                                height=200,
                                disabled=True,
                                label_visibility="collapsed",
                                key=f"{message_key}_thinking_final"
                            )
                
                # Show sources if available
                if sources and isinstance(sources, dict) and "sources" in sources:
                    with st.expander("📎 Sources"):
                        for source in sources.get("sources", []):
                            st.text(f"{source['filename']} (pages {source['page_start']}-{source['page_end']})")
            
            except Exception as e:
                st.error(f"Error: {str(e)}")
            
            # Add assistant response to history
            sources_list = []
            if sources and isinstance(sources, dict) and "sources" in sources:
                sources_list = sources.get("sources", [])
            
            st.session_state.messages.append({
                "role": "assistant",
                "content": full_response,
                "sources": sources_list,
                "thinking": thinking_text if thinking_text else None
            })

elif page == "📚 Manage Documents":
    st.header("📚 Document Management")
    st.markdown("Browse, edit metadata, and manage tags for your documents.")
    
    # Filters
    col1, col2, col3 = st.columns(3)
    with col1:
        search_query = st.text_input("🔍 Search", placeholder="Search by title, filename, or venue")
    with col2:
        filter_tag = st.text_input("🏷️ Filter by tag", placeholder="e.g., textbook")
    with col3:
        filter_year = st.number_input("📅 Filter by year", min_value=1900, max_value=2100, value=None, step=1)
    
    # Get documents with filters
    documents = get_documents(
        tag=filter_tag if filter_tag else None,
        year=int(filter_year) if filter_year else None,
        search=search_query if search_query else None
    )
    
    if documents:
        st.markdown(f"**Found {len(documents)} document(s)**")
        
        # Display documents in a table-like format
        for doc in documents:
            with st.expander(f"📄 {doc.get('title') or doc.get('filename', 'Untitled')}", expanded=False):
                col1, col2 = st.columns([2, 1])
                
                with col1:
                    st.markdown(f"**Filename:** {doc.get('filename', 'N/A')}")
                    st.markdown(f"**ID:** `{doc.get('id')}`")
                    st.markdown(f"**Status:** {doc.get('status', 'N/A')}")
                    st.markdown(f"**Pages:** {doc.get('page_count', 'N/A')}")
                    
                    if doc.get('authors'):
                        authors_str = ", ".join(doc['authors']) if isinstance(doc['authors'], list) else doc['authors']
                        st.markdown(f"**Authors:** {authors_str}")
                    if doc.get('venue'):
                        st.markdown(f"**Venue:** {doc.get('venue')}")
                    if doc.get('publication_year'):
                        month = doc.get('publication_month', '')
                        year = doc.get('publication_year')
                        date_str = f"{month}/{year}" if month else str(year)
                        st.markdown(f"**Published:** {date_str}")
                    
                    if doc.get('tags'):
                        tags = doc['tags'] if isinstance(doc['tags'], list) else []
                        if tags:
                            st.markdown(f"**Tags:** {', '.join([f'`{tag}`' for tag in tags])}")
                
                with col2:
                    st.markdown("**Actions**")
                    
                    # Edit metadata
                    if st.button("✏️ Edit Metadata", key=f"edit_{doc['id']}"):
                        st.session_state[f"editing_{doc['id']}"] = True
                    
                    if st.session_state.get(f"editing_{doc['id']}", False):
                        with st.form(f"edit_form_{doc['id']}"):
                            title = st.text_input("Title", value=doc.get('title') or '')
                            authors_input = st.text_input("Authors (comma-separated)", value=', '.join(doc.get('authors', [])) if doc.get('authors') else '')
                            venue = st.text_input("Venue", value=doc.get('venue') or '')
                            col_month, col_year = st.columns(2)
                            with col_month:
                                pub_month = st.number_input("Month", min_value=1, max_value=12, value=doc.get('publication_month') or None, step=1)
                            with col_year:
                                pub_year = st.number_input("Year", min_value=1900, max_value=2100, value=doc.get('publication_year') or None, step=1)
                            
                            submitted = st.form_submit_button("💾 Save")
                            if submitted:
                                update_data = {}
                                if title:
                                    update_data['title'] = title
                                if authors_input:
                                    update_data['authors'] = [a.strip() for a in authors_input.split(',') if a.strip()]
                                if venue:
                                    update_data['venue'] = venue
                                if pub_month:
                                    update_data['publication_month'] = int(pub_month)
                                if pub_year:
                                    update_data['publication_year'] = int(pub_year)
                                
                                result = update_document(str(doc['id']), update_data)
                                if result:
                                    st.success("✅ Metadata updated!")
                                    st.session_state[f"editing_{doc['id']}"] = False
                                    st.rerun()
                    
                    # Manage tags
                    if st.button("🏷️ Manage Tags", key=f"tags_{doc['id']}"):
                        st.session_state[f"tagging_{doc['id']}"] = True
                    
                    if st.session_state.get(f"tagging_{doc['id']}", False):
                        current_tags = doc.get('tags', []) or []
                        if not isinstance(current_tags, list):
                            current_tags = []
                        
                        new_tag = st.text_input("Add tag", key=f"new_tag_{doc['id']}", placeholder="e.g., textbook")
                        if st.button("➕ Add", key=f"add_tag_{doc['id']}"):
                            if new_tag and new_tag not in current_tags:
                                result = add_document_tags(str(doc['id']), [new_tag])
                                if result:
                                    st.success(f"✅ Added tag: {new_tag}")
                                    st.rerun()
                        
                        if current_tags:
                            st.markdown("**Current tags:**")
                            for tag in current_tags:
                                col_tag, col_del = st.columns([3, 1])
                                with col_tag:
                                    st.markdown(f"`{tag}`")
                                with col_del:
                                    if st.button("🗑️", key=f"del_{doc['id']}_{tag}"):
                                        result = remove_document_tags(str(doc['id']), [tag])
                                        if result:
                                            st.success(f"✅ Removed tag: {tag}")
                                            st.rerun()
                        
                        if st.button("✖️ Close", key=f"close_tags_{doc['id']}"):
                            st.session_state[f"tagging_{doc['id']}"] = False
                            st.rerun()
                    
                    # Delete document
                    st.divider()
                    if st.button("🗑️ Delete Document", key=f"delete_{doc['id']}", type="secondary"):
                        st.session_state[f"confirm_delete_{doc['id']}"] = True
                    
                    if st.session_state.get(f"confirm_delete_{doc['id']}", False):
                        st.warning(f"⚠️ Are you sure you want to delete '{doc.get('title') or doc.get('filename', 'this document')}'? This action cannot be undone.")
                        col_yes, col_no = st.columns(2)
                        with col_yes:
                            if st.button("✅ Yes, Delete", key=f"confirm_yes_{doc['id']}", type="primary"):
                                if delete_document(str(doc['id'])):
                                    st.success("✅ Document deleted successfully!")
                                    st.session_state[f"confirm_delete_{doc['id']}"] = False
                                    st.rerun()
                        with col_no:
                            if st.button("❌ Cancel", key=f"confirm_no_{doc['id']}"):
                                st.session_state[f"confirm_delete_{doc['id']}"] = False
                                st.rerun()
    else:
        st.info("No documents found. Upload some PDFs to get started!")

# Footer
st.divider()
st.caption("VeriStack - Self-hosted RAG stack. All data stays on your machine.")
