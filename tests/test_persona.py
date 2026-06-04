"""Tests for bot persona module."""

import pytest
from src.bot.persona import (
    SYSTEM_PROMPT,
    DYNAMIC_CONTEXT_TEMPLATE,
    get_full_system_prompt,
    get_random_greeting,
    get_closing_line,
    get_objection_response,
)


class TestSystemPrompt:
    def test_system_prompt_not_empty(self):
        assert len(SYSTEM_PROMPT) > 500

    def test_system_prompt_has_identity_block(self):
        assert "BLOQUE 1" in SYSTEM_PROMPT
        assert "Valentina" in SYSTEM_PROMPT
        assert "AppyFyStore" in SYSTEM_PROMPT

    def test_system_prompt_has_tone_rules(self):
        assert "BLOQUE 2" in SYSTEM_PROMPT
        assert "SIEMPRE" in SYSTEM_PROMPT
        assert "NUNCA" in SYSTEM_PROMPT

    def test_system_prompt_has_sales_process(self):
        assert "BLOQUE 3" in SYSTEM_PROMPT
        assert "ETAPA" in SYSTEM_PROMPT

    def test_system_prompt_has_objections(self):
        assert "BLOQUE 4" in SYSTEM_PROMPT
        assert "esta_caro" in SYSTEM_PROMPT

    def test_system_prompt_has_catalog(self):
        assert "BLOQUE 5" in SYSTEM_PROMPT
        assert "ChatGPT" in SYSTEM_PROMPT
        assert "Gemini" in SYSTEM_PROMPT

    def test_combo_price_explicit(self):
        assert "$25" in SYSTEM_PROMPT
        assert "NO" in SYSTEM_PROMPT or "NUNCA" in SYSTEM_PROMPT

    def test_no_streaming_upsell(self):
        # This bot sells AI tools, not Netflix
        lower = SYSTEM_PROMPT.lower()
        assert "netflix" not in lower
        assert "spotify" not in lower

    def test_venezuelan_idioms_present(self):
        lower = SYSTEM_PROMPT.lower()
        assert any(word in lower for word in ["pana", "épale", "chévere", "chamo", "de una"])


class TestDynamicContextTemplate:
    def test_template_has_required_placeholders(self):
        assert "{tasa_bcv}" in DYNAMIC_CONTEXT_TEMPLATE
        assert "{tasa_usdt}" in DYNAMIC_CONTEXT_TEMPLATE
        assert "{tasa_eur}" in DYNAMIC_CONTEXT_TEMPLATE
        assert "{catalogo_en_vivo}" in DYNAMIC_CONTEXT_TEMPLATE
        assert "{fecha_hora}" in DYNAMIC_CONTEXT_TEMPLATE

    def test_template_has_payment_placeholders(self):
        assert "{pago_movil_phone}" in DYNAMIC_CONTEXT_TEMPLATE
        assert "{binance_email}" in DYNAMIC_CONTEXT_TEMPLATE
        assert "{zinli_email}" in DYNAMIC_CONTEXT_TEMPLATE


class TestGetFullSystemPrompt:
    def test_renders_without_error(self):
        result = get_full_system_prompt(
            tasa_bcv=40.5,
            tasa_usdt=41.0,
            tasa_eur=1.08,
            catalogo_en_vivo="• ChatGPT Plus — $10 USDT",
            pago_movil_phone="04245471390",
            pago_movil_bank="Banco Provincial (BBVA)",
            pago_movil_cedula="27563345",
        )
        assert len(result) > 1000

    def test_injects_rates(self):
        result = get_full_system_prompt(
            tasa_bcv=39.50,
            tasa_usdt=40.0,
            tasa_eur=1.05,
            catalogo_en_vivo="catalog",
        )
        assert "39.50" in result or "39,50" in result

    def test_injects_catalog(self):
        catalog = "• ChatGPT Plus — $10 USDT"
        result = get_full_system_prompt(
            tasa_bcv=40.0,
            tasa_usdt=40.5,
            tasa_eur=1.08,
            catalogo_en_vivo=catalog,
        )
        assert catalog in result

    def test_injects_payment_data(self):
        result = get_full_system_prompt(
            tasa_bcv=40.0,
            tasa_usdt=40.5,
            tasa_eur=1.08,
            catalogo_en_vivo="catalog",
            pago_movil_phone="04245471390",
            pago_movil_bank="Banco Provincial (BBVA)",
            pago_movil_cedula="27563345",
            binance_email="darkbins88@gmail.com",
        )
        assert "04245471390" in result
        assert "27563345" in result
        assert "darkbins88@gmail.com" in result

    def test_contains_static_prompt(self):
        result = get_full_system_prompt(40.0, 41.0, 1.08, "catalog")
        assert SYSTEM_PROMPT in result

    def test_fallback_for_missing_payment_data(self):
        result = get_full_system_prompt(40.0, 41.0, 1.08, "catalog")
        assert "no configurado" in result


class TestGetRandomGreeting:
    def test_returns_string(self):
        g = get_random_greeting()
        assert isinstance(g, str)
        assert len(g) > 3

    def test_returns_different_values(self):
        greetings = {get_random_greeting() for _ in range(30)}
        assert len(greetings) > 1

    def test_all_greetings_have_8_options(self):
        from src.bot.persona import _GREETINGS
        assert len(_GREETINGS) >= 8

    def test_greeting_is_in_venezuelan_spanish(self):
        from src.bot.persona import _GREETINGS
        combined = " ".join(_GREETINGS).lower()
        assert any(word in combined for word in ["épale", "hola", "buenas", "qué más"])


class TestGetClosingLine:
    def test_escasez_returns_string(self):
        line = get_closing_line("escasez")
        assert isinstance(line, str)
        assert len(line) > 5

    def test_urgencia_returns_string(self):
        line = get_closing_line("urgencia")
        assert isinstance(line, str)
        assert len(line) > 5

    def test_bundle_returns_string(self):
        line = get_closing_line("bundle")
        assert isinstance(line, str)
        assert "$25" in line or "combo" in line.lower()

    def test_prueba_social_returns_string(self):
        line = get_closing_line("prueba_social")
        assert isinstance(line, str)

    def test_unknown_technique_returns_fallback(self):
        line = get_closing_line("unknown_technique_xyz")
        assert isinstance(line, str)

    def test_each_technique_has_3_variants(self):
        from src.bot.persona import _CLOSING_LINES
        for technique, lines in _CLOSING_LINES.items():
            assert len(lines) >= 3, f"{technique} has fewer than 3 variants"

    def test_closing_lines_vary(self):
        lines = [get_closing_line("escasez") for _ in range(20)]
        assert len(set(lines)) > 1


class TestGetObjectionResponse:
    def test_esta_caro_returns_response(self):
        r = get_objection_response("esta_caro")
        assert r is not None
        assert "precio" in r.lower() or "$" in r or "openai" in r.lower()

    def test_es_segura_returns_response(self):
        r = get_objection_response("es_segura")
        assert r is not None
        assert "garantiz" in r.lower() or "repongo" in r.lower()

    def test_combo_precio_response(self):
        r = get_objection_response("combo_precio")
        assert r is not None
        assert "25" in r

    def test_unknown_key_returns_none(self):
        r = get_objection_response("key_that_doesnt_exist_xyz")
        assert r is None

    def test_all_objections_defined(self):
        from src.bot.persona import _OBJECTION_RESPONSES
        required = [
            "esta_caro", "es_segura", "dejame_pensarlo", "no_tengo_usdt",
            "me_estafaron_antes", "pago_efectivo", "cuando_entrega",
            "que_pasa_si_falla", "es_compartida", "sin_stock", "combo_precio",
        ]
        for key in required:
            assert key in _OBJECTION_RESPONSES, f"Missing objection key: {key}"

    def test_all_responses_non_empty(self):
        from src.bot.persona import _OBJECTION_RESPONSES
        for key, response in _OBJECTION_RESPONSES.items():
            assert response.strip(), f"Empty response for key: {key}"
