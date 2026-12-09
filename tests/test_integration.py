"""Setup, entities and behaviour of a running stove."""

from __future__ import annotations

import logging
from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    CONF_NAME,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    EntityCategory,
)
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util

from custom_components.harman_easytouch_resolver.const import (
    CONF_PROFILE,
    CONF_SOURCE,
    CONF_UNAVAILABLE_DELAY,
    DOMAIN,
    GENERAL_STATE_OPTIONS,
    ORDER,
)
from custom_components.harman_easytouch_resolver.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.harman_easytouch_resolver.profile import ALLURE_50
from tests.kit import (
    MockConfigEntry,
    async_fire_time_changed,
    mock_restore_cache,
)

SOURCE = "sensor.stove_power"
OTHER_SOURCE = "sensor.other_power"
STATE = "sensor.pellet_stove_state"
GENERAL = "sensor.pellet_stove_general_state"
RAW = "sensor.pellet_stove_raw_state"
AVERAGE = "sensor.pellet_stove_moving_average"
ACTIVE = "binary_sensor.pellet_stove_active"
POWER_ATTRS = {"device_class": "power", "unit_of_measurement": "W"}


def _state(hass: HomeAssistant, entity_id: str) -> State:
    """The entity's current state, which the test expects it to have."""
    state = hass.states.get(entity_id)
    assert state is not None, f"{entity_id} has no state"
    return state


def _registered(registry: er.EntityRegistry, entity_id: str) -> er.RegistryEntry:
    """The entity's registry entry, which the test expects it to have."""
    entry = registry.async_get(entity_id)
    assert entry is not None, f"{entity_id} is not registered"
    return entry


def _device(hass: HomeAssistant, entity_id: str) -> dr.DeviceEntry:
    """The device the entity belongs to."""
    device_id = _registered(er.async_get(hass), entity_id).device_id
    assert device_id is not None, f"{entity_id} has no device"
    device = dr.async_get(hass).async_get(device_id)
    assert isinstance(device, dr.DeviceEntry), f"{entity_id}'s device is not registered"
    return device


class Clock:
    """Stands in for the `time` module inside runtime.py only."""

    def __init__(self) -> None:
        self.now = 0.0

    def monotonic(self) -> float:
        return self.now


@pytest.fixture
def clock():
    clock = Clock()
    with patch("custom_components.harman_easytouch_resolver.runtime.time", clock):
        yield clock


def _entry(
    profile: str = "Allure 50", source: str = SOURCE, delay: int | None = None
) -> MockConfigEntry:
    """`delay` is the unavailable grace period; None leaves it out (the 60 s default)."""
    options: dict[str, str | int] = {CONF_SOURCE: source, CONF_PROFILE: profile}
    if delay is not None:
        options[CONF_UNAVAILABLE_DELAY] = delay
    return MockConfigEntry(
        domain=DOMAIN,
        title="Pellet stove",
        data={CONF_NAME: "Pellet stove"},
        options=options,
        unique_id="pellet_stove",
    )


async def _setup(
    hass: HomeAssistant, entry: MockConfigEntry, diagnostics: bool = True
) -> None:
    """Set up the entry. The diagnostic sensors are disabled by default, so unless a test
    says otherwise they are registered as enabled first, the way a user would enable them."""
    entry.add_to_hass(hass)
    if diagnostics:
        registry = er.async_get(hass)
        for key in ("raw_state", "moving_average"):
            registry.async_get_or_create(
                "sensor",
                DOMAIN,
                f"{entry.entry_id}_{key}",
                config_entry=entry,
                suggested_object_id=f"pellet_stove_{key}",
            )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _feed(hass: HomeAssistant, clock: Clock, value, at: float, entity: str = SOURCE) -> None:
    clock.now = at
    hass.states.async_set(entity, str(value), POWER_ATTRS)
    await hass.async_block_till_done()


async def _settle(hass: HomeAssistant, clock: Clock, value, start: float = 0.0) -> None:
    """Feed a steady power level for a full 20 s window so a state resolves."""
    await _feed(hass, clock, value, start)
    await _feed(hass, clock, value, start + 21)


async def _after(hass: HomeAssistant, seconds: float) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))
    await hass.async_block_till_done()


# -- setup -----------------------------------------------------------------------------------


async def test_setup_and_unload(hass: HomeAssistant, clock) -> None:
    entry = _entry()
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data is not None

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert _state(hass, STATE).state == STATE_UNAVAILABLE

    # Nothing should still be listening to the source after unload.
    await _feed(hass, clock, 100, 5)


async def test_entities_unavailable_until_source_reports(hass: HomeAssistant, clock) -> None:
    await _setup(hass, _entry())
    for entity in (STATE, GENERAL, ACTIVE):
        assert _state(hass, entity).state == STATE_UNAVAILABLE


async def test_device_and_unique_ids(hass: HomeAssistant, clock) -> None:
    entry = _entry()
    await _setup(hass, entry)
    registry = er.async_get(hass)
    assert _registered(registry, STATE).unique_id == f"{entry.entry_id}_state"
    assert _registered(registry, GENERAL).unique_id == f"{entry.entry_id}_general_state"
    assert _registered(registry, RAW).unique_id == f"{entry.entry_id}_raw_state"
    assert _registered(registry, RAW).entity_category is EntityCategory.DIAGNOSTIC
    assert _registered(registry, AVERAGE).unique_id == f"{entry.entry_id}_moving_average"
    assert _registered(registry, AVERAGE).entity_category is EntityCategory.DIAGNOSTIC
    assert _registered(registry, ACTIVE).unique_id == f"{entry.entry_id}_active"

    device = _device(hass, STATE)
    assert (DOMAIN, entry.entry_id) in device.identifiers
    assert device.name == "Pellet stove"
    assert device.manufacturer == "Harman"
    assert device.model == "Allure 50"  # the stove profile
    assert _registered(registry, STATE).device_id == device.id


async def test_device_model_follows_the_profile(hass: HomeAssistant, hass_storage, clock) -> None:
    custom = ALLURE_50.to_dict()
    custom["name"] = "Allure 30"
    hass_storage[f"{DOMAIN}.profiles"] = {
        "version": 1,
        "minor_version": 1,
        "key": f"{DOMAIN}.profiles",
        "data": {"profiles": {"Allure 30": custom}},
    }
    entry = _entry(profile="Allure 30")
    await _setup(hass, entry)
    device = _device(hass, STATE)
    assert device.model == "Allure 30"


async def test_enum_options(hass: HomeAssistant, clock) -> None:
    await _setup(hass, _entry())
    await _settle(hass, clock, 100)
    assert _state(hass, STATE).attributes["options"] == ORDER
    assert _state(hass, GENERAL).attributes["options"] == GENERAL_STATE_OPTIONS


# -- state resolution --------------------------------------------------------------------------


async def test_unknown_until_a_full_window_of_data(hass: HomeAssistant, clock) -> None:
    await _setup(hass, _entry())
    await _feed(hass, clock, 100, 0)
    assert _state(hass, STATE).state == STATE_UNKNOWN
    assert float(_state(hass, AVERAGE).state) == 100.0
    assert _state(hass, RAW).state == STATE_UNKNOWN


async def test_burning_state(hass: HomeAssistant, clock) -> None:
    await _setup(hass, _entry())
    await _settle(hass, clock, 100)
    assert _state(hass, STATE).state == "burn_2"
    assert _state(hass, RAW).state == "burn_2"
    assert float(_state(hass, AVERAGE).state) == 100.0
    assert _state(hass, GENERAL).state == "burning"
    assert _state(hass, ACTIVE).state == STATE_ON
    assert _state(hass, ACTIVE).attributes["device_class"] == "running"


async def test_idle_state(hass: HomeAssistant, clock) -> None:
    await _setup(hass, _entry())
    await _settle(hass, clock, 3)
    assert _state(hass, STATE).state == "idle"
    assert _state(hass, GENERAL).state == "idle"
    assert _state(hass, ACTIVE).state == STATE_OFF


async def test_ignite_is_lighting_and_active(hass: HomeAssistant, clock) -> None:
    await _setup(hass, _entry())
    await _settle(hass, clock, 100)
    await _feed(hass, clock, 170, 42)  # jump to ignite: no wait configured
    assert _state(hass, STATE).state == "ignite"
    assert _state(hass, GENERAL).state == "lighting"
    assert _state(hass, ACTIVE).state == STATE_ON


async def test_cool_down_is_active(hass: HomeAssistant, clock) -> None:
    await _setup(hass, _entry())
    await _settle(hass, clock, 65)  # between the cool_down and burn_1 thresholds
    assert _state(hass, STATE).state == "cool_down"
    assert _state(hass, GENERAL).state == "cooldown"
    assert _state(hass, ACTIVE).state == STATE_ON


async def test_extinguish_is_active(hass: HomeAssistant, clock) -> None:
    await _setup(hass, _entry())
    await _settle(hass, clock, 10)  # between the extinguish and post_ignite thresholds
    assert _state(hass, STATE).state == "extinguish"
    assert _state(hass, GENERAL).state == "cooldown"
    assert _state(hass, ACTIVE).state == STATE_ON


async def test_fault_is_not_active(hass: HomeAssistant, clock) -> None:
    await _setup(hass, _entry())
    await _settle(hass, clock, 0.5)
    assert _state(hass, STATE).state == "sensor_fault"
    assert _state(hass, GENERAL).state == "faulted"
    assert _state(hass, ACTIVE).state == STATE_OFF


async def test_change_commits_only_after_the_delay(hass: HomeAssistant, clock) -> None:
    await _setup(hass, _entry())
    await _settle(hass, clock, 100)  # burn_2
    await _feed(hass, clock, 110, 42)  # burn_3: sequp is 75 s
    assert _state(hass, RAW).state == "burn_3"
    assert _state(hass, STATE).state == "burn_2"
    await _after(hass, 74)
    assert _state(hass, STATE).state == "burn_2"
    await _after(hass, 76)
    assert _state(hass, STATE).state == "burn_3"


# -- unavailable / invalid source ----------------------------------------------------------------


async def test_source_unavailable_keeps_resolved_state_but_marks_entities_unavailable(
    hass: HomeAssistant, clock
) -> None:
    await _setup(hass, _entry(delay=0))
    await _settle(hass, clock, 100)
    clock.now = 50
    hass.states.async_set(SOURCE, STATE_UNAVAILABLE)
    await hass.async_block_till_done()
    for entity in (STATE, GENERAL, ACTIVE):
        assert _state(hass, entity).state == STATE_UNAVAILABLE

    await _feed(hass, clock, 100, 100)
    assert _state(hass, STATE).state == "burn_2"  # remembered
    assert _state(hass, RAW).state == STATE_UNKNOWN  # not re-evaluated yet
    await _feed(hass, clock, 100, 121)
    assert _state(hass, RAW).state == "burn_2"


# -- unavailable grace period -----------------------------------------------------------------


async def _drop_source(hass: HomeAssistant, clock: Clock, at: float) -> None:
    clock.now = at
    hass.states.async_set(SOURCE, STATE_UNAVAILABLE)
    await hass.async_block_till_done()


async def test_short_dropout_keeps_the_last_state(hass: HomeAssistant, clock) -> None:
    await _setup(hass, _entry())
    await _settle(hass, clock, 100)
    await _drop_source(hass, clock, 30)
    for entity in (STATE, GENERAL, ACTIVE):
        assert _state(hass, entity).state != STATE_UNAVAILABLE
    assert _state(hass, STATE).state == "burn_2"
    assert _state(hass, GENERAL).state == "burning"
    assert _state(hass, ACTIVE).state == STATE_ON

    await _after(hass, 59)
    assert _state(hass, STATE).state == "burn_2"  # still inside the grace period
    await _feed(hass, clock, 100, 40)  # source is back
    await _after(hass, 120)  # the old grace timer must not fire
    assert _state(hass, STATE).state == "burn_2"


async def test_dropout_longer_than_the_grace_period_goes_unavailable(
    hass: HomeAssistant, clock
) -> None:
    await _setup(hass, _entry())
    await _settle(hass, clock, 100)
    await _drop_source(hass, clock, 30)
    await _after(hass, 61)
    for entity in (STATE, GENERAL, ACTIVE):
        assert _state(hass, entity).state == STATE_UNAVAILABLE


async def test_another_bad_reading_mid_grace_changes_nothing(hass: HomeAssistant, clock) -> None:
    await _setup(hass, _entry())
    await _settle(hass, clock, 100)
    await _drop_source(hass, clock, 30)
    hass.states.async_set(SOURCE, STATE_UNKNOWN)  # a second bad value while waiting
    await hass.async_block_till_done()
    assert _state(hass, STATE).state == "burn_2"  # still showing the last state
    await _after(hass, 61)
    assert _state(hass, STATE).state == STATE_UNAVAILABLE
    hass.states.async_set(SOURCE, "abc")  # and bad readings once down stay unavailable
    await hass.async_block_till_done()
    assert _state(hass, STATE).state == STATE_UNAVAILABLE


async def test_custom_grace_period_is_used(hass: HomeAssistant, clock) -> None:
    await _setup(hass, _entry(delay=300))
    await _settle(hass, clock, 100)
    await _drop_source(hass, clock, 30)
    await _after(hass, 200)
    assert _state(hass, STATE).state == "burn_2"
    await _after(hass, 301)
    assert _state(hass, STATE).state == STATE_UNAVAILABLE


async def test_long_gap_inside_grace_needs_a_fresh_window(hass: HomeAssistant, clock) -> None:
    await _setup(hass, _entry())
    await _settle(hass, clock, 100)  # burn_2
    await _drop_source(hass, clock, 30)
    await _feed(hass, clock, 170, 55)  # back after 25 s: older than the 20 s window
    assert _state(hass, STATE).state == "burn_2"
    assert float(_state(hass, AVERAGE).state) == 170.0
    assert _state(hass, RAW).state == "burn_2"  # not judged on 1 sample
    await _feed(hass, clock, 170, 76)  # full window again
    assert _state(hass, RAW).state == "ignite"


# -- restart: restored state is shown while the power sensor comes online ----------------------


async def test_restart_shows_restored_state_until_the_source_appears(
    hass: HomeAssistant, clock
) -> None:
    mock_restore_cache(hass, [State(STATE, "burn_4")])
    await _setup(hass, _entry())  # the power sensor does not exist yet
    for entity in (STATE, GENERAL, ACTIVE):
        assert _state(hass, entity).state != STATE_UNAVAILABLE
    assert _state(hass, STATE).state == "burn_4"

    await _after(hass, 30)
    assert _state(hass, STATE).state == "burn_4"
    await _feed(hass, clock, 100, 35)  # the power sensor finally comes online
    assert _state(hass, STATE).state == "burn_4"  # still the restored state
    await _after(hass, 300)  # the startup grace timer must not fire now
    assert _state(hass, STATE).state != STATE_UNAVAILABLE


async def test_restart_with_a_source_that_never_appears_goes_unavailable(
    hass: HomeAssistant, clock
) -> None:
    mock_restore_cache(hass, [State(STATE, "burn_4")])
    await _setup(hass, _entry())
    await _after(hass, 61)
    for entity in (STATE, GENERAL, ACTIVE):
        assert _state(hass, entity).state == STATE_UNAVAILABLE


async def test_restart_with_grace_off_is_unavailable_immediately(
    hass: HomeAssistant, clock
) -> None:
    mock_restore_cache(hass, [State(STATE, "burn_4")])
    await _setup(hass, _entry(delay=0))
    assert _state(hass, STATE).state == STATE_UNAVAILABLE


@pytest.mark.parametrize("bad", ["abc", "nan", "inf", "-inf", STATE_UNKNOWN])
async def test_non_numeric_source_is_unavailable(hass: HomeAssistant, clock, bad) -> None:
    await _setup(hass, _entry(delay=0))
    await _settle(hass, clock, 100)
    clock.now = 50
    hass.states.async_set(SOURCE, bad, POWER_ATTRS)
    await hass.async_block_till_done()
    assert _state(hass, STATE).state == STATE_UNAVAILABLE


async def test_source_present_at_setup_is_used_immediately(hass: HomeAssistant, clock) -> None:
    hass.states.async_set(SOURCE, "100", POWER_ATTRS)
    await _setup(hass, _entry())
    assert _state(hass, STATE).state == STATE_UNKNOWN  # available, window not full
    assert float(_state(hass, AVERAGE).state) == 100.0


# -- restore ---------------------------------------------------------------------------------------


async def test_state_is_restored_then_synced(hass: HomeAssistant, clock) -> None:
    mock_restore_cache(hass, [State(STATE, "burn_4")])
    hass.states.async_set(SOURCE, "100", POWER_ATTRS)
    await _setup(hass, _entry())
    assert _state(hass, STATE).state == "burn_4"

    await _feed(hass, clock, 100, 21)  # first evaluation disagrees with the restored state
    assert _state(hass, STATE).state == "burn_4"
    await _after(hass, 31)  # startup sync is 30 s
    assert _state(hass, STATE).state == "burn_2"


async def test_garbage_restored_state_is_ignored(hass: HomeAssistant, clock) -> None:
    mock_restore_cache(hass, [State(STATE, "not_a_state")])
    await _setup(hass, _entry())
    await _settle(hass, clock, 100)
    assert _state(hass, STATE).state == "burn_2"


# -- profiles --------------------------------------------------------------------------------------------


async def test_unknown_profile_falls_back_to_allure_50(hass: HomeAssistant, clock, caplog) -> None:
    await _setup(hass, _entry(profile="Deleted profile"))
    assert "falling back" in caplog.text
    await _settle(hass, clock, 100)
    assert _state(hass, STATE).state == "burn_2"


async def test_saved_custom_profile_is_used(hass: HomeAssistant, hass_storage, clock) -> None:
    custom = ALLURE_50.to_dict()
    custom["name"] = "Double"
    custom["thresholds"] = {k: v * 2 for k, v in custom["thresholds"].items()}
    hass_storage[f"{DOMAIN}.profiles"] = {
        "version": 1,
        "minor_version": 1,
        "key": f"{DOMAIN}.profiles",
        "data": {"profiles": {"Double": custom}},
    }
    await _setup(hass, _entry(profile="Double"))
    await _settle(hass, clock, 100)  # 100 W is only "fault_extinguish" on this profile
    assert _state(hass, STATE).state == "fault_extinguish"
    assert _state(hass, GENERAL).state == "faulted"


async def test_changing_options_reloads_with_the_new_sensor(hass: HomeAssistant, clock) -> None:
    entry = _entry()
    await _setup(hass, entry)
    await _settle(hass, clock, 100)
    assert _state(hass, STATE).state == "burn_2"

    hass.config_entries.async_update_entry(
        entry, options={CONF_SOURCE: OTHER_SOURCE, CONF_PROFILE: "Allure 50"}
    )
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    # The new sensor drives the stove; the resolved state was restored across the reload.
    await _feed(hass, clock, 3, 200, OTHER_SOURCE)
    await _feed(hass, clock, 3, 221, OTHER_SOURCE)
    await _after(hass, 31)  # resolved state was restored; startup sync is 30 s
    assert _state(hass, STATE).state == "idle"


# -- logging when the power sensor drops out ---------------------------------------------------


async def test_outage_is_logged_once_and_recovery_once(hass: HomeAssistant, clock, caplog) -> None:
    caplog.set_level(logging.INFO)
    await _setup(hass, _entry())
    await _settle(hass, clock, 100)
    await _drop_source(hass, clock, 30)
    assert "is unavailable or not a number" not in caplog.text  # nothing while grace runs
    await _after(hass, 61)
    hass.states.async_set(SOURCE, STATE_UNKNOWN)  # more bad readings must not log again
    hass.states.async_set(SOURCE, "abc")
    await hass.async_block_till_done()
    assert caplog.text.count("is unavailable or not a number") == 1

    await _feed(hass, clock, 100, 200)
    await _feed(hass, clock, 100, 201)
    assert caplog.text.count("is reporting again") == 1


async def test_recovery_inside_the_grace_period_logs_nothing(hass: HomeAssistant, clock, caplog) -> None:
    caplog.set_level(logging.INFO)
    await _setup(hass, _entry())
    await _settle(hass, clock, 100)
    await _drop_source(hass, clock, 30)
    await _feed(hass, clock, 100, 40)
    assert "is unavailable or not a number" not in caplog.text
    assert "is reporting again" not in caplog.text


async def test_outage_with_grace_off_is_logged_immediately(hass: HomeAssistant, clock, caplog) -> None:
    await _setup(hass, _entry(delay=0))  # the sensor is missing at setup, which also logs
    await _settle(hass, clock, 100)
    caplog.clear()
    await _drop_source(hass, clock, 30)
    assert caplog.text.count("is unavailable or not a number") == 1


# -- repair issue for a missing profile ----------------------------------------------------------


async def test_missing_profile_raises_a_repair_issue(hass: HomeAssistant, clock) -> None:
    entry = _entry(profile="Deleted profile")
    await _setup(hass, entry)
    issue = ir.async_get(hass).async_get_issue(DOMAIN, f"profile_missing_{entry.entry_id}")
    assert issue is not None
    assert issue.translation_key == "profile_missing"
    assert issue.translation_placeholders == {
        "stove": "Pellet stove",
        "profile": "Deleted profile",
        "fallback": "Allure 50",
    }
    assert issue.is_fixable is False

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"profile_missing_{entry.entry_id}") is None


async def test_existing_profile_has_no_repair_issue(hass: HomeAssistant, clock) -> None:
    entry = _entry()
    await _setup(hass, entry)
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"profile_missing_{entry.entry_id}") is None


# -- diagnostics -----------------------------------------------------------------------------------


async def test_diagnostics(hass: HomeAssistant, clock) -> None:
    hass.states.async_set(SOURCE, "100", POWER_ATTRS)
    entry = _entry()
    await _setup(hass, entry)
    await _feed(hass, clock, 100, 21)
    data = await async_get_config_entry_diagnostics(hass, entry)
    assert data["entry"]["options"][CONF_SOURCE] == SOURCE
    assert data["profile"]["name"] == "Allure 50"
    assert data["runtime"]["source_status"] == "ok"
    assert data["runtime"]["available"] is True
    assert data["runtime"]["keep_last_state_seconds"] == 60
    assert data["runtime"]["moving_average"] == 100.0
    assert data["source"]["entity_id"] == SOURCE
    assert data["source"]["unit_of_measurement"] == "W"


async def test_diagnostics_without_a_source(hass: HomeAssistant, clock) -> None:
    entry = _entry()
    await _setup(hass, entry)
    data = await async_get_config_entry_diagnostics(hass, entry)
    assert data["source"] is None
    # No reading and nothing restored: waiting out the grace period, but nothing to show.
    assert data["runtime"]["source_status"] == "grace"
    assert data["runtime"]["available"] is False


# -- translated entity names -----------------------------------------------------------------------


async def test_entity_names_come_from_the_translations(hass: HomeAssistant, clock) -> None:
    await _setup(hass, _entry())
    assert _state(hass, STATE).name == "Pellet stove State"
    assert _state(hass, GENERAL).name == "Pellet stove General state"
    assert _state(hass, ACTIVE).name == "Pellet stove Active"


async def test_the_window_ages_out_without_new_readings(hass: HomeAssistant, clock) -> None:
    """A sensor that only reports on change must not leave old readings in the average."""
    await _setup(hass, _entry())
    await _feed(hass, clock, 170, 0)  # igniter on
    await _feed(hass, clock, 170, 10)
    await _feed(hass, clock, 170, 20)
    assert _state(hass, RAW).state == "ignite"
    await _feed(hass, clock, 25, 21)  # igniter off, then the sensor goes quiet
    assert float(_state(hass, AVERAGE).state) > 100  # still mostly old data

    clock.now = 43  # 22 s after the first low reading: the 170 W readings are out of the window
    await _after(hass, 1)
    assert float(_state(hass, AVERAGE).state) == 25.0
    assert _state(hass, RAW).state == "post_ignite"


async def test_no_ticking_while_the_source_is_down(hass: HomeAssistant, clock) -> None:
    await _setup(hass, _entry())
    await _settle(hass, clock, 100)
    hass.states.async_set(SOURCE, STATE_UNAVAILABLE)
    await hass.async_block_till_done()
    clock.now = 500
    await _after(hass, 1)  # must not raise or change anything while the sensor is gone
    assert _state(hass, STATE).state == "burn_2"


async def test_diagnostic_sensors_are_disabled_by_default(hass: HomeAssistant, clock) -> None:
    entry = _entry()
    await _setup(hass, entry, diagnostics=False)
    registry = er.async_get(hass)
    for entity_id in (RAW, AVERAGE):
        reg = registry.async_get(entity_id)
        assert reg is not None
        assert reg.entity_category is EntityCategory.DIAGNOSTIC
        assert reg.disabled_by is er.RegistryEntryDisabler.INTEGRATION
        assert hass.states.get(entity_id) is None  # nothing shown until the user enables it
    for entity_id in (STATE, GENERAL, ACTIVE):
        assert _registered(registry, entity_id).disabled_by is None
        assert hass.states.get(entity_id) is not None
