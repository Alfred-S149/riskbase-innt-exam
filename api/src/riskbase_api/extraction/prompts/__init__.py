"""Versioned system prompts. Bump the version when a prompt changes: it's stored on every run."""

from pathlib import Path

EXTRACT = "extract.v1"
ASSESS = "assess.v1"
VERSION = f"{EXTRACT}+{ASSESS}"

LANGUAGE_NAMES = {"da": "Danish", "en": "English"}


def render(name: str, language: str) -> str:
    text = (Path(__file__).parent / f"{name}.md").read_text(encoding="utf-8")
    return text.replace("{{language}}", LANGUAGE_NAMES.get(language, "Danish"))
