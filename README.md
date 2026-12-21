# RAG API

A FastAPI starter project for a RAG workflow. The repository currently contains the
service layer and early app wiring, but it is still in a partial/transition state:
router modules are not yet fully populated to match every feature described below,
so the project should be treated as a work-in-progress rather than a fully finished
API.

## Run locally

From the project root, create a virtual environment and install dependencies
(verified with Python 3.14). Skip this block if `.venv` already has the dependencies.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Set `RAG_ACCESS_TOKEN` in `.env` before starting the server. On a new
installation, run this command once from the project root to generate and
append a random key.

```sh
(umask 077; .venv/bin/python -c 'import secrets; print("\nRAG_ACCESS_TOKEN=" + secrets.token_urlsafe(32))' >> .env)
```

Set `RAG_LOGIN_USERNAME` and `RAG_LOGIN_PASSWORD` (6–1024 characters) in `.env`
to configure the initial admin account. For an existing admin with that
username, the server syncs the password from this configuration at startup.
To change it, edit the existing `RAG_LOGIN_PASSWORD` entry and restart the server.
Accounts without a configured password can use `python -m app.accounts passwd USERNAME`.

```sh
(umask 077; .venv/bin/python -c 'import secrets; print("\nRAG_LOGIN_USERNAME=admin\nRAG_LOGIN_PASSWORD=" + secrets.token_urlsafe(24))' >> .env)
chmod 600 .env
```

Start the server from the project root.

```sh
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open <http://127.0.0.1:8000/docs> for the API documentation or
<http://127.0.0.1:8000/> for the chat interface. If port `8000` is in use,
change `--port` and use the same port in browser URLs and console `--api-url` options.

To use the `python` commands in the console examples below, first activate the
environment with `. .venv/bin/activate`.

During startup, the server loads the embedding and cross-encoder models from the
local cache first. An empty cache requires access to Hugging Face to download the
models. Wait for Uvicorn to report `Application startup complete`.
Semantic search không tạo embedding cho nội dung web/chunk hoặc lưu chunk vào
kho tài liệu ChromaDB. Khi bật query-cache lookup, service tạo embedding cho
query, lấy các cache entry gần nhất từ collection riêng rồi dùng cross-encoder
để xếp hạng lại nhóm kết quả đó. Khi bật cache write, query embedding được lưu
vào collection này. Kết quả web được xếp hạng sơ bộ bằng BM25 và độ gần của
ngày, sau đó được cross-encoder xếp hạng lại.

## Xác thực API

1. Mở `/` và đăng nhập bằng tài khoản trong SQLite. Đường dẫn cũ
   `/chat` vẫn mở cùng giao diện. Phiên đăng nhập có hiệu lực tối đa 8 giờ,
   được lưu trên tiến trình máy chủ và bị thu hồi khi đăng xuất. Khi khởi
   động lại máy chủ, trình duyệt cần đăng nhập lại. Chạy Uvicorn với một
   worker cho cấu hình phiên này. Đăng nhập từ máy khác yêu cầu HTTPS.
2. API vẫn hỗ trợ `Authorization: Bearer <RAG_ACCESS_TOKEN>`. Với `/docs`,
   bấm **Authorize** và dán khóa. Các script console đọc khóa từ môi trường
   hoặc `.env`.
3. Để đổi khóa API, cập nhật `.env` rồi khởi động lại. Query cache dùng chung
   giữa các tài khoản. Lịch sử chat lưu riêng theo tài khoản.

## Tài khoản và lịch sử chat trong SQLite

SQLite mặc định lưu vào `data/rag.sqlite3`. Dùng `RAG_SQLITE_PATH` để đổi
đường dẫn. Khi khởi động, máy chủ thêm tài khoản từ `.env` nếu tên đó chưa
có trong SQLite. Với tài khoản đã có, mật khẩu trong SQLite được giữ nguyên.
Có thể bỏ `RAG_LOGIN_USERNAME` và `RAG_LOGIN_PASSWORD` khỏi `.env` sau khi đã
xác nhận đăng nhập được bằng tài khoản trong SQLite.

1. Xem danh sách tài khoản bằng `.venv/bin/python -m app.accounts list`.
2. Người dùng có thể mở `/register` hoặc bấm **Đăng ký** trên trang đăng nhập.
   Mật khẩu cần ít nhất 6 ký tự. Tài khoản mới được lưu trong SQLite và đăng nhập ngay khi đăng ký thành công.
   Quản trị viên cũng có thể tạo tài khoản bằng
   `.venv/bin/python -m app.accounts add ten-dang-nhap`.
   SQLite chỉ lưu giá trị băm của mật khẩu.
3. Để chuyển lịch sử từ bản cũ, mở ứng dụng bằng cùng địa chỉ trên trình
   duyệt đã lưu dữ liệu, đăng nhập đúng tài khoản rồi bấm **Nhập lịch sử
   trình duyệt**. Hội thoại có cùng ID trong SQLite được giữ nguyên. Bản
   lưu cục bộ được xóa sau khi nhập và tải lại danh sách thành công.

## Mặc định tìm kiếm web

1. Tài khoản quản trị mở **Cài đặt web** → **Sửa mặc định chung**, chỉnh các
   tham số rồi bấm **Lưu mặc định chung**. Các giá trị được lưu trong SQLite
   và tải khi mở trang chat hoặc mở lại menu cài đặt.
2. Người đã lưu cấu hình riêng trên trình duyệt có thể bấm **Dùng mặc định
   chung** để sử dụng cấu hình quản trị.
3. Với tên đăng nhập đã tồn tại nhưng chưa có quyền quản trị, thông tin trong
   `.env` phải khớp với SQLite để được cấp quyền khi khởi động. Có thể cấp
   quyền thủ công cho tài khoản có sẵn bằng
   `.venv/bin/python -m app.accounts grant-admin ten-dang-nhap`.

## ChromaDB vector storage

`app.services.chroma` provides `store_documents()` and `query_documents()` for
persisting document chunks and retrieving the most similar ones. ChromaDB uses
the existing embedding model and stores its local database under `data/chroma/`
by default. Set `CHROMA_DB_PATH` to change the storage directory and
`CHROMA_COLLECTION_NAME` to change the collection name.
Set `CHROMA_QUERY_CACHE_COLLECTION_NAME` to change the dedicated semantic
query-cache collection name.

Document storage and query helpers remain available in `app.services.chroma`.
The optional semantic query cache uses a separate ChromaDB collection and does
not read or store document chunks there.

Inspect stored records from the project root:

```bash
python test/console_chroma.py --limit 10
```

Use `--offset` to page through larger collections, for example
`python test/console_chroma.py --limit 10 --offset 10`.

Search the semantic query cache interactively:

```bash
python test/console_query_cache.py
```

The API server must be running. This console calls `POST /query-cache`, which
searches the cache without starting a web search. Use `--api-url` if the server
is not at `http://127.0.0.1:8000`.
Use `--model` to select the embedding model and `--n-results` to set the number
of nearest cache entries passed to the cross-encoder. The console displays each
compared query's cosine and cross-encoder scores and marks the selected entry.
Cache entries must still be within their TTL.

## Open the chat interface

Configure `GROQ_API_KEY` and `SERPAPI_API_KEY` in `.env`,
start the API with `python -m uvicorn app.main:app --reload`, then open
<http://127.0.0.1:8000/> in your browser.

If the chat reports `HTTP 429`, the selected provider is rate-limiting requests
or the account has reached a usage limit. Wait before retrying and check that
provider's usage and limits. A response that triggers web search can make two
requests in one chat turn.

## Test search from the console

Run the interactive console, which calls the search service directly:

```bash
python test/console_search.py
```

Enter a search query; leave it blank to exit. Optional settings:

```bash
python test/console_search.py --max-results 5 --region us-en --safesearch strict
```

The search service uses SerpApi's DuckDuckGo engine. Add `SERPAPI_API_KEY` to
`.env` before searching; get the key from your SerpApi account. Search settings
use `--region` in `country-language` format. The default `vn-vi` is mapped to
DuckDuckGo's supported `vn-en` region.

Found URLs are appended to `search_results.txt` in the current directory by
default. Choose a different output file with `--output`:

```bash
python test/console_search.py --output test/results/search.txt
```

## Test scraping from the console

Run the scraper to process every URL from `search_results.txt` using the
scrape service directly:

```bash
python test/console_scrape.py
```

To use a different file containing one URL per line:

```bash
python test/console_scrape.py --input test/results/search.txt
```

To scrape one URL directly:

```bash
python test/console_scrape.py https://www.python.org/about/
```

By default, the plain-text result is appended to `scraped_data.txt` in the current
directory. Choose a different output file with `--output`:

```bash
python test/console_scrape.py --output test/results/python.txt https://www.python.org/about/
```

The scraper continues after individual URL failures and returns a non-zero exit
code if any URL fails.

## Test embedding from the console

Start the API, then use the console to call the embedding and ranking endpoints:

```bash
python test/console_embed_rerank.py
```

The console calls `GET /embeddings/single` when using `--single`, and
`POST /ranking` to rank text records. It connects to `http://127.0.0.1:8000`
by default; use `--api-url` to choose another API server. For example:

```bash
python test/console_embed_rerank.py --single "Một câu tiếng Việt" \
  --api-url http://127.0.0.1:8000
```

## Chat with Groq from the console

Configure `GROQ_API_KEY` in `.env`, then run:

```bash
.venv/bin/python test/console_groq.py
```

Enter `/exit` to end the chat. The script also accepts `--model`,
`--temperature`, and `--max-tokens`.

Or test with a custom Vietnamese sentence:

```bash
python test/console_embed_rerank.py "Trí tuệ nhân tạo đang phát triển rất nhanh tại Việt Nam"
```

To search the text chunks in `scraped_data_processed.json`, run the same
command without a query and enter the search text when prompted. The script
sends the query and chunks to the ranking API, which uses BM25 and date proximity
to establish an initial order before cross-encoder reranking, then saves the
ranked records with a `relevance_score` field to
`scraped_data_ranked.json`:

```bash
python test/console_embed_rerank.py
```

You can provide the query and customize the input/output files:

```bash
python test/console_embed_rerank.py "tiến độ sân bay Long Thành" \
  --input scraped_data_processed.json \
  --output search_results_ranked.json
```

## Test paragraph chunking

Start the API:

```bash
python -m uvicorn app.main:app --reload
```

Then split text through the console client. The API prefers paragraph boundaries:

```bash
python test/console_tokenize.py
```

Or pass text directly and customize the chunk size and overlap (in characters):

```bash
python test/console_tokenize.py --chunk-size 1000 --chunk-overlap 100 "Đoạn văn thứ nhất.

Đoạn văn thứ hai."
```

The client can connect to a different API address with `--api-url`.

To process scraped JSON into a JSON file where each token-limited chunk is a
separate object with its text and source metadata, run:

```bash
python test/chunking.py --input scraped_data.txt --output scraped_data_processed.json --max-tokens 450
```

The script uses the `intfloat/multilingual-e5-small` tokenizer and includes
special tokens in the limit. The default is 450 tokens per chunk (the model
limit is 512). Each object in the output array has a `text` field for one chunk
and a `metadata` object containing the source record's metadata. Use `--model`
to select a different tokenizer.

Direct API request:

```bash
curl -X POST http://127.0.0.1:8000/chunks/split \
  -H "Content-Type: application/json" \
  -d '{"text":"Đoạn văn thứ nhất.\n\nĐoạn văn thứ hai.","metadata":{"source":"https://example.com","title":"Bài viết mẫu"},"chunk_size":1000,"chunk_overlap":100}'
```

Each entry in `chunks` contains one chunk's `text` and a `metadata` object
copied from the request. If omitted, `metadata` is an empty object.

## Endpoints

- `GET /` — welcome message
- `GET /` — chat interface, with `/chat` as an alias
- `POST /chat/groq` — send a chat request to Groq (requires `GROQ_API_KEY`)
- `POST /chat/groq/stream` — stream a Groq chat response as NDJSON
- `GET /search?q=FastAPI&max_results=10` — search DuckDuckGo through SerpApi (requires `SERPAPI_API_KEY`)
- `GET /scrape?url=https%3A%2F%2Fwww.python.org%2Fabout%2F` — extract webpage text and metadata with Trafilatura
- `POST /embeddings` — compute dense vector embeddings for a list of texts (default: `intfloat/multilingual-e5-small`, 384 dimensions); supports `text_type: "query" | "passage"` (default: `"passage"`)
- `GET /embeddings/single?text=...` — compute dense vector embedding for a single text; supports `text_type: "query" | "passage"` (default: `"query"`)
- `POST /ranking` — rank documents with BM25, date proximity, and cross-encoder reranking
- `POST /semantic-search` — search the web, scrape pages, split text into chunks, and rank by relevance
- `POST /query-cache` — search and rerank cached queries without running a web search
- `POST /chunks/split` — split text into paragraph-aware chunks using LangChain

Set `GROQ_API_KEY` in the local `.env` before starting the API. Groq defaults
to `qwen/qwen3.8-27b`. The model, temperature, and maximum output tokens can be
supplied in the request:

```bash
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

With `RAG_ACCESS_TOKEN` set in your shell, send a Groq chat request:

```bash
curl -X POST http://127.0.0.1:8000/chat/groq \
  -H "Authorization: Bearer $RAG_ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Xin chào!"}],"temperature":0.7}'
```

Open <http://127.0.0.1:8000/> to use the chat interface and select a Groq model.

The response contains the assistant `message`, the model used, and token `usage`
when provided by the selected provider.

The selected provider answers or asks for clarification in Markdown. When web
search is enabled and the provider needs external information, it emits a JSON
`search` action. The chat API runs semantic search for those queries and gives
the results to the provider for a Markdown answer with source links. Each
request includes the current date and time in the API server's timezone.
The Groq stream sends the Markdown answer in incremental chunks.

The semantic-search endpoint runs the complete web retrieval flow. It accepts a
query and optional search, chunking, and embedding settings:

```bash
curl -X POST http://127.0.0.1:8000/semantic-search \
  -H "Content-Type: application/json" \
  -d '{"query":"tiến độ sân bay Long Thành","max_results":3,"chunk_size":1000,"chunk_overlap":100}'
```

The response includes ranked results with source metadata and relevance scores;
each matching chunk remains a separate result. It also includes counts
for searched pages and chunks, and any pages that could not be scraped.
`step_timings` reports server-side elapsed seconds for search, scrape, chunking,
and ranking. A failed page does not prevent other search results
from being processed. The ranked results are returned in the API response
and are no longer saved to a file.

To export the ranked chunks saved by `test/console_embed_rerank.py` as Markdown
without running semantic search again, run:

```bash
python test/console_markdown_export.py
```

By default, this reads `test/output/scraped_data_ranked.json`, keeps each record
separate, writes the Markdown result to `test/output/scraped_data_markdown.md`,
and prints it to the console.

Start the API server, then run semantic search through `POST /semantic-search`:

```bash
python test/console_semantic_search.py
```

Enter a query when prompted, or pass it directly with optional search settings:

```bash
python test/console_semantic_search.py "tiến độ sân bay Long Thành" \
  --max-results 5 --chunk-size 1000 --chunk-overlap 100 \
  --output semantic_search_response.json
```

The console sends requests to `http://127.0.0.1:8000` by default. Use
`--api-url` to connect to a different API server.

The script prints processing counts, timing, and scrape failures without
printing ranked results or matched text. It can save the full result, including
ranked results and text, to a JSON file with `--output`.

The ranking endpoint accepts a query and documents in the same `text` and
`metadata` shape produced by `test/chunking.py`:

```bash
curl -X POST http://127.0.0.1:8000/ranking \
  -H "Content-Type: application/json" \
  -d '{"query":"tiến độ sân bay Long Thành","documents":[{"text":"Sân bay Long Thành đang được xây dựng.","metadata":{"source":"https://example.com","title":"Tiến độ sân bay"}},{"text":"Dự báo thời tiết ngày mai.","metadata":{"source":"https://example.org","title":"Thời tiết"}}]}'
```

The response contains the documents sorted from most to least relevant, with
their original metadata and a `relevance_score`. Documents are first ranked by
BM25 and date proximity, then reranked by a cross-encoder with date proximity
boosting the final score.

The search endpoint accepts `q` (required), `max_results` (1–50, default 1),
`region` (default `wt-wt`), and `safesearch` (`off`, `moderate`, or `strict`).
Search results are returned as a JSON array of URLs only. Upstream search
errors return HTTP 502.

The scrape endpoint accepts a publicly reachable HTTP(S) webpage URL and returns
Trafilatura's extracted JSON metadata with the article content in the `text`
field formatted as plain text. The console client prints and saves plain text.
The endpoint rejects non-public hosts, follows up to five redirects,
and limits downloaded pages to 5 MB.
Install the added dependencies with `pip install -r requirements.txt` before
starting the API.

## Current project structure

This checkout is a service-oriented scaffold. The main implementation modules
currently live under `app/services`; the active routes are registered in
`app/main.py`:

- `app/main.py` — app bootstrap and lifecycle setup
- `app/routers/chat_ui.py` — chat and login routes
- `app/routers/chat.py` — Groq chat and streaming endpoints
- `app/routers/embeddings.py` — `/embeddings`, `/embeddings/single`, and `/ranking` API routes
- `app/routers/semantic_search.py` — `/semantic-search` API route
- `app/routers/health.py` — `/health` route
- `app/services/search.py` — DuckDuckGo web search through SerpApi
- `app/services/scrape.py` — webpage extraction with Trafilatura
- `app/services/embeddings.py` — dense embedding logic
- `app/services/ranking.py` — BM25 and date-priority ranking logic
- `app/services/semantic_search.py` — end-to-end search/scrape/chunk/rank flow
- `app/services/chunks.py` — paragraph-aware chunking logic
- `app/services/chat.py` — shared provider-independent chat and RAG orchestration
- `app/services/groq.py` — Groq chat integration
- `app/services/markdown_export.py` — load ranked chunks and render them as Markdown
- `app/static/` — frontend assets for the chat UI
- `test/` — console scripts and validation helpers

The app remains a work in progress; only the routes listed above are currently
registered.
