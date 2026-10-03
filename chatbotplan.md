# BuyKaro AI Chatbot — Complete Architecture & Agent Build Guide

> Agentic RAG system with hybrid search (BM25 + vector), tool calling, query expansion, and a three-path router — integrated into the existing BuyKaro FastAPI + React marketplace.

---

## Table of Contents

1. [System Overview](#1-system-overview)
2. [Full Architecture](#2-full-architecture)
3. [Component Breakdown](#3-component-breakdown)
4. [Integration Points with Existing BuyKaro](#4-integration-points-with-existing-buykaro)
5. [Tech Stack Decisions](#5-tech-stack-decisions)
6. [Step-by-Step Agent Build Prompts](#6-step-by-step-agent-build-prompts)

---

## 1. System Overview

The BuyKaro AI chatbot is an **Agentic RAG** system — not a simple FAQ bot. It routes each user query through one of three paths depending on what kind of answer is needed:

| Path | Trigger | Example query |
|------|---------|---------------|
| **Static** | Policy, FAQ, platform info | "What is the return policy?" |
| **Dynamic** | Live DB data needed | "What is the price of iPhone 17?" |
| **Hybrid** | Needs both policy context and live data | "Can I return my order that was shipped yesterday?" |

Every query goes through **query expansion** first, then an **LLM-based router** decides the path. The static path uses **hybrid search (BM25 + vector)** with **reciprocal rank fusion** and a **cross-encoder reranker** (HuggingFace `sentence-transformers`, local by default) for high-quality retrieval.

---

## 2. Full Architecture

```
User Query
    │
    ▼
┌─────────────────────────────────────┐
│         Query Expansion             │
│  LLM rewrites into 2-3 richer       │
│  variants alongside original query  │
└─────────────────────────────────────┘
    │
    ▼
◇ LLM Router (embedding-based classifier) ◇
    │               │                │
    ▼               ▼                ▼
[unclear]     [price/stock]    [policy/faq]
    │               │                │
    ▼               ▼                ▼
─────────────────────────────────────────────────────
HYBRID PATH     DYNAMIC PATH       STATIC PATH
─────────────────────────────────────────────────────

HYBRID:                DYNAMIC:           STATIC:
asyncio.gather         Entity             BM25 search
  ├── Tool Call    →   extraction    →    (original query)
  │   → DB             │                  +
  └── BM25 +           Tool               Vector search
      Vector           selection +        (expanded query)
      search +         execution → DB      │
      Rerank           │                  RRF merge
      │                LLM Generate        │
      Explicit         from tool          Cross-encoder
      Merge            result             rerank → top 5
      JSON + text                         (HuggingFace)
      │                                   │
      LLM Generate                       LLM Generate
                                         grounded in chunks
─────────────────────────────────────────────────────
    │               │                │
    └───────────────┴────────────────┘
                    │
                    ▼
        ┌───────────────────────┐
        │   Response Formatter  │
        │  consistent output    │
        │  across all paths     │
        └───────────────────────┘
                    │
                    ▼
            Response to User
```

---

## 3. Component Breakdown

### 3.1 Query Expansion

- **What:** LLM takes the raw user query and produces 2-3 semantically richer variants
- **Why:** Short/vague queries produce weak embeddings; expansion improves vector search recall
- **Model:** OpenAI (`CHATBOT_MODEL` env var, default `gpt-4o-mini`)
- **Input:** Raw user query string
- **Output:** List of `[original_query, variant_1, variant_2]`
- **Note:** Expansion happens once, before the router. All downstream steps receive the full list.

### 3.2 LLM Router

- **What:** Embedding-based classifier that assigns the query to one of three paths
- **Why:** Not keyword matching — uses semantic similarity to route edge cases correctly
- **Model:** OpenAI (`CHATBOT_MODEL` env var)
- **Categories:** `static` | `dynamic` | `hybrid`
- **Input:** Expanded query variants
- **Output:** Route label + confidence score

### 3.3 Static Path — Hybrid Search

#### BM25 (keyword search)
- Runs on the **original query** — preserves exact user intent
- Catches exact matches: product names, SKUs, policy keywords
- Returns ranked list of matching chunks
- Implemented via PostgreSQL `tsvector` (no Elasticsearch needed)

#### Vector search (semantic)
- Runs on the **expanded query** — uses richer vocabulary
- Catches semantic matches: "money back" matches "refund policy"
- Uses pgvector on existing PostgreSQL (no new infrastructure)
- **Embedding model:** `text-embedding-3-small` (OpenAI) — 1536 dimensions

#### RRF Merge (Reciprocal Rank Fusion)
- Combines BM25 and vector ranked lists without manual weight tuning
- Formula: `score(d) = Σ 1 / (k + rank(d))` where k=60
- Produces a single merged ranked list of up to 10 chunks

#### Cross-Encoder Reranker (HuggingFace, local by default)
- **Default:** `sentence-transformers` library with `cross-encoder/ms-marco-MiniLM-L-6-v2`
- Reads the original query + each chunk together
- Scores true semantic relevance, not just embedding similarity
- Returns top 5 chunks for LLM context
- **Alternative:** Cohere Rerank API v3 (opt-in via `CHATBOT_RERANKER=cohere`)

### 3.4 Dynamic Path — Tool Calling

#### Entity Extraction
- Parses the expanded query for structured entities
- Example: "price of iPhone 17 in Lahore" → `{product: "iPhone 17", location: "Lahore"}`
- Prevents raw paragraph text being sent to DB queries

#### Available Tools (map to existing FastAPI endpoints)

| Tool name | FastAPI endpoint | Trigger |
|-----------|-----------------|---------|
| `get_product_info` | `GET /products?search={name}` | Price, stock queries |
| `get_product_by_id` | `GET /products/{id}` | Specific product detail |
| `get_order_status` | `GET /orders/{id}` | Order tracking |
| `get_categories` | `GET /categories` | Browse/filter questions |
| `get_seller_info` | `GET /seller/{id}` | Seller profile queries |
| `check_cart` | `GET /cart` | Cart queries (auth required) |

#### LLM Generate (Dynamic)
- **Model:** OpenAI (`CHATBOT_MODEL` env var)
- Receives structured JSON from tool call
- Generates natural language response
- Example: `{"price": 189000, "in_stock": true}` → "The iPhone 17 is currently available at Rs. 189,000."

### 3.5 Hybrid Path

- Runs tool call AND (BM25 + vector retrieval) in **parallel** via `asyncio.gather`
- The retrieval branch includes its own HuggingFace reranker (same as static path)
- **Explicit merge:** tool JSON result + top reranked text chunks are combined into a single LLM context window
- LLM generates a unified response addressing both the data and policy context

### 3.6 Response Formatter

- Single layer that all three paths pass through before returning
- Enforces consistent JSON response shape: `{answer, sources, path_used, confidence}`
- Strips any internal metadata before sending to frontend

---

## 4. Integration Points with Existing BuyKaro

### Backend (FastAPI)

```
backend/app/
├── routers/
│   └── chatbot.py          ← NEW: POST /chatbot/query
├── services/
│   └── chatbot/
│       ├── __init__.py
│       ├── expander.py     ← Query expansion (OpenAI)
│       ├── router.py       ← LLM router (OpenAI)
│       ├── retriever.py    ← BM25 + vector + RRF
│       ├── reranker.py     ← Cross-encoder rerank (HuggingFace, local default)
│       ├── tools.py        ← Tool definitions + execution
│       └── generator.py    ← LLM generate (OpenAI, all paths)
├── models/
│   └── vector_chunks.py    ← NEW: SQLAlchemy model for vector store
└── workers/
    └── embedding_tasks.py  ← NEW: Celery task to embed new content
```

### Database (PostgreSQL + pgvector)

```sql
-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- Vector store for static content chunks
CREATE TABLE knowledge_chunks (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    content     TEXT NOT NULL,
    embedding   vector(1536),       -- text-embedding-3-small dimension (OpenAI)
                                    -- use vector(1024) if switching to BAAI/bge-m3 local
    source      VARCHAR(100),       -- e.g. "return_policy", "shipping_faq"
    metadata    JSONB,
    created_at  TIMESTAMPTZ DEFAULT now()
);

-- HNSW index for fast approximate nearest neighbor search
CREATE INDEX ON knowledge_chunks
USING hnsw (embedding vector_cosine_ops)
WITH (m = 16, ef_construction = 64);

-- BM25 full-text search index
CREATE INDEX ON knowledge_chunks
USING gin(to_tsvector('english', content));
```

### Frontend (React)

```
frontend/src/
├── features/
│   └── chatbot/
│       ├── ChatbotWidget.tsx       ← Floating chat button + panel
│       ├── ChatbotPanel.tsx        ← Message list + input
│       └── ChatbotMessage.tsx      ← Individual message bubble
├── lib/api/
│   └── chatbot.ts                  ← POST /api/v1/chatbot/query
└── store/
    └── chatbot-store.ts            ← Zustand store for chat history
```

### New Environment Variables

```env
# backend/.env additions
OPENAI_API_KEY=sk-...                          # For embeddings + LLM (required)
COHERE_API_KEY=...                             # Optional: only needed if CHATBOT_RERANKER=cohere
CHATBOT_MODEL=gpt-4o-mini                      # Or claude-sonnet-4-6
CHATBOT_EMBEDDING_MODEL=text-embedding-3-small # OpenAI embedding model
CHATBOT_MAX_CHUNKS=5
CHATBOT_RERANKER=local                         # "local" (HuggingFace default) or "cohere"
```

### New Python Dependencies

```
# requirements.txt additions
openai>=1.0.0
sentence-transformers>=3.0.0    # HuggingFace reranker + optional local embeddings
torch                           # Required by sentence-transformers (CPU build is fine)
cohere                          # Optional — only if CHATBOT_RERANKER=cohere
psycopg2-binary                 # For Celery sync DB access
```

---

## 5. Tech Stack Decisions

| Component | Choice | Reason |
|-----------|--------|--------|
| Vector DB | pgvector (existing PostgreSQL) | No new infrastructure; Neon-compatible |
| BM25 | PostgreSQL full-text search (`tsvector`) | Already available; no Elasticsearch needed |
| Embeddings | `text-embedding-3-small` (OpenAI) | Best cost/quality ratio; 1536 dims; no GPU needed |
| Reranker | `cross-encoder/ms-marco-MiniLM-L-6-v2` via HuggingFace `sentence-transformers` | No API cost; runs on CPU; fast and accurate |
| Reranker (alt) | Cohere Rerank API v3 | Optional; better quality at very large scale; adds API dependency |
| Local embed (opt) | `BAAI/bge-m3` via `sentence-transformers` | Fully offline option for Celery worker |
| LLM | `gpt-4o-mini` or `claude-sonnet-4-6` (OpenAI) | Balance of quality and cost |
| Orchestration | Custom async Python (no LangChain) | Fits existing FastAPI async pattern |
| RRF | Custom implementation (~15 lines) | Dead simple, no dependency needed |

---

## 6. Step-by-Step Agent Build Prompts

Use these prompts in order with your coding agent (Claude Code, Cursor, etc.). Each prompt is self-contained with full context so the agent never needs to guess.

---

### Step 1 — Enable pgvector and create the knowledge base schema

```
I have a FastAPI + PostgreSQL (asyncpg, SQLAlchemy 2, Alembic) project called BuyKaro.
The database is hosted on Neon (PostgreSQL-compatible).

Do the following:

1. Create a new Alembic migration file called `007_add_chatbot_vector_store.py`
   that does the following:
   - Enables the `vector` extension: CREATE EXTENSION IF NOT EXISTS vector
   - Creates a table called `knowledge_chunks` with columns:
     - id: UUID primary key, default gen_random_uuid()
     - content: TEXT NOT NULL
     - embedding: vector(1536)  ← pgvector column (dimension matches OpenAI text-embedding-3-small)
     - source: VARCHAR(100)  ← e.g. "return_policy", "shipping_faq"
     - metadata: JSONB
     - created_at: TIMESTAMPTZ default now()
   - Creates an HNSW index on the embedding column using vector_cosine_ops
     with m=16, ef_construction=64
   - Creates a GIN index on to_tsvector('english', content) for BM25 full-text search

2. Create a SQLAlchemy model file at `backend/app/models/knowledge_chunk.py`
   that maps to this table. Use the Vector type from pgvector.sqlalchemy.

3. Add `knowledge_chunk.py` to `backend/app/models/__init__.py`

The existing models use SQLAlchemy 2 async style with `AsyncSession`.
Match that pattern exactly.

Note: If you later switch to the local BAAI/bge-m3 embedding model (1024 dims),
you will need a second migration to ALTER the column to vector(1024).
```

---

### Step 2 — Seed the vector store with static content

```
I have a BuyKaro marketplace with a `knowledge_chunks` table (pgvector, PostgreSQL).
Each chunk has: id, content, embedding (vector 1536), source, metadata, created_at.

Create a Python script at `backend/scripts/seed_knowledge_base.py` that does the following:

1. Defines a list of static knowledge documents as Python dicts with keys:
   `source` and `content`. Include realistic content for a Pakistani e-commerce platform:
   - source: "return_policy" — 7-day return window, product must be unused, original packaging
   - source: "shipping_policy" — standard 3-5 days, express 1-2 days, free shipping above Rs. 2000
   - source: "seller_onboarding" — how sellers register, admin approval required, product moderation
   - source: "payment_policy" — Stripe payments, PKR currency, no COD currently
   - source: "account_policy" — email verification required, Google OAuth available, password reset via OTP
   - source: "general_faq" — at least 5 common Q&A pairs about the platform

2. Chunks each document into ~300 token segments with 50 token overlap
   using a simple character-based splitter (no external library needed).

3. Calls the OpenAI embeddings API (`text-embedding-3-small`, 1536 dims)
   using the `openai` Python package (async client: `AsyncOpenAI`).
   Batch embed in groups of 20 to stay within rate limits.
   Read OPENAI_API_KEY from environment.

4. Inserts all chunks into the `knowledge_chunks` table using SQLAlchemy async session.
   Uses `asyncpg` driver. Reads DATABASE_URL from environment.

5. Prints progress: "Embedded chunk X/Y from source Z"

Run with: `python -m scripts.seed_knowledge_base`
The script should be idempotent — skip chunks whose (source, content) pair already exists.
```

---

### Step 3 — Build the query expansion service

```
I am building an AI chatbot for BuyKaro, a FastAPI e-commerce marketplace.

Create a file at `backend/app/services/chatbot/expander.py` that exports
one async function:

```python
async def expand_query(original_query: str) -> list[str]:
    ...
```

This function:
1. Calls OpenAI using the async Python client (`AsyncOpenAI`).
   Model is configurable via env var `CHATBOT_MODEL`, default `gpt-4o-mini`.
   Read API key from env var `OPENAI_API_KEY`.

2. System prompt instructs the model to:
   - Rewrite the user query into 2 alternative richer versions
   - Context: expanding queries for a Pakistani e-commerce platform called BuyKaro
   - Ask for exactly 2 variants that cover different vocabulary for the same intent
   - Return ONLY a JSON array of 2 strings, no explanation
   - Example: ["What is BuyKaro's refund and return window?",
                "How many days do I have to send back an item for a refund?"]

3. Parses the JSON array response safely (wrap in try/except).

4. Returns a list of 3 strings: [original_query, variant_1, variant_2].
   If parsing fails, returns just [original_query] so the pipeline never breaks.

Also create `backend/app/services/chatbot/__init__.py` (empty).

Keep the function under 60 lines. No external dependencies beyond `openai` and Python stdlib.
```

---

### Step 4 — Build the LLM router

```
I am building an AI chatbot for BuyKaro. I already have query expansion
(returns list of query strings). Now I need the router.

Create `backend/app/services/chatbot/router.py` that exports:

```python
from enum import Enum

class ChatRoute(str, Enum):
    STATIC = "static"
    DYNAMIC = "dynamic"
    HYBRID = "hybrid"

async def route_query(queries: list[str]) -> ChatRoute:
    ...
```

The `route_query` function:
1. Takes the list of query strings (original + expanded variants).
2. Joins them into a single string separated by newlines.
3. Calls OpenAI async client (model from env `CHATBOT_MODEL`, key from `OPENAI_API_KEY`) with:
   - A system prompt that explains the three routes:
     - "static": questions about platform policies, FAQs, shipping rules, return rules,
       seller onboarding, account/payment policies — anything answered from static docs
     - "dynamic": questions requiring live database lookups — product prices, stock
       availability, specific order status, seller details, cart contents
     - "hybrid": questions that need BOTH a policy explanation AND live data —
       e.g. "can I return the order I placed yesterday", "is this seller trustworthy
       and what are their products"
   - Instructs the model to respond with EXACTLY one word: static, dynamic, or hybrid
4. Strips and lowercases the response.
5. Maps to `ChatRoute` enum. Defaults to `ChatRoute.HYBRID` if parsing fails
   (safest fallback — never drops information).
6. Returns the `ChatRoute`.

Keep it under 60 lines. No streaming needed.
```

---

### Step 5 — Build the hybrid retriever (BM25 + vector + RRF)

```
I am building an AI chatbot for BuyKaro. I have pgvector set up in PostgreSQL
with a `knowledge_chunks` table (columns: id, content, embedding vector(1536),
source, metadata). I need the hybrid retriever.

Create `backend/app/services/chatbot/retriever.py` that exports:

```python
async def hybrid_retrieve(
    original_query: str,
    expanded_queries: list[str],
    top_k: int = 10
) -> list[dict]:
    ...
```

This function must:

1. **Vector search:**
   - Embed the expanded queries together (join with space) using OpenAI async client.
     Model: `text-embedding-3-small` (1536 dims). Read key from `OPENAI_API_KEY`.
   - Query `knowledge_chunks` using pgvector cosine similarity:
     `ORDER BY embedding <=> :embedding LIMIT :top_k`
   - Returns list of {id, content, source, rank} dicts (rank = position 1..N)

2. **BM25 full-text search:**
   - Query `knowledge_chunks` using PostgreSQL full-text search on `original_query`:
     `WHERE to_tsvector('english', content) @@ plainto_tsquery('english', :query)`
     `ORDER BY ts_rank(to_tsvector('english', content),
     plainto_tsquery('english', :query)) DESC LIMIT :top_k`
   - Returns list of {id, content, source, rank} dicts (rank = position 1..N)

3. **Run both searches concurrently** using `asyncio.gather`.

4. **RRF merge:**
   - Implement Reciprocal Rank Fusion: `score(doc) = Σ 1 / (60 + rank)`
   - Merge the two ranked lists, summing scores for docs appearing in both
   - Sort by RRF score descending
   - Return top `top_k` chunks as list of dicts with keys:
     {id, content, source, rrf_score}

Use the existing SQLAlchemy `AsyncSession` from `backend/app/core/database.py`
(import `get_db` dependency). Use raw SQL via `text()` for the vector and FTS queries.
Keep the RRF implementation as a standalone pure function `_rrf_merge(bm25_results, vec_results, k=60)`.
```

---

### Step 6 — Build the cross-encoder reranker (HuggingFace, local by default)

```
I am building an AI chatbot for BuyKaro. I have a hybrid retriever that returns
up to 10 chunks. Now I need the reranker that reduces to top 5.

I want to use HuggingFace `sentence-transformers` as the default reranker backend.

Create `backend/app/services/chatbot/reranker.py` that exports:

```python
async def rerank(
    query: str,
    chunks: list[dict],
    top_n: int = 5
) -> list[dict]:
    ...
```

Implement TWO reranker backends controlled by env var `CHATBOT_RERANKER` (default: "local"):

**Option A: "local" (default — HuggingFace sentence-transformers)**
- Import: `from sentence_transformers import CrossEncoder`
- Load model once at module level as a lazy singleton (thread-safe):
  ```python
  _cross_encoder: CrossEncoder | None = None

  def _get_cross_encoder() -> CrossEncoder:
      global _cross_encoder
      if _cross_encoder is None:
          _cross_encoder = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
      return _cross_encoder
  ```
- Score all (query, chunk["content"]) pairs in one batch call:
  `scores = model.predict([(query, c["content"]) for c in chunks])`
- Sort chunks by score descending, slice top_n.
- Return top_n chunk dicts with `relevance_score: float` added.
- Since CrossEncoder.predict() is synchronous, run it in a thread pool executor
  to avoid blocking the async event loop:
  `scores = await asyncio.get_event_loop().run_in_executor(None, model.predict, pairs)`

**Option B: "cohere" (optional)**
- Use the `cohere` Python async client (`AsyncClient`).
- Call `co.rerank(model="rerank-english-v3.0", query=query, documents=[c["content"] for c in chunks], top_n=top_n)`
- Read API key from env var `COHERE_API_KEY`.
- Map results back to original chunk dicts using the returned index.
- Return top_n chunks in reranked order with `relevance_score` added.

**Fallback (both options):** If reranking fails for any reason, log the error and
return the first `top_n` chunks from the input unchanged (pipeline must never crash).

Both options must return the same output shape: list of chunk dicts with added
`relevance_score: float` key. Add type hints throughout.

Dependencies needed in requirements.txt:
  sentence-transformers>=3.0.0
  torch  (CPU build is sufficient)
  cohere  (only needed if CHATBOT_RERANKER=cohere)
```

---

### Step 7 — Build the tool definitions and executor

```
I am building an AI chatbot for BuyKaro. The existing backend has these
FastAPI async service functions already available:

- `catalog_service.get_products(db, search=None, category_id=None)`
  → returns list of product dicts with price, stock, seller info
- `catalog_service.get_product_by_id(db, product_id)`
  → returns single product dict
- `order_service.get_order_by_id(db, order_id, user_id)`
  → returns order dict with status, items, payment
- `cart_service.get_cart(db, user_id)`
  → returns cart dict with items and totals

Create `backend/app/services/chatbot/tools.py` that:

1. Defines tool schemas as a list of dicts in OpenAI function-calling format.
   Include these tools:
   - `search_products`: params: query (str), category (str, optional)
     description: "Search for products by name or description. Use for price, availability, product detail questions."
   - `get_product_detail`: params: product_id (str)
     description: "Get full details of a specific product including current price and stock."
   - `get_order_status`: params: order_id (str)
     description: "Get the current status and details of a specific order."
   - `get_user_cart`: params: (none)
     description: "Get the current user's cart contents and totals."

2. Exports a constant `TOOL_SCHEMAS: list[dict]` — the OpenAI-format tool list.

3. Exports an async function:
```python
async def execute_tool(
    tool_name: str,
    tool_args: dict,
    db: AsyncSession,
    current_user_id: str | None = None
) -> dict:
```
   That dispatches to the correct service function and returns a dict result.
   Wrap each call in try/except — on error return `{"error": str(e), "tool": tool_name}`.

4. Exports an async function:
```python
async def run_tool_call(
    queries: list[str],
    db: AsyncSession,
    current_user_id: str | None = None
) -> dict:
```
   That:
   - Calls OpenAI async client with the expanded queries and `TOOL_SCHEMAS` as tools.
     Use `CHATBOT_MODEL` env var for the model and `OPENAI_API_KEY` for auth.
   - Parses the tool call from the response.
   - Executes it via `execute_tool`.
   - Returns the raw tool result dict.
```

---

### Step 8 — Build the LLM generator (all three paths)

```
I am building an AI chatbot for BuyKaro. I need a single generator module
that handles response generation for all three paths using OpenAI.

Create `backend/app/services/chatbot/generator.py` that exports:

```python
async def generate_static(
    original_query: str,
    chunks: list[dict]
) -> str:
    ...

async def generate_dynamic(
    original_query: str,
    tool_result: dict
) -> str:
    ...

async def generate_hybrid(
    original_query: str,
    tool_result: dict,
    chunks: list[dict]
) -> str:
    ...
```

All functions use the OpenAI async client (`AsyncOpenAI`).
Model: env var `CHATBOT_MODEL` (default `gpt-4o-mini`). Key: `OPENAI_API_KEY`.

**generate_static system prompt:**
"You are a helpful customer support assistant for BuyKaro, a Pakistani
e-commerce marketplace. Answer the user's question using ONLY the provided
context chunks. If the answer is not in the context, say so clearly.
Be concise and friendly. Respond in the same language the user used."
Then append the top chunks as numbered context blocks.

**generate_dynamic system prompt:**
"You are a helpful assistant for BuyKaro. You have retrieved the following
live data from our database. Use it to answer the user's question naturally
and concisely. Format prices in PKR. Do not mention internal field names."
Then append the tool result as formatted JSON.

**generate_hybrid system prompt:**
"You are a helpful assistant for BuyKaro. You have both live data from our
database AND relevant policy context. Use both to give a complete answer.
Address the specific data first, then the relevant policy."
Then append tool result + numbered context chunks.

All three functions return a plain string (the assistant's answer).
On LLM error, return a fallback: "I'm sorry, I couldn't process your
request right now. Please try again."
```

---

### Step 9 — Build the main chatbot orchestrator

```
I have all the chatbot service modules for BuyKaro:
- expander.py  → expand_query(query) → list[str]
- router.py    → route_query(queries) → ChatRoute
- retriever.py → hybrid_retrieve(original, expanded) → list[dict]
- reranker.py  → rerank(query, chunks) → list[dict]
- tools.py     → run_tool_call(queries, db, user_id) → dict
- generator.py → generate_static/dynamic/hybrid(...)

Create `backend/app/services/chatbot/orchestrator.py` that exports:

```python
async def process_query(
    user_message: str,
    db: AsyncSession,
    current_user_id: str | None = None
) -> dict:
    ...
```

This function implements the full pipeline:

1. Call `expand_query(user_message)` → queries list
2. Call `route_query(queries)` → route
3. Branch on route:

   **STATIC:**
   - Call `hybrid_retrieve(queries[0], queries[1:])` → chunks (up to 10)
   - Call `rerank(queries[0], chunks, top_n=5)` → top_chunks
     (uses HuggingFace cross-encoder by default)
   - Call `generate_static(queries[0], top_chunks)` → answer

   **DYNAMIC:**
   - Call `run_tool_call(queries, db, current_user_id)` → tool_result
   - Call `generate_dynamic(queries[0], tool_result)` → answer

   **HYBRID:**
   - Use `asyncio.gather` to run concurrently:
     - `run_tool_call(queries, db, current_user_id)`
     - `hybrid_retrieve(queries[0], queries[1:])` then `rerank(...)`
   - Await both results
   - Call `generate_hybrid(queries[0], tool_result, top_chunks)` → answer

4. Return a dict:
```python
{
    "answer": answer,
    "route": route.value,
    "sources": [c["source"] for c in top_chunks] if static/hybrid else [],
    "expanded_queries": queries[1:]
}
```

Add timing logs (Python `logging` module) at each step:
`logger.info(f"[chatbot] route={route} took {elapsed:.2f}s")`
```

---

### Step 10 — Create the FastAPI router endpoint

```
I have a BuyKaro FastAPI backend. I need to expose the chatbot as an API endpoint.

Create `backend/app/routers/chatbot.py` with:

1. A Pydantic request model:
```python
class ChatbotRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=500)
```

2. A Pydantic response model:
```python
class ChatbotResponse(BaseModel):
    answer: str
    route: str
    sources: list[str]
```

3. One POST endpoint `POST /chatbot/query`:
   - Auth: use `get_current_user` dependency (optional — if not authenticated,
     `current_user_id` is None, tool calls that need auth like cart will return
     an appropriate message)
   - Call `orchestrator.process_query(request.message, db, current_user.id)`
   - Return `ChatbotResponse`
   - Add rate limiting: 20 requests/minute per user using Redis
     (use the existing `REDIS_URL` env var and the `redis.asyncio` client
     already in the project)
   - On rate limit exceeded, raise `HTTPException(429, "Too many requests")`

4. Register the router in `backend/app/main.py` under prefix `/api/v1/chatbot`
   with tag `chatbot`.

Match the existing router pattern in `backend/app/routers/` exactly
(same imports, same dependency injection style, same error handling pattern).
```

---

### Step 11 — Build the frontend chatbot widget

```
I have a BuyKaro React + TypeScript + Tailwind + Zustand frontend.
The API endpoint is POST /api/v1/chatbot/query which accepts
{message: string} and returns {answer: string, route: string, sources: string[]}.

Build the chatbot UI as a floating widget. Create these files:

1. `frontend/src/lib/api/chatbot.ts`
   - Exports `sendChatbotMessage(message: string): Promise<ChatbotResponse>`
   - Uses the existing Axios instance from `lib/api/client.ts`
   - Type: `ChatbotResponse = { answer: string; route: string; sources: string[] }`

2. `frontend/src/store/chatbot-store.ts`
   - Zustand store (NOT persisted)
   - State: `messages: Message[]`, `isOpen: boolean`, `isLoading: boolean`
   - Type: `Message = { id: string; role: "user"|"assistant"; content: string; route?: string }`
   - Actions: `openChat`, `closeChat`, `addMessage`, `setLoading`

3. `frontend/src/features/chatbot/ChatbotWidget.tsx`
   - Floating button (bottom-right corner, fixed position using a wrapper div
     with min-height, NOT position:fixed — use a fixed-height container approach)
   - Shows unread dot when closed and there are new messages
   - Clicking opens `ChatbotPanel`

4. `frontend/src/features/chatbot/ChatbotPanel.tsx`
   - Scrollable message list (auto-scroll to latest)
   - Input bar with send button
   - Shows typing indicator (animated dots) while `isLoading`
   - On send: adds user message immediately, calls API, adds assistant response
   - Shows small route badge (STATIC/DYNAMIC/HYBRID) on assistant messages
     in a muted color so it's visible but not distracting

5. Add `<ChatbotWidget />` to `frontend/src/layouts/shells.tsx` inside the
   public shell and consumer shell (not seller or admin dashboards).

Use Tailwind for all styling. Match BuyKaro's existing component style
(rounded-lg, shadow, same font). The panel should be ~380px wide, ~500px tall.
Do not use any new UI component library — plain Tailwind only.
```

---

### Step 12 — Celery task for embedding new content

```
I have a BuyKaro backend with Celery (queue: "email", broker: Redis).
I have a `knowledge_chunks` table with pgvector embeddings (vector(1536) for OpenAI,
or vector(1024) if using the local BAAI/bge-m3 model).

When a seller updates a product or an admin updates platform policies,
I want to re-embed and upsert relevant chunks automatically.

Create `backend/app/workers/embedding_tasks.py` with one Celery task:

```python
@celery_app.task(queue="embedding")
def embed_and_upsert_chunk(
    content: str,
    source: str,
    metadata: dict = None,
    backend: str = "openai"   # "openai" or "local"
):
    ...
```

This task supports two embedding backends:

**"openai" (default):**
- Uses `openai.OpenAI()` (synchronous — Celery tasks run in sync context)
- Calls `client.embeddings.create(model="text-embedding-3-small", input=content)`
- Read `OPENAI_API_KEY` from environment. Produces 1536-dim vector.

**"local" (HuggingFace, offline):**
- Uses `sentence_transformers.SentenceTransformer("BAAI/bge-m3")`
- Load model once at module level as a lazy singleton:
  ```python
  _embed_model = None
  def _get_embed_model():
      global _embed_model
      if _embed_model is None:
          from sentence_transformers import SentenceTransformer
          _embed_model = SentenceTransformer("BAAI/bge-m3")
      return _embed_model
  ```
- Call `model.encode([content])[0].tolist()` → 1024-dim vector
- Note: if using this backend, the `knowledge_chunks.embedding` column must be
  vector(1024), not vector(1536). Update the migration accordingly.

Both backends then:
1. Check if a chunk with the same (source, SHA-256 hash of content) already exists
   using a synchronous SQLAlchemy session (psycopg2 driver, not asyncpg).
2. If exists: update the embedding.
3. If not exists: insert new row.
4. Log success/failure with `logger.info`.

Use synchronous SQLAlchemy since Celery tasks run in sync context.
Create a sync engine from `DATABASE_URL` env var using `psycopg2` driver.
Add `psycopg2-binary` to requirements.txt if not present.

Also update the Celery worker startup command in the README to include the
new "embedding" queue:
  Before: `celery -A app.workers.celery_app worker --loglevel=info -Q email`
  After:  `celery -A app.workers.celery_app worker --loglevel=info -Q email,embedding`
```

---

### Step 13 — End-to-end test the full pipeline

```
I have built a complete AI chatbot pipeline for BuyKaro. Before connecting
the frontend, I want to test the full pipeline end-to-end from the terminal.

Create `backend/scripts/test_chatbot.py` that:

1. Accepts a query as a command-line argument:
   `python -m scripts.test_chatbot "what is your return policy?"`

2. Runs `orchestrator.process_query(query, db=None, current_user_id=None)`
   using `asyncio.run()`

3. Prints a structured output:
```
─────────────────────────────
Query:    what is your return policy?
Route:    static
Expanded: ["What is BuyKaro's product return window?", ...]
Answer:   BuyKaro offers a 7-day return policy...
Sources:  return_policy, shipping_policy
Time:     1.23s
─────────────────────────────
```

4. Also tests these three queries automatically when run with no arguments:
   - "what is your return policy?" → should route STATIC
   - "what is the price of samsung galaxy s25?" → should route DYNAMIC
   - "can i return my order placed yesterday?" → should route HYBRID

5. Prints PASS/FAIL for each based on whether the route matches expectation
   and whether the answer is non-empty.

Use rich `print` formatting if the `rich` library is available, else plain print.
Read all env vars from `backend/.env` using `python-dotenv`.
```

---

## Summary of Build Order

| Step | What you build | New files |
|------|---------------|-----------|
| 1 | pgvector schema + Alembic migration | `007_add_chatbot_vector_store.py`, `models/knowledge_chunk.py` |
| 2 | Seed script for static content (OpenAI embeddings) | `scripts/seed_knowledge_base.py` |
| 3 | Query expansion service (OpenAI) | `services/chatbot/expander.py` |
| 4 | LLM router (OpenAI) | `services/chatbot/router.py` |
| 5 | Hybrid retriever — BM25 + vector (OpenAI) + RRF | `services/chatbot/retriever.py` |
| 6 | Cross-encoder reranker (HuggingFace `sentence-transformers`, local default) | `services/chatbot/reranker.py` |
| 7 | Tool definitions + executor (OpenAI function calling) | `services/chatbot/tools.py` |
| 8 | LLM generator — all 3 paths (OpenAI) | `services/chatbot/generator.py` |
| 9 | Main orchestrator | `services/chatbot/orchestrator.py` |
| 10 | FastAPI endpoint + rate limiting | `routers/chatbot.py` |
| 11 | React chatbot widget | `features/chatbot/` (3 files) |
| 12 | Celery embedding task (OpenAI default, HuggingFace BAAI/bge-m3 optional) | `workers/embedding_tasks.py` |
| 13 | End-to-end test script | `scripts/test_chatbot.py` |

---

## Quick Reference — Library Responsibilities

| Task | Library | Notes |
|------|---------|-------|
| Query expansion | `openai` (AsyncOpenAI) | LLM task → OpenAI |
| LLM routing | `openai` (AsyncOpenAI) | LLM task → OpenAI |
| Vector embeddings | `openai` (text-embedding-3-small) | 1536 dims, best cost/quality |
| BM25 search | PostgreSQL `tsvector` | No extra library |
| RRF merge | Pure Python (~15 lines) | No extra library |
| Cross-encoder reranking | `sentence-transformers` (HuggingFace) | `cross-encoder/ms-marco-MiniLM-L-6-v2`, local, CPU-friendly |
| Reranking (alternative) | `cohere` (AsyncClient) | Optional, `CHATBOT_RERANKER=cohere` |
| Tool calling / generation | `openai` (AsyncOpenAI) | LLM task → OpenAI |
| Celery embedding (default) | `openai` (OpenAI sync) | For background re-embedding |
| Celery embedding (optional) | `sentence-transformers` (BAAI/bge-m3) | Fully offline, 1024 dims |

---

*Last updated: May 2026 — reflects HuggingFace `sentence-transformers` as default reranker, OpenAI for all embeddings and LLM tasks, hybrid search (BM25 + pgvector + RRF), three-path agentic routing, and full BuyKaro FastAPI/React integration.*