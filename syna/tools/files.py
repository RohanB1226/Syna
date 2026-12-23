"""File management, document reading, duplicate detection, and folder organization tools."""

from __future__ import annotations

import hashlib
import os
import shutil
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from syna.config import SynaConfig
from syna.core.logger import get_logger
from syna.core.paths import get_user_folders, resolve_user_path
from syna.tools.base import ConfirmationPreview, ToolRegistry, ToolResult, ToolSpec

log = get_logger("tools.files")

_SKIP_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    "venv",
    ".venv",
    "$recycle.bin",
    "system volume information",
    "appdata",
}

_CATEGORY_MAP: Dict[str, str] = {
    # Images
    ".jpg": "Images",
    ".jpeg": "Images",
    ".png": "Images",
    ".gif": "Images",
    ".webp": "Images",
    ".bmp": "Images",
    ".svg": "Images",
    ".ico": "Images",
    ".heic": "Images",
    # Documents
    ".pdf": "Documents",
    ".doc": "Documents",
    ".docx": "Documents",
    ".txt": "Documents",
    ".rtf": "Documents",
    ".odt": "Documents",
    ".md": "Documents",
    # Spreadsheets
    ".xls": "Spreadsheets",
    ".xlsx": "Spreadsheets",
    ".csv": "Spreadsheets",
    ".ods": "Spreadsheets",
    # Presentations
    ".ppt": "Presentations",
    ".pptx": "Presentations",
    ".odp": "Presentations",
    # Videos
    ".mp4": "Videos",
    ".mkv": "Videos",
    ".avi": "Videos",
    ".mov": "Videos",
    ".wmv": "Videos",
    ".webm": "Videos",
    # Audio
    ".mp3": "Audio",
    ".wav": "Audio",
    ".flac": "Audio",
    ".aac": "Audio",
    ".ogg": "Audio",
    ".m4a": "Audio",
    # Archives
    ".zip": "Archives",
    ".rar": "Archives",
    ".7z": "Archives",
    ".tar": "Archives",
    ".gz": "Archives",
    # Installers
    ".exe": "Installers",
    ".msi": "Installers",
    ".msix": "Installers",
    # Code
    ".py": "Code",
    ".js": "Code",
    ".ts": "Code",
    ".html": "Code",
    ".css": "Code",
    ".json": "Code",
    ".xml": "Code",
    ".yaml": "Code",
    ".yml": "Code",
    ".sql": "Code",
    ".java": "Code",
    ".cpp": "Code",
    ".c": "Code",
    ".cs": "Code",
    ".go": "Code",
    ".rs": "Code",
    ".ps1": "Code",
    ".bat": "Code",
    ".sh": "Code",
}

_TEXT_EXTENSIONS = {
    ".txt", ".md", ".py", ".js", ".ts", ".json", ".csv", ".log", ".html", ".htm",
    ".xml", ".yaml", ".yml", ".ini", ".cfg", ".toml", ".css", ".sql", ".ps1", ".bat",
    ".java", ".c", ".cpp", ".h", ".cs", ".go", ".rs",
}


def _human_size(num_bytes: int) -> str:
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024.0:
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024.0
    return f"{value:.1f} PB"


def _file_info(path: Path) -> Dict[str, Any]:
    stat = path.stat()
    return {
        "name": path.name,
        "path": str(path),
        "is_dir": path.is_dir(),
        "size": stat.st_size if path.is_file() else 0,
        "size_human": _human_size(stat.st_size) if path.is_file() else "folder",
        "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
    }


def _sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _read_docx_text(path: Path, max_chars: int) -> str:
    """Extract text from .docx using only stdlib zipfile + XML."""
    parts: List[str] = []
    with zipfile.ZipFile(path, "r") as zf:
        if "word/document.xml" not in zf.namelist():
            return ""
        raw = zf.read("word/document.xml")
    root = ET.fromstring(raw)
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    for para in root.findall(".//w:p", ns):
        texts = [node.text for node in para.findall(".//w:t", ns) if node.text]
        if texts:
            parts.append("".join(texts))
        if sum(len(p) for p in parts) >= max_chars:
            break
    return "\n".join(parts)[:max_chars]


def _read_pdf_text(path: Path, max_chars: int) -> str:
    """Extract text from PDF using PySide6.QtPdf (already installed)."""
    try:
        from PySide6.QtPdf import QPdfDocument

        doc = QPdfDocument(None)
        err = doc.load(str(path))
        if err != QPdfDocument.Error.None_:
            return ""
        chunks: List[str] = []
        total = 0
        for page_idx in range(doc.pageCount()):
            selection = doc.getAllText(page_idx)
            page_text = selection.text().strip()
            if page_text:
                chunks.append(f"--- Page {page_idx + 1} ---\n{page_text}")
                total += len(page_text)
            if total >= max_chars:
                break
        doc.close()
        return "\n\n".join(chunks)[:max_chars]
    except Exception as exc:
        log.debug("PDF extraction failed for %s: %s", path, exc)
        return ""


def _build_org_plan(directory: Path) -> Dict[str, Any]:
    """Inspect top-level files in directory and propose safe categorized moves."""
    moves: List[Dict[str, str]] = []
    category_counts: Dict[str, int] = defaultdict(int)
    for entry in sorted(directory.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_file():
            continue
        if entry.name.startswith(".") or entry.name.lower() == "desktop.ini":
            continue
        ext = entry.suffix.lower()
        category = _CATEGORY_MAP.get(ext, "Other")
        target_dir = directory / category
        target_path = target_dir / entry.name
        moves.append(
            {
                "source": str(entry),
                "destination": str(target_path),
                "category": category,
                "filename": entry.name,
            }
        )
        category_counts[category] += 1
    return {
        "directory": str(directory),
        "total_files": len(moves),
        "categories": dict(sorted(category_counts.items())),
        "moves": moves,
    }


def _safe_unique_dest(dest: Path) -> Path:
    """Return a non-colliding path if dest already exists (never overwrite)."""
    if not dest.exists():
        return dest
    stem = dest.stem
    suffix = dest.suffix
    parent = dest.parent
    idx = 1
    while True:
        candidate = parent / f"{stem} ({idx}){suffix}"
        if not candidate.exists():
            return candidate
        idx += 1


def register_file_tools(registry: ToolRegistry, config: SynaConfig) -> None:
    """Register all file management tools."""

    def handle_list_dir(args: Dict[str, Any]) -> ToolResult:
        raw = args.get("path", "home")
        include_hidden = bool(args.get("include_hidden", False))
        directory = resolve_user_path(raw)
        if not directory.exists():
            return ToolResult(False, f"Folder '{directory}' does not exist.")
        if not directory.is_dir():
            return ToolResult(False, f"'{directory}' is a file, not a folder.")
        items = []
        for entry in sorted(directory.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
            if not include_hidden and entry.name.startswith("."):
                continue
            try:
                items.append(_file_info(entry))
            except OSError:
                continue
        return ToolResult(
            True,
            f"Listed {len(items)} items in '{directory}'.",
            {"directory": str(directory), "items": items[:100]},
        )

    def handle_search_files(args: Dict[str, Any]) -> ToolResult:
        query = str(args.get("query", "")).strip().lower()
        ext_filter = str(args.get("extension", "")).strip().lower()
        if ext_filter and not ext_filter.startswith("."):
            ext_filter = f".{ext_filter}"
        raw_dir = str(args.get("directory", "")).strip()
        max_results = min(int(args.get("max_results", 30) or 30), 100)

        roots = (
            [resolve_user_path(raw_dir)]
            if raw_dir
            else [
                get_user_folders()["downloads"],
                get_user_folders()["documents"],
                get_user_folders()["desktop"],
            ]
        )

        hits: List[Dict[str, Any]] = []
        for root in roots:
            if not root.exists():
                continue
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if d.lower() not in _SKIP_DIRS]
                for fname in filenames:
                    low = fname.lower()
                    if query and query not in low:
                        continue
                    if ext_filter and not low.endswith(ext_filter):
                        continue
                    full = Path(dirpath) / fname
                    try:
                        hits.append(_file_info(full))
                    except OSError:
                        continue
                    if len(hits) >= max_results:
                        return ToolResult(
                            True,
                            f"Found {len(hits)}+ matching files.",
                            {"files": hits},
                        )

        return ToolResult(
            True,
            f"Found {len(hits)} matching files.",
            {"files": hits},
        )

    def handle_search_content(args: Dict[str, Any]) -> ToolResult:
        query = str(args.get("query", "")).strip()
        if not query:
            return ToolResult(False, "Please provide text to search for.")
        q_low = query.lower()
        raw_dir = str(args.get("directory", "documents")).strip()
        root = resolve_user_path(raw_dir)
        max_results = min(int(args.get("max_results", 20) or 20), 50)
        if not root.exists():
            return ToolResult(False, f"Folder '{root}' does not exist.")

        matches: List[Dict[str, Any]] = []
        scanned = 0
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d.lower() not in _SKIP_DIRS]
            for fname in filenames:
                path = Path(dirpath) / fname
                if path.suffix.lower() not in _TEXT_EXTENSIONS:
                    continue
                try:
                    if path.stat().st_size > 2 * 1024 * 1024:
                        continue
                    scanned += 1
                    text = path.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                idx = text.lower().find(q_low)
                if idx != -1:
                    start = max(0, idx - 60)
                    end = min(len(text), idx + len(query) + 80)
                    snippet = text[start:end].replace("\n", " ").strip()
                    matches.append({"path": str(path), "name": path.name, "snippet": snippet})
                    if len(matches) >= max_results:
                        break
            if len(matches) >= max_results or scanned >= 1500:
                break

        return ToolResult(
            True,
            f"Found '{query}' in {len(matches)} file(s) (scanned {scanned}).",
            {"matches": matches},
        )

    def handle_open_file(args: Dict[str, Any]) -> ToolResult:
        raw = str(args.get("path", "")).strip()
        if not raw:
            return ToolResult(False, "No file path provided.")
        path = resolve_user_path(raw)
        if not path.exists():
            return ToolResult(False, f"Path '{path}' does not exist.")
        if os.name == "nt":
            os.startfile(str(path))  # type: ignore[attr-defined]
            return ToolResult(True, f"Opened '{path.name}'.", {"path": str(path)})
        return ToolResult(False, "Opening files is only implemented on Windows.")

    def handle_create_folder(args: Dict[str, Any]) -> ToolResult:
        raw = str(args.get("path", "")).strip()
        if not raw:
            return ToolResult(False, "No folder path provided.")
        path = resolve_user_path(raw)
        path.mkdir(parents=True, exist_ok=True)
        return ToolResult(True, f"Created folder '{path}'.", {"path": str(path)})

    def confirm_create_doc(args: Dict[str, Any]) -> Optional[ConfirmationPreview]:
        raw = str(args.get("path", "")).strip()
        if not raw:
            return None
        path = resolve_user_path(raw)
        if path.exists():
            return ConfirmationPreview(
                title=f"Overwrite existing file '{path.name}'?",
                details="A file already exists at this location. Confirm to overwrite it.",
                items=[str(path)],
            )
        return None

    def handle_create_doc(args: Dict[str, Any]) -> ToolResult:
        raw = str(args.get("path", "")).strip()
        content = str(args.get("content", ""))
        if not raw:
            return ToolResult(False, "No document path provided.")
        path = resolve_user_path(raw)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return ToolResult(
            True,
            f"Saved document '{path.name}' ({len(content)} chars).",
            {"path": str(path)},
        )

    def confirm_rename(args: Dict[str, Any]) -> Optional[ConfirmationPreview]:
        if not config.confirm_file_changes:
            return None
        src = resolve_user_path(str(args.get("path", "")))
        new_name = str(args.get("new_name", "")).strip()
        if not new_name:
            return None
        dst = src.parent / new_name
        note = "Rename this file/folder?"
        if dst.exists():
            note = "WARNING: Target already exists and will NOT be overwritten."
        return ConfirmationPreview(
            title=f"Rename '{src.name}' → '{new_name}'?",
            details=note,
            items=[f"{src}  →  {dst}"],
        )

    def handle_rename(args: Dict[str, Any]) -> ToolResult:
        src = resolve_user_path(str(args.get("path", "")))
        new_name = str(args.get("new_name", "")).strip()
        if not src.exists():
            return ToolResult(False, f"'{src}' does not exist.")
        if not new_name or "/" in new_name or "\\" in new_name:
            return ToolResult(False, "Invalid new filename.")
        dst = src.parent / new_name
        if dst.exists():
            return ToolResult(False, f"Target '{dst.name}' already exists; refused to overwrite.")
        src.rename(dst)
        return ToolResult(True, f"Renamed '{src.name}' to '{dst.name}'.", {"new_path": str(dst)})

    def confirm_move(args: Dict[str, Any]) -> Optional[ConfirmationPreview]:
        if not config.confirm_file_changes:
            return None
        moves = args.get("moves", [])
        if not isinstance(moves, list) or not moves:
            return None
        preview_items = [
            f"{Path(m['source']).name}  →  {m['destination']}"
            for m in moves[:15]
            if isinstance(m, dict) and "source" in m and "destination" in m
        ]
        if len(moves) > 15:
            preview_items.append(f"... and {len(moves) - 15} more move(s)")
        return ConfirmationPreview(
            title=f"Move {len(moves)} file(s)?",
            details="Existing files at the destination will never be overwritten (auto-renamed if needed).",
            items=preview_items,
        )

    def handle_move(args: Dict[str, Any]) -> ToolResult:
        moves = args.get("moves", [])
        if not isinstance(moves, list) or not moves:
            return ToolResult(False, "No file moves provided.")
        done = 0
        errors: List[str] = []
        for item in moves:
            if not isinstance(item, dict):
                continue
            src = resolve_user_path(str(item.get("source", "")))
            dst = resolve_user_path(str(item.get("destination", "")))
            if not src.exists():
                errors.append(f"Missing: {src.name}")
                continue
            if dst.exists() and dst.is_dir():
                dst = dst / src.name
            dst.parent.mkdir(parents=True, exist_ok=True)
            final_dst = _safe_unique_dest(dst)
            try:
                shutil.move(str(src), str(final_dst))
                done += 1
            except Exception as exc:
                errors.append(f"{src.name}: {exc}")
        return ToolResult(
            done > 0 or not errors,
            f"Moved {done} file(s)." + (f" ({len(errors)} skipped)" if errors else ""),
            {"moved": done, "errors": errors[:10]},
        )

    def handle_recent_downloads(args: Dict[str, Any]) -> ToolResult:
        limit = min(int(args.get("limit", 15) or 15), 50)
        days = int(args.get("days", 0) or 0)
        downloads = get_user_folders()["downloads"]
        if not downloads.exists():
            return ToolResult(False, f"Downloads folder not found at '{downloads}'.")
        cutoff = datetime.now() - timedelta(days=days) if days > 0 else None
        entries: List[tuple[float, Dict[str, Any]]] = []
        for p in downloads.iterdir():
            if not p.is_file():
                continue
            try:
                stat = p.stat()
                if cutoff and datetime.fromtimestamp(stat.st_mtime) < cutoff:
                    continue
                entries.append((stat.st_mtime, _file_info(p)))
            except OSError:
                continue
        entries.sort(key=lambda pair: pair[0], reverse=True)
        files = [info for _, info in entries[:limit]]
        return ToolResult(
            True,
            f"Found {len(files)} recent file(s) in Downloads.",
            {"directory": str(downloads), "files": files},
        )

    def handle_find_duplicates(args: Dict[str, Any]) -> ToolResult:
        raw_dir = str(args.get("directory", "downloads")).strip()
        min_size = max(int(args.get("min_size_bytes", 1) or 1), 1)
        root = resolve_user_path(raw_dir)
        if not root.exists():
            return ToolResult(False, f"Folder '{root}' does not exist.")

        by_size: Dict[int, List[Path]] = defaultdict(list)
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d.lower() not in _SKIP_DIRS]
            for fname in filenames:
                p = Path(dirpath) / fname
                try:
                    sz = p.stat().st_size
                    if sz >= min_size:
                        by_size[sz].append(p)
                except OSError:
                    continue

        groups: List[Dict[str, Any]] = []
        wasted_bytes = 0
        for sz, paths in by_size.items():
            if len(paths) < 2:
                continue
            by_hash: Dict[str, List[str]] = defaultdict(list)
            for p in paths:
                try:
                    digest = _sha256_file(p)
                    by_hash[digest].append(str(p))
                except OSError:
                    continue
            for digest, dup_paths in by_hash.items():
                if len(dup_paths) > 1:
                    wasted_bytes += sz * (len(dup_paths) - 1)
                    groups.append(
                        {
                            "size_human": _human_size(sz),
                            "count": len(dup_paths),
                            "files": dup_paths,
                        }
                    )
            if len(groups) >= 30:
                break

        return ToolResult(
            True,
            f"Found {len(groups)} duplicate group(s) (~{_human_size(wasted_bytes)} reclaimable).",
            {"groups": groups, "reclaimable": _human_size(wasted_bytes)},
        )

    def handle_read_document(args: Dict[str, Any]) -> ToolResult:
        raw = str(args.get("path", "")).strip()
        max_chars = min(int(args.get("max_chars", 4000) or 4000), 12000)
        if not raw:
            return ToolResult(False, "No document path provided.")
        path = resolve_user_path(raw)
        if not path.exists() or not path.is_file():
            return ToolResult(False, f"File '{path}' does not exist.")
        ext = path.suffix.lower()
        text = ""
        if ext == ".pdf":
            text = _read_pdf_text(path, max_chars)
        elif ext == ".docx":
            text = _read_docx_text(path, max_chars)
        elif ext in _TEXT_EXTENSIONS or path.stat().st_size < 256 * 1024:
            text = path.read_text(encoding="utf-8", errors="replace")[:max_chars]
        else:
            return ToolResult(
                False,
                f"Unsupported document type '{ext}' for text reading.",
            )
        if not text.strip():
            return ToolResult(True, f"'{path.name}' appears to contain no extractable text.", {"content": ""})
        return ToolResult(
            True,
            f"Read {len(text)} characters from '{path.name}'.",
            {"path": str(path), "name": path.name, "content": text},
        )

    def handle_plan_org(args: Dict[str, Any]) -> ToolResult:
        raw_dir = str(args.get("directory", "downloads")).strip()
        directory = resolve_user_path(raw_dir)
        if not directory.exists() or not directory.is_dir():
            return ToolResult(False, f"Folder '{directory}' does not exist.")
        plan = _build_org_plan(directory)
        if plan["total_files"] == 0:
            return ToolResult(
                True,
                f"'{directory}' is already tidy — no loose top-level files to organise.",
                plan,
            )
        preview = [
            f"{m['filename']} → {m['category']}/" for m in plan["moves"][:20]
        ]
        return ToolResult(
            True,
            f"Proposed organising {plan['total_files']} file(s) in '{directory}' into {len(plan['categories'])} folder(s).",
            {
                "directory": plan["directory"],
                "total_files": plan["total_files"],
                "categories": plan["categories"],
                "preview": preview,
                "note": "Present this plan to the user, then call apply_folder_organization when they want to proceed (it will ask for final confirmation).",
            },
        )

    def confirm_apply_org(args: Dict[str, Any]) -> Optional[ConfirmationPreview]:
        directory = resolve_user_path(str(args.get("directory", "downloads")))
        if not directory.exists() or not directory.is_dir():
            return None
        plan = _build_org_plan(directory)
        if plan["total_files"] == 0:
            return None
        lines = [
            f"{cat}: {count} file(s)" for cat, count in plan["categories"].items()
        ]
        lines.append("—")
        lines.extend(
            f"{m['filename']}  →  {m['category']}/" for m in plan["moves"][:12]
        )
        if plan["total_files"] > 12:
            lines.append(f"... and {plan['total_files'] - 12} more file(s)")
        return ConfirmationPreview(
            title=f"Organise {plan['total_files']} file(s) in {directory.name}?",
            details="SYNA will create category folders and move these files safely (no deletions, no overwrites).",
            items=lines,
        )

    def handle_apply_org(args: Dict[str, Any]) -> ToolResult:
        directory = resolve_user_path(str(args.get("directory", "downloads")))
        if not directory.exists() or not directory.is_dir():
            return ToolResult(False, f"Folder '{directory}' does not exist.")
        plan = _build_org_plan(directory)
        if plan["total_files"] == 0:
            return ToolResult(True, f"No loose files to move in '{directory}'.", {"moved": 0})
        moved = 0
        errors: List[str] = []
        for m in plan["moves"]:
            src = Path(m["source"])
            dst = Path(m["destination"])
            dst.parent.mkdir(parents=True, exist_ok=True)
            final_dst = _safe_unique_dest(dst)
            try:
                shutil.move(str(src), str(final_dst))
                moved += 1
            except Exception as exc:
                errors.append(f"{src.name}: {exc}")
        return ToolResult(
            moved > 0,
            f"Organised {moved} file(s) in '{directory}' into {len(plan['categories'])} folder(s).",
            {"moved": moved, "categories": plan["categories"], "errors": errors[:10]},
        )

    # Register all file tools
    def handle_open_folder(args: Dict[str, Any]) -> ToolResult:
        raw = str(args.get("path", "downloads")).strip()
        path = resolve_user_path(raw)
        if not path.exists():
            return ToolResult(False, f"Folder '{path}' does not exist.")
        if os.name == "nt":
            os.startfile(str(path))  # type: ignore[attr-defined]
            return ToolResult(True, f"Opened folder '{path.name}' in File Explorer.", {"path": str(path)})
        return ToolResult(False, "Opening folders is only implemented on Windows.")

    registry.register(ToolSpec(
        name="open_folder",
        description="Open a folder in Windows File Explorer so the user can SEE it on screen (e.g. 'open downloads' -> open_folder path='downloads'). Do NOT use list_directory when the user asks to open a folder.",
        parameters={
            "type": "object",
            "properties": {"path": {"type": "string", "description": "Friendly name ('downloads', 'desktop', 'documents', 'pictures', 'videos', 'music') or full path."}},
            "required": ["path"],
        },
        handler=handle_open_folder,
        category="files",
    ))

    registry.register(ToolSpec(
        name="list_directory",
        description="Read and list the filenames inside a folder as text (does NOT open File Explorer). Only use when the user asks what files are inside a folder.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Folder name or path."},
                "include_hidden": {"type": "boolean", "description": "Include dotfiles."},
            },
            "required": ["path"],
        },
        handler=handle_list_dir,
        category="files",
    ))

    registry.register(ToolSpec(
        name="search_files",
        description="Search for files by partial name and/or extension across Downloads, Documents, Desktop, or a specific folder.",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Substring to match in filename."},
                "extension": {"type": "string", "description": "Optional extension like 'pdf', 'png', or '.py'."},
                "directory": {"type": "string", "description": "Optional folder to restrict search."},
                "max_results": {"type": "integer", "description": "Max files to return (default 30)."},
            },
        },
        handler=handle_search_files,
        category="files",
    ))

    registry.register(ToolSpec(
        name="search_file_content",
        description="Search inside text/code/markdown/json/csv files for a keyword or phrase.",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Text to search for inside documents."},
                "directory": {"type": "string", "description": "Folder to search (default 'documents')."},
                "max_results": {"type": "integer", "description": "Max matches (default 20)."},
            },
            "required": ["query"],
        },
        handler=handle_search_content,
        category="files",
    ))

    registry.register(ToolSpec(
        name="open_file",
        description="Open a specific file or folder on screen in its default Windows application or File Explorer.",
        parameters={
            "type": "object",
            "properties": {"path": {"type": "string", "description": "File or folder path."}},
            "required": ["path"],
        },
        handler=handle_open_file,
        category="files",
    ))

    registry.register(ToolSpec(
        name="create_folder",
        description="Create a new folder (and parent folders if needed).",
        parameters={
            "type": "object",
            "properties": {"path": {"type": "string", "description": "Folder path to create."}},
            "required": ["path"],
        },
        handler=handle_create_folder,
        category="files",
    ))

    registry.register(ToolSpec(
        name="create_document",
        description="Create a text, markdown, code, JSON, or CSV document. Asks confirmation before overwriting an existing file.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Destination file path."},
                "content": {"type": "string", "description": "Text content to write."},
            },
            "required": ["path", "content"],
        },
        handler=handle_create_doc,
        category="files",
        confirm_builder=confirm_create_doc,
    ))

    registry.register(ToolSpec(
        name="rename_file",
        description="Rename a file or folder without overwriting existing targets. Asks confirmation first.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Full path of the file/folder."},
                "new_name": {"type": "string", "description": "New filename (no directory separators)."},
            },
            "required": ["path", "new_name"],
        },
        handler=handle_rename,
        category="files",
        risk_level="confirm",
        confirm_builder=confirm_rename,
    ))

    registry.register(ToolSpec(
        name="move_files",
        description="Move one or more files to new locations without overwriting. Asks user confirmation first.",
        parameters={
            "type": "object",
            "properties": {
                "moves": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "source": {"type": "string"},
                            "destination": {"type": "string"},
                        },
                        "required": ["source", "destination"],
                    },
                }
            },
            "required": ["moves"],
        },
        handler=handle_move,
        category="files",
        risk_level="confirm",
        confirm_builder=confirm_move,
    ))

    registry.register(ToolSpec(
        name="find_recent_downloads",
        description="List the most recently downloaded files in the user's Downloads folder.",
        parameters={
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Number of files to return (default 15)."},
                "days": {"type": "integer", "description": "Optional filter for files modified in last N days."},
            },
        },
        handler=handle_recent_downloads,
        category="files",
    ))

    registry.register(ToolSpec(
        name="find_duplicates",
        description="Identify duplicate files in a folder by content hash (SHA-256). Read-only; never deletes anything.",
        parameters={
            "type": "object",
            "properties": {
                "directory": {"type": "string", "description": "Folder to scan (default 'downloads')."},
                "min_size_bytes": {"type": "integer", "description": "Minimum file size to inspect."},
            },
        },
        handler=handle_find_duplicates,
        category="files",
    ))

    registry.register(ToolSpec(
        name="read_document",
        description="Read text content from a document (.txt, .md, .py, .json, .csv, .pdf, .docx, etc.) so SYNA can answer questions or summarize it.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Path to the document."},
                "max_chars": {"type": "integer", "description": "Max characters to read (default 4000)."},
            },
            "required": ["path"],
        },
        handler=handle_read_document,
        category="files",
    ))

    registry.register(ToolSpec(
        name="plan_folder_organization",
        description="Inspect a folder (e.g. 'downloads') and propose a safe category organization plan WITHOUT moving any files. Use this FIRST before applying.",
        parameters={
            "type": "object",
            "properties": {
                "directory": {"type": "string", "description": "Folder to inspect (default 'downloads')."},
            },
        },
        handler=handle_plan_org,
        category="files",
    ))

    registry.register(ToolSpec(
        name="apply_folder_organization",
        description="Organize loose files in a folder into category subfolders (Images, Documents, Videos, etc.). Always displays an interactive approval card before moving anything.",
        parameters={
            "type": "object",
            "properties": {
                "directory": {"type": "string", "description": "Folder to organize (default 'downloads')."},
            },
        },
        handler=handle_apply_org,
        category="files",
        risk_level="confirm",
        confirm_builder=confirm_apply_org,
    ))
