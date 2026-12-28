import hmac
import os
import tempfile
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Header, HTTPException, status

from app.db.config import get_data_dir
from scripts.export_data import export_all

router = APIRouter(
    prefix="/admin",
    tags=["Admin"],
)


def _require_admin_export(x_admin_export_key: Optional[str]) -> None:
    enabled = os.getenv("ENABLE_ADMIN_EXPORT", "false").strip().lower() in {"1", "true", "yes"}
    if not enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")

    expected = os.getenv("ADMIN_EXPORT_SECRET", "").strip()
    if not expected or not x_admin_export_key or not hmac.compare_digest(x_admin_export_key, expected):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden.")


@router.post("/export-snapshot")
def export_local_snapshot(
    x_admin_export_key: Optional[str] = Header(default=None),
):
    """Disabled by default; creates a verified snapshot only when explicitly enabled with secret."""
    _require_admin_export(x_admin_export_key)

    data_dir = get_data_dir()
    sqlite_path = Path(os.getenv("NEXUS_DB_PATH", str(data_dir / "nexus.db")))
    chroma_dir = Path(os.getenv("CHROMA_PERSIST_DIR", str(data_dir / "chroma_db")))
    uploads_dir = Path(os.getenv("UPLOAD_DIR", str(data_dir / "uploads")))

    with tempfile.TemporaryDirectory() as tmp_dir:
        manifest = export_all(
            sqlite_path=sqlite_path,
            chroma_dir=chroma_dir,
            uploads_dir=uploads_dir,
            output_dir=Path(tmp_dir) / "snapshot",
        )
        return {
            "schema_version": manifest["schema_version"],
            "exported_at": manifest["exported_at"],
            "counts": manifest["counts"],
            "data_sha256": manifest["data_sha256"],
        }
