"""Shared PDF-decryption helper used by every statement parser in this app."""

import io

from pypdf import PdfReader, PdfWriter


class PdfDecryptError(Exception):
    pass


def decrypt_if_needed(file_bytes: bytes, password: str | None) -> bytes:
    """Return unencrypted PDF bytes, decrypting with `password` if required."""
    reader = PdfReader(io.BytesIO(file_bytes))
    if not reader.is_encrypted:
        return file_bytes
    if not password:
        raise PdfDecryptError("This PDF is password-protected. Please provide the password.")
    if reader.decrypt(password) == 0:
        raise PdfDecryptError("Incorrect password for this PDF.")

    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
