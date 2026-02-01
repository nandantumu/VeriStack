"""Text chunking with page provenance."""

from typing import List, Dict
import tiktoken


class Chunker:
    """Chunk text while preserving page boundaries."""
    
    def __init__(self, chunk_size: int = 512, overlap: int = 50, model: str = "gpt-3.5-turbo"):
        """
        Initialize chunker.
        
        Args:
            chunk_size: Target chunk size in tokens
            overlap: Overlap size in tokens
            model: Model name for tokenizer
        """
        self.chunk_size = chunk_size
        self.overlap = overlap
        try:
            self.encoding = tiktoken.encoding_for_model(model)
        except KeyError:
            # Fallback to cl100k_base encoding
            self.encoding = tiktoken.get_encoding("cl100k_base")
    
    def chunk(self, text: str, pages: List[Dict]) -> List[Dict]:
        """
        Chunk text while preserving page boundaries.
        
        Args:
            text: Full text
            pages: List of page dicts with "page_num", "text", "start_char", "end_char"
        
        Returns:
            List of chunk dicts with "text", "page_start", "page_end", "chunk_index"
        """
        chunks = []
        chunk_index = 0
        
        # Create a mapping of character position to page number
        char_to_page = {}
        for page in pages:
            for char_pos in range(page["start_char"], page["end_char"]):
                char_to_page[char_pos] = page["page_num"]
        
        # Tokenize the full text
        tokens = self.encoding.encode(text)
        
        # Chunk by tokens
        i = 0
        while i < len(tokens):
            # Get chunk tokens
            chunk_tokens = tokens[i:i + self.chunk_size]
            chunk_text = self.encoding.decode(chunk_tokens)
            
            # Find character positions for this chunk
            # Approximate: find the text position
            chunk_start_char = len(self.encoding.decode(tokens[:i]))
            chunk_end_char = len(self.encoding.decode(tokens[:i + len(chunk_tokens)]))
            
            # Determine page range
            page_start = char_to_page.get(chunk_start_char, 1)
            page_end = char_to_page.get(chunk_end_char - 1, page_start)
            
            # Ensure we don't go beyond available pages
            if pages:
                page_start = max(1, min(page_start, pages[-1]["page_num"]))
                page_end = max(page_start, min(page_end, pages[-1]["page_num"]))
            
            chunks.append({
                "text": chunk_text,
                "page_start": page_start,
                "page_end": page_end,
                "chunk_index": chunk_index
            })
            
            chunk_index += 1
            i += self.chunk_size - self.overlap
            
            # Prevent infinite loop
            if i >= len(tokens):
                break
        
        return chunks
