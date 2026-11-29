import re


class CodeValidationError(Exception):
    """Raised when generated website code violates platform constraints."""


FORBIDDEN_PATTERNS = [
    (r"from\s+['\"]react['\"]|import\s+React", "React"),
    (r"from\s+['\"]next/", "Next.js"),
    (r"from\s+['\"]vue['\"]|createApp\s*\(", "Vue"),
    (r"@angular/core", "Angular"),
    (r"from\s+['\"]svelte['\"]", "Svelte"),
    (r"bootstrap(?:\.min)?\.(?:css|js)", "Bootstrap"),
]


class CodeValidator:
    @staticmethod
    def validate(html_content: str, css_content: str, js_content: str) -> None:
        html = (html_content or "").strip()
        css = (css_content or "").strip()
        js = (js_content or "").strip()

        if not html or "<html" not in html.lower() or "<body" not in html.lower():
            raise CodeValidationError(
                "Generated HTML must be a valid document containing <html> and <body> tags."
            )

        if not css:
            raise CodeValidationError("Generated CSS cannot be empty.")

        combined = f"{html}\n{css}\n{js}"
        for pattern, framework_name in FORBIDDEN_PATTERNS:
            if re.search(pattern, combined, flags=re.IGNORECASE):
                raise CodeValidationError(
                    f"Generated code contains forbidden framework reference: {framework_name}. "
                    "Only HTML5, CSS3, and Vanilla JavaScript are allowed."
                )