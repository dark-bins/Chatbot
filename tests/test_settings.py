"""Tests for configuration settings."""

import pytest
from unittest.mock import patch


class TestSettings:
    def test_default_store_name(self):
        from config.settings import Settings
        s = Settings()
        assert s.store_name == "AppyFyStore"

    def test_default_bot_name(self):
        from config.settings import Settings
        s = Settings()
        assert s.bot_name == "Valentina"

    def test_admin_phone_list_parses_comma_separated(self):
        from config.settings import Settings
        s = Settings(admin_phones="584128503091,584264656373")
        assert s.admin_phone_list == ["584128503091", "584264656373"]

    def test_admin_phone_list_trims_spaces(self):
        from config.settings import Settings
        s = Settings(admin_phones="584128503091, 584264656373")
        assert s.admin_phone_list == ["584128503091", "584264656373"]

    def test_admin_phone_list_empty_string(self):
        from config.settings import Settings
        s = Settings(admin_phones="")
        assert s.admin_phone_list == []

    def test_default_ai_model_deepseek(self):
        from config.settings import Settings
        s = Settings()
        assert "deepseek" in s.ai_model.lower()

    def test_pago_movil_defaults(self):
        from config.settings import Settings
        s = Settings()
        assert s.pago_movil_phone == ""
        assert s.pago_movil_bank == ""
        assert s.pago_movil_cedula == ""

    def test_pago_movil_from_env(self):
        from config.settings import Settings
        s = Settings(
            pago_movil_phone="04245471390",
            pago_movil_bank="Banco Provincial (BBVA)",
            pago_movil_cedula="27563345",
        )
        assert s.pago_movil_phone == "04245471390"
        assert s.pago_movil_cedula == "27563345"

    def test_get_settings_returns_cached(self):
        from config import get_settings
        s1 = get_settings()
        s2 = get_settings()
        assert s1 is s2

    def test_ai_enabled_default_true(self):
        from config.settings import Settings
        s = Settings()
        assert s.ai_enabled is True

    def test_default_currency_usdt(self):
        from config.settings import Settings
        s = Settings()
        assert s.bot_currency == "USDT"
