import hashlib
from pathlib import Path

import pytest

from app.retrieval import weights


def test_explicit_download_rejects_unverified_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(weights, "DIRECTORY", tmp_path)
    monkeypatch.setattr(
        weights,
        "MANIFEST",
        {
            "model": "test",
            "revision": "pinned",
            "sha256": {"weights": hashlib.sha256(b"verified").hexdigest()},
        },
    )
    payload = b"corrupt"

    def fetch(args, check):
        assert check and args[-1].endswith("/resolve/pinned/weights")
        Path(args[-2]).write_bytes(payload)

    monkeypatch.setattr(weights.subprocess, "run", fetch)
    with pytest.raises(ValueError, match="Missing"):
        weights.verify_model()
    with pytest.raises(ValueError, match="checksum"):
        weights.verify_model(download=True)
    assert not list(tmp_path.iterdir())
    payload = b"verified"
    weights.verify_model(download=True)
    weights.verify_model()
    (tmp_path / "unlisted.py").touch()
    with pytest.raises(ValueError, match="Unexpected"):
        weights.verify_model()
