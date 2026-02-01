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
        return None


def get_documents() -> List[Dict]:
    """Get list of uploaded documents."""
    try:
        response = requests.get(f"{API_URL}/documents", timeout=5)
        response.raise_for_status()
        return response.json()
    except Exception as e:
        st.error(f"Failed to fetch documents: {str(e)}")
        return []


def chat_stream(query: str):
    """Stream chat response."""
    try:
        response = requests.post(
            f"{API_URL}/chat/stream",
            json={"message": query},
            stream=True,
            timeout=300
        )
        response.raise_for_status()
        
        sources = None
        full_response = ""
        
        for line in response.iter_lines():
            if line:
                line_str = line.decode('utf-8')
                # Check if this is sources JSON
                if line_str.startswith('{"sources"'):
                    import json
                    try:
                        sources = json.loads(line_str)
                    except:
                        pass
                else:
                    full_response += line_str
                    yield line_str
        
        return full_response, sources
    except Exception as e:
        st.error(f"Chat failed: {str(e)}")
        return None, None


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
st.header("💬 Chat")

# Display chat history
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        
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
        full_response = ""
        sources = None
        
        try:
            for chunk in chat_stream(prompt):
                if chunk:
                    full_response += chunk
                    message_placeholder.markdown(full_response + "▌")
            
            message_placeholder.markdown(full_response)
            
            # Try to get sources from the last response
            # (In a real implementation, you'd parse the sources from the stream)
            if sources:
                with st.expander("📎 Sources"):
                    for source in sources.get("sources", []):
                        st.text(f"{source['filename']} (pages {source['page_start']}-{source['page_end']})")
        
        except Exception as e:
            st.error(f"Error: {str(e)}")
    
    # Add assistant response to history
    st.session_state.messages.append({
        "role": "assistant",
        "content": full_response,
        "sources": sources.get("sources", []) if sources else []
    })

# Footer
st.divider()
st.caption("VeriStack - Self-hosted RAG stack. All data stays on your machine.")
