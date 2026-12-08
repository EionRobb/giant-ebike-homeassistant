"""Short telemetry sessions; proprietary failure preserves standard battery data."""
import asyncio
from contextlib import suppress
from homeassistant.helpers.update_coordinator import UpdateFailed
from homeassistant.util import dt as dt_util
from custom_components.ble_battery.coordinator import BatteryCoordinator
from custom_components.ble_battery.transport import connect_device
from custom_components.ble_battery.protocol import decode_battery
from .gev import WRITE, NOTIFY, command, decode_ack, decode_telemetry, decode_speed_settings
from .standard import decode_csc, cadence, decode_power


def uuid(short):
    return f"0000{short}-0000-1000-8000-00805f9b34fb"


class GiantCoordinator(BatteryCoordinator):
    def __init__(self, hass, entry):
        super().__init__(hass, entry)
        self.proprietary = {**entry.data, **entry.options}.get("proprietary", True)
        self.device_metadata = {}

    async def _read_data(self):
        import time
        self.last_attempt = time.monotonic()
        values = {"gev_status": "disabled" if not self.proprietary else "not_supported"}
        stops = []
        acknowledgements = {}
        previous_crank = None
        session_started = False
        reporting_started = False

        def gev_notification(_sender, raw):
            try:
                packet = bytes(raw)
                if (ack := decode_ack(packet)) is not None:
                    acknowledgements[ack[0]] = ack[1]
                if (settings := decode_speed_settings(packet)) is not None:
                    values.update(settings)
                if (data := decode_telemetry(packet)) is not None:
                    values.update(data)
                    values["gev_status"] = "telemetry_received"
                    values["gev_packet"] = packet.hex()
            except ValueError:
                values["gev_status"] = "invalid_packet"

        def csc_notification(_sender, raw):
            nonlocal previous_crank
            with suppress(ValueError):
                data = decode_csc(bytes(raw))
                if "wheel" in data:
                    values["wheel_revolutions"] = data["wheel"][0]
                if "crank" in data:
                    current = data["crank"]
                    values["crank_revolutions"] = current[0]
                    if previous_crank is not None and (rpm := cadence(previous_crank, current)) is not None:
                        values["standard_cadence"] = rpm
                    previous_crank = current

        def power_notification(_sender, raw):
            with suppress(ValueError):
                values["standard_power"] = decode_power(bytes(raw))

        try:
            async with connect_device(self.hass, self.address, self.name, self.source) as client:
                try:
                    async with asyncio.timeout(40):
                        battery = client.services.get_characteristic(uuid("2a19"))
                        if battery:
                            with suppress(Exception):
                                values["battery"] = decode_battery(bytes(await client.read_gatt_char(battery)))
                        for field, short in (("manufacturer", "2a29"), ("model", "2a24"), ("hardware", "2a27"), ("firmware", "2a28")):
                            if field in self.device_metadata:
                                continue
                            characteristic = client.services.get_characteristic(uuid(short))
                            if characteristic:
                                with suppress(Exception):
                                    async with asyncio.timeout(3):
                                        self.device_metadata[field] = bytes(await client.read_gatt_char(characteristic)).decode("utf-8", errors="replace").strip("\x00 ")
                        for characteristic_id, handler in ((uuid("2a5b"), csc_notification), (uuid("2a63"), power_notification)):
                            characteristic = client.services.get_characteristic(characteristic_id)
                            if characteristic:
                                with suppress(Exception):
                                    async with asyncio.timeout(3):
                                        await client.start_notify(characteristic, handler)
                                        stops.append(characteristic)
                        if self.proprietary and client.services.get_characteristic(NOTIFY) and client.services.get_characteristic(WRITE):
                            values["gev_status"] = "awaiting_ack"
                            try:
                                async with asyncio.timeout(16):
                                    await client.start_notify(NOTIFY, gev_notification)
                                    stops.append(NOTIFY)
                                    session_started = True
                                    await client.write_gatt_char(WRITE, command("connect"), response=True)
                                    for _ in range(30):
                                        if 2 in acknowledgements:
                                            break
                                        await asyncio.sleep(0.1)
                                    if acknowledgements.get(2):
                                        values["gev_status"] = "session_connected"
                                        for request, field in (("read_speed_profile", "speed_profile_flags"),
                                                               ("read_motor_speed_limit", "motor_speed_limit_kmh")):
                                            await client.write_gatt_char(WRITE, command(request), response=True)
                                            for _ in range(20):
                                                if field in values:
                                                    break
                                                await asyncio.sleep(0.1)
                                        await client.write_gatt_char(WRITE, command("fitness"), response=True)
                                        for _ in range(30):
                                            if 0x1A in acknowledgements:
                                                break
                                            await asyncio.sleep(0.1)
                                        reporting_started = True
                                        await client.write_gatt_char(WRITE, command("reporting_on"), response=True)
                                        await client.write_gatt_char(WRITE, command("riding"), response=True)
                                    elif 2 in acknowledgements:
                                        values["gev_status"] = "session_rejected"
                                    else:
                                        values["gev_status"] = "no_ack"
                            except Exception as exc:
                                values["gev_status"] = "session_error"
                                values["gev_error"] = type(exc).__name__
                        await asyncio.sleep(5)
                finally:
                    if session_started and client.is_connected:
                        if reporting_started:
                            with suppress(Exception):
                                async with asyncio.timeout(3):
                                    await client.write_gatt_char(WRITE, command("reporting_off"), response=True)
                        with suppress(Exception):
                            async with asyncio.timeout(3):
                                await client.write_gatt_char(WRITE, command("disconnect"), response=True)
                    for characteristic in stops:
                        with suppress(Exception):
                            async with asyncio.timeout(3):
                                await client.stop_notify(characteristic)
                if not any(k in values for k in ("battery", "battery_percent", "standard_power", "crank_revolutions", "wheel_revolutions")):
                    raise ValueError("No supported battery or telemetry measurement received")
                values.update(self.device_metadata)
                self.last_success = dt_util.utcnow()
                values["last_read"] = self.last_success
                return values
        except Exception as exc:
            raise UpdateFailed(str(exc)) from exc
