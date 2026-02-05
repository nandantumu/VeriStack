---
name: Granite Docling VLM parsing
overview: Add an optional PDF parsing path using the Docling VLM pipeline with Granite Docling 258M via a remote Ollama API, selectable via environment variable, and document adding the model to Ollama.
todos: []
isProject: false
---

# Granite Docling VLM parsing

## Current state

- [api/ingestion/pdf_extractor.py](api/ingestion/pdf_extractor.py) uses Docling’s **threaded PDF pipeline** (`ThreadedPdfPipelineOptions`). It never sets `pipeline_cls`, so the default `StandardPdfPipeline` is used.
- Docling 2.72+ provides the **VLM pipeline** and a **preset-based API** for remote models ([Docling VLM pipeline with remote model](https://docling-project.github.io/docling/examples/vlm_pipeline_api_model/), [Ollama Granite Docling](https://ollama.com/ibm/granite-docling)): `VlmPipeline`, `VlmPipelineOptions`, `VlmConvertOptions.from_preset("granite_docling", ...)`, and `ApiVlmEngineOptions(runtime_type=VlmEngineType.API_OLLAMA)` (or `VlmEngineType.API` with custom URL for Docker).
- The worker runs in Docker; Ollama is already a service (`ollama`) in [docker-compose.yml](docker-compose.yml). The worker must call the Ollama API at `http://ollama:11434/v1/chat/completions`, not localhost.

## Approach

- Add an **env-driven pipeline mode** (e.g. `DOCLING_PIPELINE=standard` | `vlm`). When `vlm`, use the **remote model** path: VLM pipeline with Ollama as the API backend (no local Transformers or model download in the worker).
- Use the **preset-based API**: `VlmConvertOptions.from_preset("granite_docling", engine_options=ApiVlmEngineOptions(...))` and `VlmPipelineOptions(vlm_options=..., enable_remote_services=True)`. For Docker, set the Ollama URL from env (e.g. `DOCLING_VLM_OLLAMA_URL=http://ollama:11434/v1/chat/completions`) via a custom URL in the engine options.
- **Add the model to Ollama**: Document (and optionally script) pulling the Granite Docling model in Ollama so it is available when using the VLM pipeline.
- **No change** to the extractor contract: `extract()` still returns `{ "text", "pages", "page_count" }`. Chunked conversion remains valid.

## Implementation steps

### 1. Pipeline selection and VLM branch in the extractor

- In [api/ingestion/pdf_extractor.py](api/ingestion/pdf_extractor.py):
  - Read an env var (e.g. `DOCLING_PIPELINE`, values `standard` | `vlm`). Default `standard`.
  - **Standard path (unchanged):** Keep building `ThreadedPdfPipelineOptions` and `PdfFormatOption(pipeline_options=pipeline_options)` (current code).
  - **VLM path (remote Ollama):**
    - Imports: `VlmPipeline` from `docling.pipeline.vlm_pipeline`; `VlmConvertOptions`, `VlmPipelineOptions` from `docling.datamodel.pipeline_options`; `ApiVlmEngineOptions`, `VlmEngineType` from `docling.datamodel.vlm_engine_options`.
    - Build VLM options with the preset API: `vlm_options = VlmConvertOptions.from_preset("granite_docling", engine_options=ApiVlmEngineOptions(...))`. For the Ollama URL (Docker vs localhost), use env `DOCLING_VLM_OLLAMA_URL` (default `http://localhost:11434/v1/chat/completions`; in Docker set `http://ollama:11434/v1/chat/completions`). If the installed Docling allows overriding the URL for `VlmEngineType.API_OLLAMA`, pass that URL into `ApiVlmEngineOptions`; otherwise use `VlmEngineType.API` (generic) with `url=os.getenv("DOCLING_VLM_OLLAMA_URL", "http://localhost:11434/v1/chat/completions")` and `params={"model": "ibm/granite-docling:258m", ...}` (see [VLM pipeline with remote model](https://docling-project.github.io/docling/examples/vlm_pipeline_api_model/) VLLM example for the pattern). Set `timeout=90` (or from env).
    - Build `pipeline_options = VlmPipelineOptions(vlm_options=vlm_options, enable_remote_services=True)` and `PdfFormatOption(pipeline_cls=VlmPipeline, pipeline_options=pipeline_options)`, then `DocumentConverter(format_options={InputFormat.PDF: pdf_format_option})`.
  - Use a single `DocumentConverter` built in `__init__`; no change to `_extract_impl` / `_extract_full` logic.

**Note:** If your installed Docling does not expose `VlmConvertOptions` or `docling.datamodel.vlm_engine_options`, the package may be an older minor; check the docling version and the [remote model example](https://docling-project.github.io/docling/examples/vlm_pipeline_api_model/) for the exact module paths. Legacy approach (if needed): `vlm_model_specs.GRANITEDOCLING_OLLAMA` with `model_copy` and URL override.

### 2. Add the model to Ollama

- **One-time setup:** Per [Ollama Granite Docling](https://ollama.com/ibm/granite-docling): run `ollama pull ibm/granite-docling:258m` (or `ollama pull ibm/granite-docling` for latest).
- **Documentation:** When using `DOCLING_PIPELINE=vlm`, document that Ollama must be running and the model pulled. For **Docker**: run `docker compose exec ollama ollama pull ibm/granite-docling:258m` after starting the stack. Add to README or a "VLM setup" section.
- **Optional:** Add script `scripts/pull_ollama_granite_docling.sh` that runs the pull (Docker or local Ollama).

### 3. Environment and documentation

- Add to [.env.example](.env.example): `DOCLING_PIPELINE=standard` (default); comment that `vlm` uses Granite Docling via Ollama (requires `ollama pull ibm/granite-docling:258m`). Add `DOCLING_VLM_OLLAMA_URL=http://localhost:11434/v1/chat/completions` (Docker worker: `http://ollama:11434/v1/chat/completions`).
- In [docker-compose.yml](docker-compose.yml), for the worker when using VLM: set `DOCLING_PIPELINE=vlm` and `DOCLING_VLM_OLLAMA_URL=http://ollama:11434/v1/chat/completions`; add commented lines for users to uncomment.
- README or AGENTS.md: when using VLM, worker calls Ollama API; ensure Ollama is running and has pulled `ibm/granite-docling:258m`.

### 4. Dependencies

- No new Python dependencies. With remote Ollama, the worker only calls the Ollama HTTP API; the model runs in Ollama, so there is no Hugging Face or Transformers model download in the worker. `docling[asr,vlm]` is already in [api/pyproject.toml](api/pyproject.toml).

### 5. Testing

- Existing tests in [api/tests/test_pdf_extractor.py](api/tests/test_pdf_extractor.py) mock `DocumentConverter`. They should still pass: the extractor’s public interface is unchanged, and the mock does not care which pipeline class is used.
- Optionally add a test that, with an env patch to `DOCLING_PIPELINE=vlm`, verifies that the extractor is constructed without error and that the converter is built with `VlmPipeline` and `VlmPipelineOptions` (e.g. by asserting on the format_options or pipeline_options used in the mock). No need for a real PDF or model download in the default test suite.

## Behaviour summary


| Mode                                  | Pipeline               | Model / behaviour                                                                             |
| ------------------------------------- | ---------------------- | --------------------------------------------------------------------------------------------- |
| `DOCLING_PIPELINE=standard` (default) | Threaded PDF (current) | docling-parse + layout; optional code/formula/picture enrichments                             |
| `DOCLING_PIPELINE=vlm`                | VLM                    | ibm-granite/granite-docling-258M, “Convert this page to docling.” → doctags → DoclingDocument |


After implementation, rebuild and recreate containers per [AGENTS.md](AGENTS.md) so the worker runs with the new code and env (e.g. `docker compose down && docker compose up --build -d`).

## Optional follow-ups (out of scope for this plan)

- Allow choosing a different VLM preset (e.g. SmolDocling) via env.
- Tuning VLM options (e.g. `scale`, `max_new_tokens`) via env for the worker.
- Running VLM on CPU with a warning for slow performance.

