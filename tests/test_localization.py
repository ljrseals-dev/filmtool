"""Offline UI localization fallback tests."""
from filmtool.localization import ui_language, ui_text


def test_regional_tags_resolve_to_supported_ui_languages():
    assert ui_language("fr-CA") == "fr"
    assert ui_language("es-MX") == "es"
    assert ui_language("en-US") == "en"
    assert ui_language("pt-BR") == "en"


def test_ui_text_uses_fallback_and_preserves_unicode():
    assert ui_text("add_media", "es-MX") == "Añadir medios"
    assert ui_text("interface_language", "fr-CA") == "Langue de l’interface"
    assert ui_text("not-a-key", "fr") == "not-a-key"
