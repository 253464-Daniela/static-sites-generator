from typing import Protocol, Dict, Any, List, Optional, Tuple
from src.core.entities import Artifact, Page


class ManageArtifactsPort(Protocol):
    """Inbound Port for artifact inspection, integrity verification, lifecycle and content serving"""

    def get_content(self, page_id: str) -> Tuple[bytes, str]:
        """Returns (content_bytes, mime_type)"""
        ...

    def verify_integrity(self, page_id: str, auto_repair: bool = True) -> Dict[str, Any]:
        """Verifies disk existence and SHA-256 hash match, auto-recovering if needed"""
        ...

    def rebuild(self, page_id: str) -> Artifact:
        """Forces a rebuild from the stored immutable snapshot"""
        ...

    def list_pages(
        self,
        status: Optional[str] = None,
        content_type: Optional[str] = None,
        cursor: Optional[str] = None,
        limit: int = 20,
    ) -> Tuple[List[Page], Optional[str]]:
        ...

    def publish_page(self, page_id: str) -> Page:
        ...

    def archive_page(self, page_id: str) -> Page:
        ...

    def delete_page(self, page_id: str) -> None:
        ...
