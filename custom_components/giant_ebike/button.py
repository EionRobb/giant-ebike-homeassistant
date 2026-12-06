"""Manual telemetry refresh."""
from custom_components.ble_battery.button import RefreshButton


async def async_setup_entry(hass, entry, async_add_entities):
    button = RefreshButton(entry)
    button._attr_unique_id = f"giant_ebike_{entry.runtime_data.address}_refresh"
    button._attr_name = "Refresh Giant telemetry"
    async_add_entities([button])
