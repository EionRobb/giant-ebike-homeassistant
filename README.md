# Giant E-bike for Home Assistant

Read your Giant e-bike's battery level, speed, cadence, torque, power and reported distance through Bluetooth. Uses Home Assistant Bluetooth or an active ESPHome Bluetooth proxy.

Read-only diagnostic sensors also show the stored motor speed limit, speed profile thresholds and raw profile flags. These settings do not confirm the actual assistance cutoff.

Tested with the Giant Explore E+1 2023. Available readings depend on your bike; other models may differ. The bike must be switched on and in range.

## Install

Requires Home Assistant 2026.12 or newer and a Bluetooth adapter or active Bluetooth proxy.

1. Install [BLE Battery](https://github.com/EionRobb/ble-battery-homeassistant#install) first. Giant E-bike uses it for Bluetooth connections; you do not need to add a separate BLE Battery device.
2. Click the button below, add the repository if prompted, and install **Giant E-bike**.
3. Restart Home Assistant.

[![Add Giant E-bike to Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=EionRobb&repository=giant-ebike-homeassistant&category=integration)

Click the button below, or go to **Settings → Devices & services → Add integration → Giant E-bike**.

[![Add Giant E-bike integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=giant_ebike)

## Configure

Switch on the bike and close RideControl, then enter:

- **Device Bluetooth address:** the bike's address shown by a Bluetooth scanner, such as `AA:BB:CC:DD:EE:FF`.
- **Device name:** a name of your choice.
- **Bluetooth source address:** leave blank for automatic selection, or enter a proxy's Bluetooth address to use that proxy.
- **Polling interval:** how often to read the bike, in seconds. The default is `300` (five minutes).
- **Enable experimental Giant telemetry:** leave enabled for the additional Giant readings. Disable it to use standard Bluetooth measurements only.

Use **Refresh Giant telemetry** for an immediate reading. Connection, polling and telemetry settings can be changed from the integration's options.

When the bike switches off or goes out of range, its last successful readings and read times stay unchanged. Cadence and power need pedalling to change. Reported distance has not been confirmed as the bike's lifetime odometer.
