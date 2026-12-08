"""Test proprietary failure isolation and removal of stale session fields."""
import asyncio
from contextlib import asynccontextmanager
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

BASE = Path(__file__).parents[2]
sys.path.insert(0, str(BASE / "ble-battery-homeassistant" / "tests"))
import test_coordinator as generic

custom = ModuleType("custom_components")
custom.__path__ = []
sys.modules["custom_components"] = custom
sys.modules["custom_components.ble_battery"] = sys.modules["battery_test"]
for name in ("coordinator", "transport", "protocol"):
    sys.modules[f"custom_components.ble_battery.{name}"] = sys.modules[f"battery_test.{name}"]
root = BASE / "giant-ebike-homeassistant" / "custom_components" / "giant_ebike"
package = ModuleType("giant_test")
package.__path__ = [str(root)]
sys.modules["giant_test"] = package
spec = importlib.util.spec_from_file_location("giant_test.coordinator", root / "coordinator.py")
coordinator_module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = coordinator_module
spec.loader.exec_module(coordinator_module)


class SessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_reporting_lifecycle_and_captured_measurements(self):
        entry = SimpleNamespace(data={"address": "AA", "proprietary": True}, options={}, title="bike")
        coordinator = coordinator_module.GiantCoordinator(SimpleNamespace(), entry)
        callbacks = {}

        async def subscribe(identifier, callback):
            callbacks[identifier] = callback

        async def write(identifier, packet, **kwargs):
            callback = callbacks[coordinator_module.NOTIFY]
            if packet == coordinator_module.command("connect"):
                callback(None, bytes.fromhex("fc21ceee95f761c810f874529aa7563182230102"))
            elif packet == coordinator_module.command("read_speed_profile"):
                callback(None, bytes.fromhex("fc216cc155e14187ce7e53a7f7924966359d05a1"))
            elif packet == coordinator_module.command("read_motor_speed_limit"):
                callback(None, bytes.fromhex("fc2116dcf36927204c7a522a5444a6b39e8702da"))
            elif packet == coordinator_module.command("fitness"):
                callback(None, bytes.fromhex("fc214313517c76e3dd8bd3120f4b71e1c14d01fb"))
            elif packet == coordinator_module.command("reporting_on"):
                callback(None, bytes.fromhex("fc2311400000eeff000000000e3fc6100000453d"))
                callback(None, bytes.fromhex("fc230a43430000000000000000000000000000d5"))

        client = SimpleNamespace(services=SimpleNamespace(get_characteristic=lambda identifier:
            identifier if identifier in (coordinator_module.uuid("2a19"), coordinator_module.NOTIFY, coordinator_module.WRITE) else None),
            is_connected=True, read_gatt_char=AsyncMock(return_value=b"\x45"),
            start_notify=AsyncMock(side_effect=subscribe), stop_notify=AsyncMock(),
            write_gatt_char=AsyncMock(side_effect=write))

        @asynccontextmanager
        async def connect(*args):
            yield client

        with patch.object(coordinator_module, "connect_device", connect), patch.object(asyncio, "sleep", AsyncMock()):
            result = await coordinator._async_update_data()
        self.assertEqual(result["gev_status"], "telemetry_received")
        self.assertEqual(result["battery_percent"], 69)
        self.assertEqual(result["speed_kmh"], 0)
        self.assertEqual(result["motor_speed_limit_kmh"], 45)
        self.assertEqual(result["speed_profile_start_kmh"], 42)
        self.assertEqual(result["speed_profile_end_kmh"], 45)
        self.assertEqual(result["speed_profile_flags"], 0)
        self.assertEqual([call.args[1] for call in client.write_gatt_char.await_args_list],
            [coordinator_module.command(name) for name in
             ("connect", "read_speed_profile", "read_motor_speed_limit", "fitness", "reporting_on", "riding", "reporting_off", "disconnect")])

    async def test_unacknowledged_gev_keeps_battery_and_drops_previous_telemetry(self):
        entry = SimpleNamespace(data={"address": "AA", "proprietary": True}, options={}, title="bike")
        coordinator = coordinator_module.GiantCoordinator(SimpleNamespace(), entry)
        coordinator.data = {"speed_kmh": 25, "battery": 70}
        def characteristic(identifier):
            return identifier if identifier in (coordinator_module.uuid("2a19"), coordinator_module.NOTIFY, coordinator_module.WRITE) else None
        client = SimpleNamespace(services=SimpleNamespace(get_characteristic=characteristic),
            is_connected=True, read_gatt_char=AsyncMock(return_value=b"\x45"),
            start_notify=AsyncMock(), stop_notify=AsyncMock(), write_gatt_char=AsyncMock())
        @asynccontextmanager
        async def connect(*args):
            yield client
        with patch.object(coordinator_module, "connect_device", connect), patch.object(asyncio, "sleep", AsyncMock()):
            result = await coordinator._async_update_data()
        self.assertEqual(result["battery"], 69)
        self.assertEqual(result["gev_status"], "no_ack")
        self.assertNotIn("speed_kmh", result)
        writes = [call.args[1] for call in client.write_gatt_char.await_args_list]
        self.assertEqual(writes, [coordinator_module.command("connect"), coordinator_module.command("disconnect")])
        client.stop_notify.assert_awaited_once_with(coordinator_module.NOTIFY)
