"""The Home Assistant test helpers the tests use, from whichever test kit this Home Assistant has.

Home Assistant 2026.11 and later ship their own (pytest-homeassistant); before that the community's
pytest-homeassistant-custom-component stood in for it. Both give the same helpers under these names, so the tests
import them from here and run on either.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # the kit this project's own environment has (requirements_test.txt)
    from pytest_homeassistant_custom_component.common import (
        MockConfigEntry,
        async_fire_time_changed,
        mock_restore_cache,
    )
else:
    try:
        from pytest_homeassistant.common import (
            MockConfigEntry,
            async_fire_time_changed,
            mock_restore_cache,
        )
    except ImportError:
        from pytest_homeassistant_custom_component.common import (
            MockConfigEntry,
            async_fire_time_changed,
            mock_restore_cache,
        )

__all__ = ["MockConfigEntry", "async_fire_time_changed", "mock_restore_cache"]
