"""Binary sensor: is the stove active?"""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.binary_sensor.const import BinarySensorDeviceClass
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import ACTIVE_GENERAL_STATES
from .entity import StoveEntity
from .runtime import StoveConfigEntry, StoveRuntime

# All state comes from one in-memory runtime; nothing is fetched, so no limit is needed.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: StoveConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Add the stove's active binary sensor."""
    async_add_entities([StoveActiveBinarySensor(entry.runtime_data)])


class StoveActiveBinarySensor(StoveEntity, BinarySensorEntity):
    """On while the stove is lighting, burning or cooling down."""

    _attr_translation_key = "active"
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, runtime: StoveRuntime) -> None:
        """Create the active sensor for a stove."""
        super().__init__(runtime, "active")

    @callback
    def _update_from_runtime(self) -> None:
        super()._update_from_runtime()
        general = self.runtime.general_state
        self._attr_is_on = None if general is None else general in ACTIVE_GENERAL_STATES
