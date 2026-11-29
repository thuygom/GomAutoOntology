"""Two compatibility fixes for the pinned upstream 1.1.0 image; no new dependencies."""

from pathlib import Path


def replace_once(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        raise RuntimeError(f"Upstream changed: review patch for {path}")
    patched = text.replace(old, new, 1)
    compile(patched, str(path), "exec")
    path.write_text(patched)


# Bare GPT model IDs must reach OpenAI without a vendor prefix.
replace_once(
    Path("/app/auto_ontology/utils/llm_invoke.py"),
    'if model.startswith(("openai/", "azure/", "aws/")):',
    'if base_url.rstrip("/") == "https://api.openai.com/v1" or model.startswith(("openai/", "azure/", "aws/")):',
)

# NeMo's shared HTTP path serves both passage ingestion and query embeddings.
# shortcut: only the public OpenAI endpoint is covered; extend after testing regional endpoints.
replace_once(
    Path("/opt/venv/lib/python3.12/site-packages/nemo_retriever/models/inference/main_text_embed.py"),
    '    with httpx.Client(timeout=float(timeout_s)) as client:',
    '''    if url == "https://api.openai.com/v1/embeddings":
        for field in ("input_type", "truncate", "modality"):
            payload.pop(field, None)

    with httpx.Client(timeout=float(timeout_s)) as client:''',
)
