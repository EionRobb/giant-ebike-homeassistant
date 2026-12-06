"""Standard measurements and experimental Giant fields, independently available."""
from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.const import EntityCategory

# key, visible name, unit, device class, diagnostic
FIELDS = [
    ("battery", "Giant battery", "%", SensorDeviceClass.BATTERY, False),
    ("standard_power", "Cycling power", "W", SensorDeviceClass.POWER, False),
    ("standard_cadence", "Cadence", "rpm", None, False),
    ("battery_percent", "Giant stream battery", "%", SensorDeviceClass.BATTERY, False),
    ("speed_kmh", "Giant speed", "km/h", SensorDeviceClass.SPEED, False),
    ("cadence_rpm", "Giant cadence", "rpm", None, False),
    ("torque_nm", "Giant torque", "N·m", None, False),
    ("power_w", "Giant power", "W", SensorDeviceClass.POWER, False),
    ("distance_km", "Giant reported distance", "km", SensorDeviceClass.DISTANCE, False),
    ("wheel_revolutions", "Wheel revolutions", None, None, True),
    ("crank_revolutions", "Crank revolutions", None, None, True),
    ("status_raw", "Giant status code", None, None, True),
    ("carr_raw", "Giant CARR code", None, None, True),
    ("gev_status", "Giant protocol status", None, None, True),
    ("firmware", "Firmware version", None, None, True),
    ("hardware", "Hardware version", None, None, True),
    ("model", "Reported model", None, None, True),
    ("last_read", "Last telemetry read", None, SensorDeviceClass.TIMESTAMP, True),
]


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(GiantSensor(entry, field) for field in FIELDS)


class GiantSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, entry, field):
        super().__init__(entry.runtime_data)
        self.key, self._attr_name, self._attr_native_unit_of_measurement, self._attr_device_class, diagnostic = field
        self._attr_unique_id = f"giant_ebike_{self.coordinator.address}_{self.key}"
        self._attr_device_info = DeviceInfo(connections={(CONNECTION_BLUETOOTH, self.coordinator.address)},
                                          name=entry.title, manufacturer="Giant")
        if self._attr_native_unit_of_measurement:
            self._attr_state_class = SensorStateClass.MEASUREMENT
        if diagnostic:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self):
        return super().available and self.key in (self.coordinator.data or {})

    @property
    def native_value(self):
        return (self.coordinator.data or {}).get(self.key)

    @property
    def extra_state_attributes(self):
        values = {"last_successful_read": self.coordinator.last_success,
                  "bluetooth_source": self.coordinator.source or "automatic"}
        if self.key == "gev_status":
            for key in ("gev_packet", "gev_error"):
                if key in (self.coordinator.data or {}):
                    values[key] = self.coordinator.data[key]
        return values
