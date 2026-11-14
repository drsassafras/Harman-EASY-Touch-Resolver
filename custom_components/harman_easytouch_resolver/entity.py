"""Shared entity base."""

from __future__ import annotations

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN
from .runtime import StoveRuntime


class StoveEntity(RestoreEntity):
    """Base for all entities of one stove."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, runtime: StoveRuntime, key: str) -> None:
        """Create an entity for a stove, its unique id made from the entry and key."""
        self.runtime = runtime
        entry = runtime.entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Harman",
            model=runtime.profile.name,
        )
        self._update_from_runtime()

    @callback
    def _update_from_runtime(self) -> None:
        """Copy the runtime's values onto the entity's attributes.

        Home Assistant caches its entity properties and clears the cache when an `_attr_`
        is set, so the values are set here rather than read in a property override.
        """
        self._attr_available = self.runtime.available

    @callback
    def _handle_runtime_update(self) -> None:
        self._update_from_runtime()
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        """Listen for the runtime's updates and take its current state."""
        await super().async_added_to_hass()
        self.async_on_remove(self.runtime.add_listener(self._handle_runtime_update))
        # The runtime may have moved on since __init__; Home Assistant writes the state next.
        self._update_from_runtime()
