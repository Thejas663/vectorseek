"""Explicit, checksummed download. Loading the model never fetches files."""

import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile

from .evidence import Budget, Tokens

MANIFEST = json.loads(Path(__file__).with_name("minilm.json").read_bytes())
BACKEND = Path(__file__).resolve().parents[2]
DIRECTORY = BACKEND / "models" / "minilm" / MANIFEST["revision"]


def _matches(path: Path, expected: str) -> bool:
    if not path.is_file() or path.is_symlink():
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == expected


def tokenizer_budget() -> Budget:
    """Use just the pinned WordPiece files for lexical-only child boundaries."""
    from tokenizers import Tokenizer

    for name in ("tokenizer.json", "sentence_bert_config.json"):
        if not _matches(DIRECTORY / name, MANIFEST["sha256"][name]):
            raise ValueError(f"Missing or invalid {name}. Run ./scripts/demo-search.sh --setup.")
    limit = json.loads((DIRECTORY / "sentence_bert_config.json").read_bytes())["max_seq_length"]
    tokenizer = Tokenizer.from_file(str(DIRECTORY / "tokenizer.json"))
    tokenizer.no_truncation()
    tokenizer.no_padding()
    unknown = tokenizer.token_to_id("[UNK]")

    def tokenize(text: str) -> Tokens:
        encoded = tokenizer.encode(text, add_special_tokens=True)
        offsets = tuple(
            offset
            for offset, special in zip(encoded.offsets, encoded.special_tokens_mask, strict=True)
            if not special
        )
        return Tokens(len(encoded.ids), offsets, encoded.ids.count(unknown))

    return Budget(tokenize, limit)


def verify_model(*, download: bool = False) -> None:
    for name, digest in MANIFEST["sha256"].items():
        path = DIRECTORY / name
        if _matches(path, digest):
            continue
        if not download:
            raise ValueError(f"Missing or invalid {name}. Run ./scripts/demo-search.sh --setup.")
        url = f"https://huggingface.co/{MANIFEST['model']}/resolve/{MANIFEST['revision']}/{name}"
        path.parent.mkdir(exist_ok=True, parents=True)
        with NamedTemporaryFile(dir=path.parent, delete_on_close=False) as temp:
            temp.close()
            subprocess.run(
                [
                    "curl",
                    "-q",
                    "-fsSL",
                    "--proto",
                    "=https",
                    "--retry",
                    "2",
                    "--max-time",
                    "300",
                    "--output",
                    temp.name,
                    url,
                ],
                check=True,
            )
            if not _matches(Path(temp.name), digest):
                raise ValueError(f"Model checksum mismatch for {name}.")
            Path(temp.name).replace(path)
    extra = {p.relative_to(DIRECTORY).as_posix() for p in DIRECTORY.rglob("*") if p.is_file()}
    if extra != set(MANIFEST["sha256"]):
        raise ValueError("Unexpected model files. Use a clean pinned model directory.")
