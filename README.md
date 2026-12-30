# VectorSeek

A document search project exploring how keyword and semantic retrieval rank the same evidence.

## First milestone

Search a small collection of cricket coaching notes. Compare BM25, MiniLM and hybrid results side by side. Select a passage to inspect the matched words, similarity score and rank changes as the semantic weight changes.

Example query: **How do I score faster in the last two overs?** A useful result might describe death-over batting without using those exact words.

## Planned implementation

- Python and FastAPI for indexing and retrieval, with a Next.js interface.
- Start with exact cosine search over normalized embeddings. Compare FAISS HNSW against the exact baseline before choosing a default.
- Keep uploaded PDFs, extracted passages and generated indexes local. Link results back to the source page.
- Evaluate relevance on held-out queries and report latency separately from model loading and indexing.

## Status

Project setup only. No application or benchmark results yet.

## Acknowledgments

Inspired by [Yash Goyal’s Semantic Search Engine](https://github.com/YashG1836/Semantic_Search_Engine-). VectorSeek is an independent implementation.
