# How DocuMind answers a question

[Back to the project](../README.md) · [Interview guide](interview.md)

## From PDF to searchable evidence

```mermaid
flowchart LR
  A[PDF upload] --> B[Starlette upload job]
  B --> C{Usable text layer?}
  C -->|Yes| E[Layout analysis]
  C -->|No| D[Local Tesseract OCR]
  D --> E
  E --> F[Page passages and labeled table rows]
  F --> G[MiniLM embeddings]
  F --> H[BM25 term weights]
  G --> I[(Embedded Qdrant)]
  H --> I
  G --> J[(Local vector cache)]
  F --> K[(Chunks and manifest)]
  B --> L[(PDF preview copy)]
  J -. reload .-> I
  K -. rebuild .-> I
```

The parser works in 12-page batches. Short, fragmented or corrupted text triggers an OCR attempt. A weak replacement can leave the original layer in place. Each chunk retains its file and physical page number so the viewer can open the corresponding page.

For a single detected table with year columns, the parser rotates word boxes into display coordinates. It groups words by height, reads the year sequence, and uses the horizontal position of each value to identify its column. Repeated year groups get separate headings. Indented comparison rows inherit their parent label. Empty cells stay empty. A regular Markdown table remains the fallback when the geometry check fails.

This heuristic can miss borderless tables, multiple grids, or rows that wrap onto several lines. Always check important figures in the PDF.

## From question to answer

```mermaid
sequenceDiagram
  actor Reader
  participant UI as Browser
  participant API as Starlette
  participant Q as Qdrant
  participant CE as Cross-encoder
  participant L as Ollama
  Reader->>UI: Ask about selected PDFs
  UI->>API: Question and document IDs
  loop Each selected PDF
    API->>Q: Filter by file and search dense and sparse vectors
    Q-->>API: Candidates fused by reciprocal rank
    alt Multiple PDFs or RRF below 0.75 or cosine below 0.45
      API->>CE: Score question and passage pairs
      CE-->>API: Reordered passages
    else Strong single-file agreement
      API->>API: Keep fused order
    end
  end
  API->>API: Merge, remove duplicates and limit context
  API->>L: Question and numbered evidence
  L-->>API: Answer or statement of insufficient evidence
  API-->>UI: Answer with source passages
  Reader->>UI: Select a citation
  UI->>API: Request original PDF page
  API-->>UI: Rendered page
```

### Design tradeoffs

- **Search scope.** Each branch uses the selected file filter. Qdrant computes inverse document frequency across the library. Unknown query terms can leave only dense search.
- **Cost.** The cross-encoder reads each pair jointly, adding inference time. The single-file shortcut uses two empirical thresholds. Multi-file queries always rerank to keep merge scores comparable.
- **Storage.** The live collection is in memory. Saved text and embeddings let startup rebuild it. Uploads recompute corpus statistics. Larger libraries would benefit from persistent, incremental indexing.
- **Privacy.** The browser stores chats locally. The server stores readable PDF and passage copies. Keep the default loopback binding and use a trusted model endpoint. The prompt requests abstention, but a generated answer can still be wrong.
