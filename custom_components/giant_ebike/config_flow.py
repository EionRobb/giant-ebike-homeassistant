"""Giant device setup; sleeping bikes can be configured."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from custom_components.ble_battery.config_flow import normalize, schema


def giant_schema(defaults):
    return schema(defaults).extend({vol.Required("proprietary", default=defaults.get("proprietary", True)): bool})


class GiantFlow(config_entries.ConfigFlow, domain="giant_ebike"):
    VERSION = 1

    def __init__(self):
        self.defaults = {"name": "Giant e-bike"}

    async def async_step_bluetooth(self, discovery_info):
        await self.async_set_unique_id(discovery_info.address.upper())
        self._abort_if_unique_id_configured()
        self.defaults = {"address": discovery_info.address, "name": discovery_info.name.strip(" \x00")}
        return await self.async_step_user()

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                data = normalize(user_input)
            except ValueError as exc:
                errors["base"] = str(exc)
            else:
                await self.async_set_unique_id(data["address"])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=data["name"], data=data)
        return self.async_show_form(step_id="user", data_schema=giant_schema(user_input or self.defaults), errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return GiantOptionsFlow()


class GiantOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        defaults = {**self.config_entry.data, **self.config_entry.options}
        errors = {}
        if user_input is not None:
            try:
                data = normalize({**defaults, **user_input})
            except ValueError as exc:
                errors["base"] = str(exc)
            else:
                return self.async_create_entry(title="", data={k: data[k] for k in ("source", "poll_interval", "proprietary")})
        return self.async_show_form(step_id="init", data_schema=vol.Schema({
            vol.Optional("source", default=defaults.get("source", "")): str,
            vol.Required("poll_interval", default=defaults.get("poll_interval", 300)): vol.All(vol.Coerce(int), vol.Range(min=30,max=86400)),
            vol.Required("proprietary", default=defaults.get("proprietary", True)): bool,
        }), errors=errors)
