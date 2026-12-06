"""Redacted support data."""
from homeassistant.components.diagnostics import async_redact_data


async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = entry.runtime_data
    error = "" if coordinator.last_update_success else str(coordinator.last_exception or "")
    for value in (coordinator.address, coordinator.source):
        if value:
            error = error.replace(value, "[redacted]")
    return async_redact_data({"configuration": {**entry.data, **entry.options},
        "last_error": error,
        "last_success": str(coordinator.last_success), "data": coordinator.data}, {"address", "source"})
