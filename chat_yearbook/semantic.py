"""Optional offline passage search for a local BERT-like ONNX model."""

from __future__ import annotations

from pathlib import Path

from .model import InputError


def embeddings(model_dir, documents):
    """Encode to a unit-length matrix without persisting documents or vectors."""
    if not documents:
        raise InputError("没有可编码的片段。")
    root = Path(model_dir)
    model = root / "model.onnx"
    tokenizer = root / "tokenizer.json"
    if not all(p.is_file() for p in (model, tokenizer)):
        raise InputError("模型目录需要 model.onnx 和 tokenizer.json。")
    try:
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
    except ImportError:
        raise InputError("请先安装可选依赖 pip install '.[semantic]'。") from None
    try:
        tok = Tokenizer.from_file(str(tokenizer))
        tok.enable_truncation(max_length=256)
        tok.enable_padding(pad_id=tok.token_to_id("[PAD]") or 0)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.log_severity_level = 4
        session = ort.InferenceSession(
            str(model), sess_options=opts, providers=["CPUExecutionProvider"]
        )
        fields = {i.name for i in session.get_inputs()}
        keys = {
            "input_ids": "ids",
            "attention_mask": "attention_mask",
            "token_type_ids": "type_ids",
        }
        if "input_ids" not in fields or not fields <= set(keys):
            raise ValueError

        def encode(texts):
            enc = tok.encode_batch(texts)
            batch = {
                k: np.asarray([getattr(row, keys[k]) for row in enc], dtype=np.int64)
                for k in fields
            }
            vectors = session.run(None, batch)[0]
            if vectors.ndim == 3:
                vectors = vectors[:, 0, :]
            if vectors.ndim != 2 or len(vectors) != len(texts) or not np.isfinite(vectors).all():
                raise ValueError
            return vectors / np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)

        batches = [
            encode(documents[offset : offset + 16]) for offset in range(0, len(documents), 16)
        ]
        return np.concatenate(batches, axis=0)
    except Exception:
        # Third-party exceptions can contain tokens, text or full local paths.
        raise InputError("本地模型读取或推理失败，请核对模型和分词器。") from None


def cosine(model_dir, query, documents):
    """Return raw cosine similarities for the local search backend."""
    matrix = embeddings(model_dir, [query, *documents])
    return (matrix[1:] @ matrix[0]).tolist()
