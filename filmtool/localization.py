"""Small offline UI string catalogue; AI output language is configured separately."""
from __future__ import annotations

from filmtool.language import normalize_language_tag


UI_STRINGS = {
    "en": {
        "app_title": "Filmtool",
        "open_project": "Open or create project",
        "add_media": "Add media",
        "render": "Render",
        "assistant": "AI Prompt Assistant",
        "interface_language": "Interface language",
        "open_project_first": "Open a project first.",
        "rendering": "Rendering…",
        "open_failed": "Open failed",
        "render_failed": "Render failed",
    },
    "es": {
        "app_title": "Filmtool",
        "open_project": "Abrir o crear proyecto",
        "add_media": "Añadir medios",
        "render": "Renderizar",
        "assistant": "Asistente de prompts IA",
        "interface_language": "Idioma de la interfaz",
        "open_project_first": "Abra un proyecto primero.",
        "rendering": "Renderizando…",
        "open_failed": "Error al abrir",
        "render_failed": "Error de renderizado",
    },
    "fr": {
        "app_title": "Filmtool",
        "open_project": "Ouvrir ou créer un projet",
        "add_media": "Ajouter des médias",
        "render": "Rendu",
        "assistant": "Assistant IA de prompts",
        "interface_language": "Langue de l’interface",
        "open_project_first": "Ouvrez d’abord un projet.",
        "rendering": "Rendu en cours…",
        "open_failed": "Échec de l’ouverture",
        "render_failed": "Échec du rendu",
    },
}


def ui_language(language_tag: str) -> str:
    """Resolve a regional BCP-47 tag to a locally bundled UI language."""
    normalized = normalize_language_tag(language_tag)
    primary = normalized.split("-", 1)[0].lower()
    return primary if primary in UI_STRINGS else "en"


def ui_text(key: str, language_tag: str = "en") -> str:
    language = ui_language(language_tag)
    return UI_STRINGS.get(language, UI_STRINGS["en"]).get(key, UI_STRINGS["en"].get(key, key))
