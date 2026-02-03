"""Streamlit web UI for VeriStack."""

import os
import streamlit as st
import requests
from typing import List, Dict

# Configuration
API_URL = os.getenv("API_URL", "http://localhost:8000")

st.set_page_config(
    page_title="VeriStack - Self-Hosted RAG",
    page_icon="📚",
    layout="wide"
)

st.title("📚 VeriStack - Self-Hosted RAG Stack")
st.markdown("Upload PDFs and chat with your documents using a self-hosted LLM.")


# Initialize session state
if "messages" not in st.session_state:
    st.session_state.messages = []
if "sources" not in st.session_state:
    st.session_state.sources = []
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


def get_documents() -> List[Dict]:
    """Get list of uploaded documents."""
    try:
        response = requests.get(f"{API_URL}/documents", timeout=5)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        st.error(f"Failed to fetch documents: {str(e)}")
        return []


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
    
    # Document list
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

# Footer
st.divider()
st.caption("VeriStack - Self-hosted RAG stack. All data stays on your machine.")
