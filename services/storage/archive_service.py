import io
import posixpath
import re
import stat
import zipfile
from dataclasses import dataclass

from services.generation.validator import CodeValidator

MAX_ZIP_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB compressed upload limit
MAX_UNCOMPRESSED_TOTAL_BYTES = 10 * 1024 * 1024  # 10 MB total extracted limit
MAX_SINGLE_FILE_BYTES = 2 * 1024 * 1024  # 2 MB per file limit
MAX_ARCHIVE_ENTRIES = 50
MAX_COMPRESSION_RATIO = 100

ALLOWED_EXTENSIONS = {
    ".html",
    ".htm",
    ".css",
    ".js",
    ".txt",
    ".md",
    ".json",
    ".svg",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".ico",
    ".woff",
    ".woff2",
}

FORBIDDEN_NESTED_ARCHIVES = {".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar"}


class ArchiveValidationError(Exception):
    """Raised when an uploaded ZIP archive fails security or content validation."""


@dataclass(frozen=True)
class ImportedProjectFiles:
    html_content: str
    css_content: str
    js_content: str
    imported_files: list[str]


class ArchiveService:
    @staticmethod
    def _sanitize_member_path(raw_name: str) -> str:
        if "\x00" in raw_name:
            raise ArchiveValidationError("Archive contains an invalid null byte in filename.")

        normalized = raw_name.replace("\\", "/")
        if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
            raise ArchiveValidationError(f"Absolute path not allowed in archive: {raw_name}")

        cleaned = posixpath.normpath(normalized)
        if cleaned in (".", "..") or cleaned.startswith("../") or "/../" in cleaned:
            raise ArchiveValidationError(f"Path traversal detected in archive: {raw_name}")

        return cleaned

    @staticmethod
    def _is_symlink(info: zipfile.ZipInfo) -> bool:
        mode = info.external_attr >> 16
        return stat.S_ISLNK(mode)

    @staticmethod
    def _read_bounded(zf: zipfile.ZipFile, info: zipfile.ZipInfo, max_bytes: int) -> bytes:
        chunks: list[bytes] = []
        total = 0
        with zf.open(info, "r") as handle:
            while True:
                chunk = handle.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise ArchiveValidationError(
                        "Decompressed archive content exceeds maximum allowed size."
                    )
                chunks.append(chunk)
        return b"".join(chunks)

    @classmethod
    def parse_import_zip(cls, uploaded_file) -> ImportedProjectFiles:
        if uploaded_file is None:
            raise ArchiveValidationError("A ZIP archive file is required.")

        if uploaded_file.size > MAX_ZIP_UPLOAD_BYTES:
            raise ArchiveValidationError("ZIP archive exceeds the 5 MB upload limit.")

        raw_bytes = uploaded_file.read()
        if not raw_bytes:
            raise ArchiveValidationError("Uploaded ZIP archive is empty.")

        if len(raw_bytes) > MAX_ZIP_UPLOAD_BYTES:
            raise ArchiveValidationError("ZIP archive exceeds the 5 MB upload limit.")

        buffer = io.BytesIO(raw_bytes)
        if not zipfile.is_zipfile(buffer):
            raise ArchiveValidationError("Uploaded file is not a valid ZIP archive.")

        buffer.seek(0)
        html_files: dict[str, str] = {}
        css_files: dict[str, str] = {}
        js_files: dict[str, str] = {}
        imported_paths: list[str] = []
        total_uncompressed = 0

        try:
            with zipfile.ZipFile(buffer, "r") as zf:
                infos = zf.infolist()
                if len(infos) > MAX_ARCHIVE_ENTRIES:
                    raise ArchiveValidationError(
                        f"Archive contains too many entries (maximum {MAX_ARCHIVE_ENTRIES})."
                    )

                for info in infos:
                    if info.is_dir():
                        continue

                    if cls._is_symlink(info):
                        raise ArchiveValidationError(
                            f"Symlinks are not allowed in archive: {info.filename}"
                        )

                    clean_path = cls._sanitize_member_path(info.filename)

                    # Skip macOS metadata folders
                    if clean_path.startswith("__MACOSX/") or posixpath.basename(
                        clean_path
                    ).startswith("._"):
                        continue

                    ext = posixpath.splitext(clean_path)[1].lower()
                    if ext in FORBIDDEN_NESTED_ARCHIVES:
                        raise ArchiveValidationError(
                            f"Nested archives are not allowed: {clean_path}"
                        )

                    if ext not in ALLOWED_EXTENSIONS:
                        raise ArchiveValidationError(
                            f"Unsupported or unsafe file type in archive: {clean_path}"
                        )

                    if info.file_size > MAX_SINGLE_FILE_BYTES:
                        raise ArchiveValidationError(
                            f"File exceeds the 2 MB size limit: {clean_path}"
                        )

                    if info.compress_size > 0:
                        ratio = info.file_size / info.compress_size
                        if ratio > MAX_COMPRESSION_RATIO and info.file_size > 100_000:
                            raise ArchiveValidationError(
                                "Suspicious compression ratio detected (potential ZIP bomb)."
                            )

                    remaining_budget = MAX_UNCOMPRESSED_TOTAL_BYTES - total_uncompressed
                    if remaining_budget <= 0:
                        raise ArchiveValidationError(
                            "Total uncompressed archive size exceeds the 10 MB limit."
                        )

                    content_bytes = cls._read_bounded(
                        zf, info, min(MAX_SINGLE_FILE_BYTES, remaining_budget)
                    )
                    total_uncompressed += len(content_bytes)
                    imported_paths.append(clean_path)

                    if ext in (".html", ".htm", ".css", ".js"):
                        try:
                            text = content_bytes.decode("utf-8")
                        except UnicodeDecodeError as exc:
                            raise ArchiveValidationError(
                                f"File must be valid UTF-8 text: {clean_path}"
                            ) from exc

                        if ext in (".html", ".htm"):
                            html_files[clean_path] = text
                        elif ext == ".css":
                            css_files[clean_path] = text
                        elif ext == ".js":
                            js_files[clean_path] = text

        except zipfile.BadZipFile as exc:
            raise ArchiveValidationError("Corrupted or unreadable ZIP archive.") from exc

        if not html_files:
            raise ArchiveValidationError(
                "ZIP archive must contain at least one HTML file (e.g. index.html)."
            )

        # Prefer index.html at root or shallowest depth
        html_key = sorted(
            html_files.keys(),
            key=lambda p: (posixpath.basename(p).lower() != "index.html", p.count("/"), p),
        )[0]
        html_content = html_files[html_key]

        css_content = "\n\n".join(css_files[k] for k in sorted(css_files.keys()))
        if not css_content.strip():
            css_content = "/* Imported project stylesheet */\n"

        js_content = "\n\n".join(js_files[k] for k in sorted(js_files.keys()))

        CodeValidator.validate(html_content, css_content, js_content)

        return ImportedProjectFiles(
            html_content=html_content,
            css_content=css_content,
            js_content=js_content,
            imported_files=imported_paths,
        )

    @staticmethod
    def build_export_zip(
        *,
        project_name: str,
        html_content: str,
        css_content: str,
        js_content: str,
    ) -> bytes:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("index.html", html_content or "")
            zf.writestr("styles.css", css_content or "")
            zf.writestr("script.js", js_content or "")
            zf.writestr(
                "README.txt",
                f"{project_name}\nExported from PixelForge AI.\n"
                "Open index.html in any modern browser to view your website.\n",
            )
        buffer.seek(0)
        return buffer.getvalue()

    @staticmethod
    def safe_filename(project_name: str) -> str:
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", project_name.strip()).strip("-").lower()
        return f"{slug or 'pixelforge-project'}.zip"