"""Unit tests for common/hashing.py — file and canonical-JSON hashes."""

from pathlib import Path

from job_finder.common.hashing import file_sha256, json_hash


class TestFileSha256:
    """Pins that the hash is over the exact bytes."""

    def test_known_value(self, tmp_path: Path) -> None:
        """Positive: matches the sha256 of the bytes 'abc'."""
        path = tmp_path / "f"
        path.write_bytes(b"abc")
        assert file_sha256(path) == (
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        )

    def test_line_endings_change_the_hash(self, tmp_path: Path) -> None:
        """Negative: CRLF and LF versions of a text differ (why raw/ is -text)."""
        lf, crlf = tmp_path / "lf", tmp_path / "crlf"
        lf.write_bytes(b"a\nb\n")
        crlf.write_bytes(b"a\r\nb\r\n")
        assert file_sha256(lf) != file_sha256(crlf)


class TestJsonHash:
    """Pins the canonical form: stored translation hashes depend on it."""

    def test_known_value(self) -> None:
        """Positive: sorted keys, compact separators, raw Unicode."""
        # sha256 of the bytes '{"a":"ł","b":1}'
        assert json_hash({"b": 1, "a": "ł"}) == (
            "56807343260bbf482ced2ee253896e74237e0d3fb1c2d26dc3b8cf67e75a0ea9"
        )

    def test_key_order_does_not_matter(self) -> None:
        """Positive: the same mapping in another order hashes the same."""
        assert json_hash({"a": 1, "b": [1, 2]}) == json_hash({"b": [1, 2], "a": 1})

    def test_content_matters(self) -> None:
        """Negative: a changed value or list order changes the hash."""
        assert json_hash({"a": [1, 2]}) != json_hash({"a": [2, 1]})
