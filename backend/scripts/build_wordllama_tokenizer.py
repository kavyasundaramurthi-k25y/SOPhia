"""Build WordLlama's Llama-2 tokenizer file without the Hugging Face Hub.

WordLlama ships its embedding weights inside the pip wheel but downloads the
tokenizer JSON from Hugging Face on first use. In air-gapped or restricted
networks run this script once: it fetches the Llama-2 SentencePiece model
from GitHub (karpathy/llama2.c), converts it to a `tokenizers` BPE JSON and
places it in the cache WordLlama reads. Output is verified token-for-token
against SentencePiece.

    pip install sentencepiece
    python backend/scripts/build_wordllama_tokenizer.py [--cache-dir .model_cache/wordllama]
"""

from __future__ import annotations

import argparse
import sys
import urllib.request
from pathlib import Path

URL = "https://raw.githubusercontent.com/karpathy/llama2.c/master/tokenizer.model"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache-dir", default=str(Path(__file__).resolve().parents[2].parent / ".model_cache" / "wordllama"))
    args = ap.parse_args()
    import sentencepiece as spm
    from tokenizers import AddedToken, Tokenizer, decoders, models, normalizers, processors

    out_dir = Path(args.cache_dir) / "tokenizers"
    out_dir.mkdir(parents=True, exist_ok=True)
    model_path = out_dir / "llama2_tokenizer.model"
    if not model_path.exists():
        urllib.request.urlretrieve(URL, model_path)  # noqa: S310 - fixed https URL
    sp = spm.SentencePieceProcessor(model_file=str(model_path))
    vocab = {sp.id_to_piece(i): i for i in range(sp.get_piece_size())}
    merges = []
    for piece, pid in vocab.items():
        for k in range(1, len(piece)):
            a, b = piece[:k], piece[k:]
            if a in vocab and b in vocab:
                merges.append((pid, vocab[a], vocab[b], a, b))
    merges.sort(key=lambda m: (m[0], m[1], m[2]))
    tok = Tokenizer(models.BPE(vocab=vocab, merges=[(a, b) for *_, a, b in merges], unk_token="<unk>",
                               fuse_unk=True, byte_fallback=True))
    tok.add_special_tokens([AddedToken(t, normalized=False, special=True) for t in ("<unk>", "<s>", "</s>")])
    tok.normalizer = normalizers.Sequence([normalizers.Prepend("▁"), normalizers.Replace(" ", "▁")])
    tok.decoder = decoders.Sequence([decoders.Replace("▁", " "), decoders.ByteFallback(), decoders.Fuse(),
                                     decoders.Strip(" ", 1, 0)])
    tok.post_processor = processors.TemplateProcessing(single="<s> $A", pair="<s> $A <s> $B", special_tokens=[("<s>", 1)])
    for s in ["Employees receive 18 annual paid leave days.", "SEV1 (OPS-SOP-007) – $4,500/day ₹"]:
        if tok.encode(s).ids != [1] + sp.encode(s):
            sys.exit("Tokenizer verification failed")
    dest = out_dir / "l2_supercat_tokenizer_config.json"
    tok.save(str(dest))
    print(f"wrote {dest}")


if __name__ == "__main__":
    main()
