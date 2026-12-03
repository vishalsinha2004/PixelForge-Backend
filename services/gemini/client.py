import json

from django.conf import settings
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, Field, ValidationError


class GeminiServiceError(Exception):
    """Raised when the Gemini API fails or returns invalid output."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


class GeneratedWebsiteSchema(BaseModel):
    title: str = Field(description="Concise website title")
    summary: str = Field(description="Brief architectural summary of the generated site")
    html_content: str = Field(
        description="Complete valid HTML5 document linking styles.css and script.js"
    )
    css_content: str = Field(
        description="Complete modern responsive CSS3 stylesheet using custom properties"
    )
    js_content: str = Field(
        description="Clean Vanilla JavaScript for interactivity with zero frameworks"
    )


class TargetedEditSchema(BaseModel):
    change_summary: str = Field(
        description="Clear, concise explanation of the specific edits applied"
    )
    modified_files: list[str] = Field(
        description="List of modified filenames chosen from index.html, styles.css, script.js"
    )
    html_content: str | None = Field(
        default=None,
        description="Updated index.html content, or null if index.html was not modified",
    )
    css_content: str | None = Field(
        default=None,
        description="Updated styles.css content, or null if styles.css was not modified",
    )
    js_content: str | None = Field(
        default=None,
        description="Updated script.js content, or null if script.js was not modified",
    )


SYSTEM_INSTRUCTION = """You are PixelForge AI, a senior frontend architect.
Generate complete, production-quality, responsive websites using ONLY:
- Semantic HTML5
- Modern CSS3 (Flexbox, CSS Grid, CSS custom properties, media queries)
- Vanilla JavaScript (ES6+, zero external libraries)

STRICT RULES:
1. NEVER use React, Next.js, Vue, Angular, Svelte, jQuery, Tailwind CDN, or Bootstrap.
2. `html_content` MUST be a complete HTML5 document (`<!DOCTYPE html>`) that references
   `<link rel="stylesheet" href="styles.css">` and `<script src="script.js" defer></script>`.
3. `css_content` MUST provide polished typography, cohesive colors, spacing, hover states,
   and responsive breakpoints for desktop, tablet, and mobile.
4. `js_content` MUST implement real interactive behavior (mobile nav toggle, smooth scroll,
   form validation, modals, or filtering where appropriate) without throwing console errors.
5. Return ONLY valid JSON matching the requested schema.
"""

SCREENSHOT_SYSTEM_INSTRUCTION = (
    SYSTEM_INSTRUCTION
    + """
SCREENSHOT REPLICATION RULES:
6. Carefully analyze the uploaded screenshot's layout hierarchy, sections, navigation,
   color palette, typography scale, spacing, buttons, cards, and footer.
7. Recreate the website as genuine, semantic HTML5, CSS3, and Vanilla JS source code.
8. NEVER embed the original screenshot as a static image or background to fake the UI.
9. Use clean CSS gradients, inline SVGs, or structured placeholder blocks where photographic
   media appears in the reference screenshot.
"""
)

EDIT_SYSTEM_INSTRUCTION = """You are PixelForge AI, a senior frontend maintenance engineer.
Modify an existing HTML5, CSS3, and Vanilla JavaScript website with surgical precision.

STRICT RULES:
1. Inspect the provided index.html, styles.css, and script.js carefully before editing.
2. Make ONLY the targeted changes needed to fulfill the user's instruction. Do NOT redesign
   or rewrite unrelated sections of the website.
3. For any file that does NOT need changes, set its field to null and omit it from
   `modified_files`.
4. For any file you DO modify, return the complete updated content for that file so it can
   be cleanly diffed and saved without truncating existing code.
5. NEVER introduce React, Next.js, Vue, Angular, Svelte, jQuery, Tailwind CDN, or Bootstrap.
6. Return ONLY valid JSON matching the requested schema.
"""


class GeminiService:
    def __init__(self, api_key: str | None = None, model: str | None = None):
        self.api_key = api_key if api_key is not None else settings.GEMINI_API_KEY
        self.model = model or settings.GEMINI_MODEL

    def _get_client(self) -> genai.Client:
        if not self.api_key:
            raise GeminiServiceError(
                "GEMINI_API_KEY is not configured on the backend.",
                status_code=503,
            )
        return genai.Client(api_key=self.api_key)

    def _generate_structured(
        self,
        *,
        contents,
        system_instruction: str,
        schema_cls: type[BaseModel],
        temperature: float = 0.4,
    ):
        client = self._get_client()

        try:
            response = client.models.generate_content(
                model=self.model,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    response_mime_type="application/json",
                    response_schema=schema_cls,
                    temperature=temperature,
                ),
            )
        except errors.APIError as exc:
            code = getattr(exc, "code", 502) or 502
            if code == 429:
                raise GeminiServiceError(
                    "Gemini API rate limit or quota exceeded. Please try again shortly.",
                    status_code=429,
                ) from exc
            if code in (401, 403):
                raise GeminiServiceError(
                    "Gemini API authentication failed. Verify GEMINI_API_KEY.",
                    status_code=502,
                ) from exc
            if code == 404:
                raise GeminiServiceError(
                    f"Configured Gemini model '{self.model}' is unavailable.",
                    status_code=502,
                ) from exc
            raise GeminiServiceError(
                f"Gemini API request failed (status {code}).",
                status_code=502,
            ) from exc
        except Exception as exc:
            raise GeminiServiceError(
                "Unexpected error communicating with Gemini API.",
                status_code=502,
            ) from exc

        raw_text = (response.text or "").strip()
        if not raw_text:
            raise GeminiServiceError("Gemini returned an empty response.", status_code=502)

        try:
            payload = json.loads(raw_text)
            return schema_cls.model_validate(payload)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise GeminiServiceError(
                "Gemini returned malformed structured output.",
                status_code=502,
            ) from exc

    def generate_website_from_description(
        self,
        *,
        description: str,
        category: str = "",
        style: str = "",
        primary_color: str = "",
        secondary_color: str = "",
        responsive: bool = True,
        additional_requirements: str = "",
    ) -> GeneratedWebsiteSchema:
        prompt_lines = [
            f"Build a complete website based on this description:\n{description.strip()}",
        ]
        if category:
            prompt_lines.append(f"- Category: {category}")
        if style:
            prompt_lines.append(f"- Visual style: {style}")
        if primary_color:
            prompt_lines.append(f"- Primary color: {primary_color}")
        if secondary_color:
            prompt_lines.append(f"- Secondary color: {secondary_color}")
        responsive_label = "Yes (desktop, tablet, mobile)" if responsive else "No"
        prompt_lines.append(f"- Responsive layout required: {responsive_label}")
        if additional_requirements:
            prompt_lines.append(f"- Additional requirements: {additional_requirements.strip()}")

        return self._generate_structured(
            contents="\n".join(prompt_lines),
            system_instruction=SYSTEM_INSTRUCTION,
            schema_cls=GeneratedWebsiteSchema,
            temperature=0.4,
        )

    def generate_website_from_screenshot(
        self,
        *,
        image_bytes: bytes,
        mime_type: str,
        additional_instructions: str = "",
    ) -> GeneratedWebsiteSchema:
        prompt = (
            "Analyze this website screenshot and generate a faithful, responsive "
            "HTML5, CSS3, and Vanilla JavaScript implementation matching its layout, "
            "sections, visual hierarchy, color palette, typography, and interactive controls."
        )
        if additional_instructions.strip():
            prompt += f"\n\nAdditional user instructions:\n{additional_instructions.strip()}"

        image_part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)

        return self._generate_structured(
            contents=[prompt, image_part],
            system_instruction=SCREENSHOT_SYSTEM_INSTRUCTION,
            schema_cls=GeneratedWebsiteSchema,
            temperature=0.3,
        )

    def edit_website(
        self,
        *,
        instruction: str,
        html_content: str,
        css_content: str,
        js_content: str,
    ) -> TargetedEditSchema:
        prompt = (
            f"USER EDIT INSTRUCTION:\n{instruction.strip()}\n\n"
            f"--- CURRENT index.html ---\n{html_content}\n\n"
            f"--- CURRENT styles.css ---\n{css_content}\n\n"
            f"--- CURRENT script.js ---\n{js_content}\n"
        )
        return self._generate_structured(
            contents=prompt,
            system_instruction=EDIT_SYSTEM_INSTRUCTION,
            schema_cls=TargetedEditSchema,
            temperature=0.2,
        )