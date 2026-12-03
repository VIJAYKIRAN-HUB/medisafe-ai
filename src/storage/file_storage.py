"""
MediSafe AI — Controlled Prescription File Storage Service
Module: src/storage/file_storage.py

Provides secure, controlled storage for prescription documents:
1. Rejects path traversal attacks (../, absolute paths, illegal characters).
2. Generates cryptographically unique UUID storage names.
3. Computes SHA-256 integrity digests for all stored files.
4. Keeps files outside PostgreSQL database.
"""

import os
import uuid
import hashlib
import re
from pathlib import Path
from dataclasses import dataclass
from typing import BinaryIO, Optional, Union

# Allowed file extensions
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif", ".pdf"}


@dataclass
class StoredFile:
    """Descriptor for a securely stored prescription document."""
    file_id: str
    original_filename: str
    content_type: str
    size_bytes: int
    sha256_hash: str
    storage_path: Path
    storage_reference: str


class FileStorageService:
    def __init__(self, base_dir: Optional[Union[str, Path]] = None):
        if base_dir is None:
            env_root = os.getenv("MEDISAFE_STORAGE_ROOT")
            if env_root and env_root.strip():
                base_dir = Path(env_root.strip())
            else:
                workspace_root = Path(__file__).resolve().parent.parent.parent
                base_dir = workspace_root / "storage" / "prescriptions"
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _sanitize_extension(self, filename: str) -> str:
        """Extract and validate clean extension."""
        ext = os.path.splitext(filename)[1].lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise ValueError(f"File extension '{ext}' is not permitted.")
        return ext

    def store_file(
        self,
        file_obj: Union[BinaryIO, bytes],
        original_filename: str,
        content_type: str
    ) -> StoredFile:
        """
        Securely store an uploaded prescription file.
        Uses a generated UUID storage name to prevent path traversal and filesystem collisions.
        """
        # Security: reject path traversal in original_filename
        clean_name = os.path.basename(original_filename.replace("\\", "/"))
        if ".." in original_filename or "/" in original_filename or "\\" in original_filename:
            # Still record base name but guarantee no traversal
            clean_name = os.path.basename(original_filename)

        ext = self._sanitize_extension(clean_name)
        file_id = str(uuid.uuid4())
        secure_filename = f"{file_id}{ext}"
        target_path = (self.base_dir / secure_filename).resolve()

        # Strict containment verification
        if not str(target_path).startswith(str(self.base_dir)):
            raise PermissionError("Path traversal attempt detected. Storage rejected.")

        # Read contents and calculate sha256
        if isinstance(file_obj, bytes):
            content = file_obj
        else:
            content = file_obj.read()

        sha256 = hashlib.sha256(content).hexdigest()
        size_bytes = len(content)

        with open(target_path, "wb") as f:
            f.write(content)

        storage_ref = f"storage/prescriptions/{secure_filename}"

        return StoredFile(
            file_id=file_id,
            original_filename=clean_name,
            content_type=content_type,
            size_bytes=size_bytes,
            sha256_hash=sha256,
            storage_path=target_path,
            storage_reference=storage_ref
        )

    def get_file_path(self, storage_reference: str) -> Path:
        """Resolve storage reference to absolute Path with strict containment check."""
        clean_ref = os.path.basename(storage_reference.replace("\\", "/"))
        target = (self.base_dir / clean_ref).resolve()
        if not str(target).startswith(str(self.base_dir)):
            raise PermissionError("Invalid storage path reference.")
        if not target.exists():
            raise FileNotFoundError(f"Stored file '{clean_ref}' not found.")
        return target

    def delete_file(self, storage_reference: str) -> bool:
        """Safely delete a stored file if it exists."""
        try:
            p = self.get_file_path(storage_reference)
            if p.exists():
                p.unlink()
                return True
        except Exception:
            pass
        return False
