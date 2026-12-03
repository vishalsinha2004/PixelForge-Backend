import difflib
from dataclasses import dataclass

from services.gemini.client import TargetedEditSchema
from services.generation.validator import CodeValidator


@dataclass(frozen=True)
class PatchResult:
    html_content: str
    css_content: str
    js_content: str
    change_summary: str
    modified_files: list[str]
    diffs: dict[str, str]


class PatchService:
    @staticmethod
    def _build_diff(filename: str, before: str, after: str) -> str:
        if before == after:
            return ""
        diff_lines = difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=f"a/{filename}",
            tofile=f"b/{filename}",
            n=3,
        )
        return "".join(diff_lines)

    @classmethod
    def apply_targeted_edit(
        cls,
        *,
        current_html: str,
        current_css: str,
        current_js: str,
        edit: TargetedEditSchema,
    ) -> PatchResult:
        next_html = edit.html_content if edit.html_content is not None else current_html
        next_css = edit.css_content if edit.css_content is not None else current_css
        next_js = edit.js_content if edit.js_content is not None else current_js

        # Validate merged output before returning or saving
        CodeValidator.validate(next_html, next_css, next_js)

        file_pairs = [
            ("index.html", current_html, next_html),
            ("styles.css", current_css, next_css),
            ("script.js", current_js, next_js),
        ]

        diffs: dict[str, str] = {}
        actual_modified: list[str] = []

        for filename, before, after in file_pairs:
            diff_text = cls._build_diff(filename, before, after)
            if diff_text:
                diffs[filename] = diff_text
                actual_modified.append(filename)

        return PatchResult(
            html_content=next_html,
            css_content=next_css,
            js_content=next_js,
            change_summary=edit.change_summary,
            modified_files=actual_modified,
            diffs=diffs,
        )