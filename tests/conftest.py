"""Shared fixtures."""

import pytest

import tests.callboard_tmplink.tmplink  # noqa: F401  (the tests' temp folders are reached through a symlink)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Allow Home Assistant to load custom_components/ in every test."""
    yield
