"""Support for Tuya IR Remote Control."""
import json
import logging
import asyncio
import struct
import voluptuous as vol
import homeassistant.helpers.config_validation as cv
from tinytuya import Contrib, ERR_JSON, ERR_TIMEOUT
from tinytuya.Contrib import RFRemoteControlDevice
import threading

from .const import (
    DOMAIN,
    DEFAULT_FRIENDLY_NAME,
    CONF_LOCAL_KEY,
    CONF_PROTOCOL_VERSION,
    CONF_CONTROL_TYPE,
    CONF_CLOUD_INFO,
    CONF_PERSISTENT_CONNECTION,
    CONF_HAS_TEMP_HUMIDITY_SENSOR,
    CODE_STORAGE_VERSION,
    CODE_STORAGE_CODES,
    NOTIFICATION_TITLE,
    DEFAULT_PERSISTENT_CONNECTION
)

from homeassistant.const import (
    CONF_NAME,
    CONF_HOST,
    CONF_DEVICE_ID,
)
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.exceptions import HomeAssistantError
from homeassistant.components.persistent_notification import async_create
from homeassistant.components.remote import (
    ATTR_COMMAND_TYPE,
    ATTR_TIMEOUT,
    ATTR_ALTERNATIVE,
    ATTR_COMMAND,
    ATTR_DEVICE,
    ATTR_DELAY_SECS,
    ATTR_NUM_REPEATS,
    ATTR_HOLD_SECS,
    PLATFORM_SCHEMA,
    RemoteEntity,
    RemoteEntityFeature,
)
from homeassistant.helpers.storage import Store

from .rc_encoder import rc_auto_encode, rc_auto_decode
from .status import dp_query_unsupported

PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend(
    {
            vol.Required(CONF_NAME, default=DEFAULT_FRIENDLY_NAME): cv.string,
            vol.Required(CONF_HOST): cv.string,
            vol.Required(CONF_DEVICE_ID): cv.string,
            vol.Required(CONF_LOCAL_KEY): cv.string,
            vol.Required(CONF_PROTOCOL_VERSION, default="3.3"): vol.In(
                ["3.1", "3.2", "3.3", "3.4", "3.5"]
            ),
            vol.Required(CONF_PERSISTENT_CONNECTION, default=DEFAULT_PERSISTENT_CONNECTION): cv.boolean,
    }
)

_LOGGER = logging.getLogger(__name__)

# Serialize Home Assistant polls and actions before executor work; the instance
# lock protects TinyTuya I/O.
PARALLEL_UPDATES = 1


def _yaml_quote(value):
    """Quote a name for a YAML example, so that e.g. "off" is not read as False."""
    return json.dumps(str(value), ensure_ascii=False)


async def async_setup_entry(hass, entry, async_add_entities, discovery_info=None):
    """Set up the Tuya IR Remote Control entry."""
    await async_setup_platform(hass, entry.data, async_add_entities, discovery_info, entry=entry)


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None, entry=None):
    """Set up platform."""
    if config == None:
        _LOGGER.error("Configuration is empty")
        return
    
    name = config.get(CONF_NAME, DEFAULT_FRIENDLY_NAME)
    dev_id = config.get(CONF_DEVICE_ID)
    host = config.get(CONF_HOST)
    local_key = config.get(CONF_LOCAL_KEY)
    protocol_version = config.get(CONF_PROTOCOL_VERSION)
    cloud_info = config.get(CONF_CLOUD_INFO, None)
    persistent_connection = config.get(CONF_PERSISTENT_CONNECTION, DEFAULT_PERSISTENT_CONNECTION)
    control_type = config.get(CONF_CONTROL_TYPE, 0)

    if name is None or host is None or dev_id is None or local_key is None:
        _LOGGER.error("Missing required configuration items")
        return

    _LOGGER.debug("Setting up Tuya IR Remote Control: name=%s, dev_id=%s, host=%s, local_key=%s, protocol_version=%s, persistent_connection=%s, control_type=%s, cloud_info=%s", name, dev_id, host, local_key, protocol_version, persistent_connection, control_type, cloud_info)

    remote = TuyaRC(name, dev_id, host, local_key, protocol_version, persistent_connection, cloud_info, control_type=control_type, entry=entry)
    # Update availability of the device
    await hass.async_add_executor_job(remote._update_availibility)

    async_add_entities([remote])


class TuyaRC(RemoteEntity):
    # Short network timeouts so that an offline device fails fast and does not
    # block the HA executor pool for tens of seconds. With these values, an
    # unreachable device returns an error in roughly 5 * 2 + 0.5 = ~10s instead
    # of the tinytuya defaults of ~45s.
    _CONNECTION_TIMEOUT = 5
    _CONNECTION_RETRY_DELAY = 0.5
    _CONNECTION_RETRY_LIMIT = 2

    # Standard Tuya DPs reported by IR hubs that bundle a temperature/humidity
    # sensor (Tuya category "wnykq"), independent of control_type. Not every
    # hub has this hardware, so these keys are simply absent from status()'s
    # dps on ones that don't.
    DP_TEMPERATURE = "101"  # temp_current, tenths of a degree Celsius
    DP_HUMIDITY = "102"     # humidity_value, percent

    def __init__(self, name, dev_id, address, local_key, protocol_version, persistent_connection=DEFAULT_PERSISTENT_CONNECTION, cloud_info=None, control_type=0, entry=None):
        self._name = name
        self._dev_id = dev_id
        self._address = address
        self._local_key = local_key
        self._protocol_version = protocol_version
        self._persistent_connection = persistent_connection
        self._cloud_info = cloud_info
        self._control_type = control_type or 0
        self._entry = entry

        self._storage = None
        self._codes = {}
        self._available = False
        self._unavailable_logged = False
        self._dps = {}

        self._device = None
        self._device_RF = None
        self._lock = threading.Lock()

    def _init(self):
        if self._device:
            return
        _LOGGER.debug("Initializing device %s (address: %s, protocol_version: %s, persistent_connection: %s, control_type: %s)...", self._dev_id, self._address, self._protocol_version, self._persistent_connection, self._control_type)
        # Passing a non-zero control_type tells tinytuya to skip the network-heavy
        # detect_control_type() call that would otherwise run inside __init__ and
        # block for many seconds on an offline device.
        self._device = Contrib.IRRemoteControlDevice(
            dev_id=self._dev_id,
            address=self._address,
            local_key=self._local_key,
            version=float(self._protocol_version),
            persist=self._persistent_connection,
            control_type=self._control_type or 0,
            connection_timeout=self._CONNECTION_TIMEOUT,
            connection_retry_delay=self._CONNECTION_RETRY_DELAY,
            connection_retry_limit=self._CONNECTION_RETRY_LIMIT,
        )
        _LOGGER.debug("Device %s initialized.", self._dev_id)

    def _init_rf(self):
        # RF device is created on demand (lazy) so that _update_availibility()
        # does not pay for a second blocking constructor on every poll.
        if self._device_RF:
            return
        _LOGGER.debug("Initializing RF device %s...", self._dev_id)
        self._device_RF = RFRemoteControlDevice.RFRemoteControlDevice(
            dev_id=self._dev_id,
            address=self._address,
            local_key=self._local_key,
            version=float(self._protocol_version),
            persist=self._persistent_connection,
            control_type=self._control_type or 0,
            connection_timeout=self._CONNECTION_TIMEOUT,
            connection_retry_delay=self._CONNECTION_RETRY_DELAY,
            connection_retry_limit=self._CONNECTION_RETRY_LIMIT,
        )
        _LOGGER.debug("RF device %s initialized.", self._dev_id)

    def _deinit(self):
        if self._device:
            try:
                self._device.close()
            except Exception:
                _LOGGER.debug("Error closing IR device", exc_info=True)
            self._device = None
            _LOGGER.debug("Device %s deinitialized.", self._dev_id)
        if self._device_RF:
            try:
                self._device_RF.close()
            except Exception:
                _LOGGER.debug("Error closing RF device", exc_info=True)
            self._device_RF = None
            _LOGGER.debug("RF device %s deinitialized.", self._dev_id)

    @staticmethod
    def _update_entry_data(hass, entry, new_data):
        """Store data detected at runtime without reloading the entry; runs on the event loop."""
        hass.data.setdefault(DOMAIN, {}).setdefault(entry.entry_id, {})["entry_data"] = dict(new_data)
        hass.config_entries.async_update_entry(entry, data=new_data)

    def _persist_control_type(self, control_type):
        """Persist a freshly detected control_type to the config entry.

        Called from the executor thread (via _update_availibility), so we
        schedule the actual update on the event loop via call_soon_threadsafe.
        Skips silently when hass/entry are not yet wired up (e.g. during the
        very first availability probe before async_add_entities()).
        """
        if not self._entry or not control_type:
            return
        if self._entry.data.get(CONF_CONTROL_TYPE) == control_type:
            return
        hass = getattr(self, "hass", None)
        if hass is None:
            return
        new_data = {**self._entry.data, CONF_CONTROL_TYPE: control_type}
        entry = self._entry

        def _do_update():
            self._update_entry_data(hass, entry, new_data)

        hass.loop.call_soon_threadsafe(_do_update)
        _LOGGER.debug("Persisted control_type=%s for %s", control_type, self._dev_id)

    def _persist_has_temp_humidity_sensor(self):
        """Persist that this device reports a temperature/humidity sensor.

        Mirrors _persist_control_type(): once detected, sensor.py keeps
        exposing the sensor entities even if a later poll (e.g. right after
        a reboot) does not include those DPs in its status response yet.
        """
        if self.DP_TEMPERATURE not in self._dps or self.DP_HUMIDITY not in self._dps:
            return
        if not self._entry or self._entry.data.get(CONF_HAS_TEMP_HUMIDITY_SENSOR):
            return
        hass = getattr(self, "hass", None)
        if hass is None:
            return
        entry = self._entry

        def _do_update():
            new_data = {**entry.data, CONF_HAS_TEMP_HUMIDITY_SENSOR: True}
            self._update_entry_data(hass, entry, new_data)

        hass.loop.call_soon_threadsafe(_do_update)
        _LOGGER.debug("Persisted has_temp_humidity_sensor=True for %s", self._dev_id)

    @property
    def available(self):
        return self._available

    @property
    def state(self):
        return 'online' if self._available else 'offline'

    @property
    def name(self):
        return self._name

    @property
    def unique_id(self):
        return self._dev_id

    @property
    def should_poll(self):
        return True

    @property
    def device_info(self):
        return DeviceInfo(
            name=self._name,
            manufacturer="Tuya",
            identifiers={(DOMAIN, self._dev_id)},
            connections={(DOMAIN, self._cloud_info['mac'])} if self._cloud_info and 'mac' in self._cloud_info else set(),
            model=self._cloud_info['model'] if self._cloud_info and 'model' in self._cloud_info else None,
            serial_number=self._cloud_info['sn'] if self._cloud_info and 'sn' in self._cloud_info else None,
        )

    @property
    def extra_state_attributes(self):
        # Make copy of self._cloud_info
        extra = self._cloud_info.copy() if self._cloud_info else {}
        if 'icon' in extra:
            extra['icon_url'] = extra['icon']
            del extra['icon']
        # Add some extra attributes
        extra['protocol_version'] = self._protocol_version
        if self._device:
            extra['control_type'] = self._device.control_type
        extra['learned_commands'] = str({device: str(list(commands.keys())) for device, commands in self._codes.items()})
        # Mirrored here (rather than only exposed via the properties below) so
        # that sensor.py's state-change subscription actually fires when
        # these values change - see TuyaIRTemperatureSensor/TuyaIRHumiditySensor.
        if self.temp_humidity_supported:
            extra['temperature'] = self.temperature
            extra['humidity'] = self.humidity
        return extra

    @property
    def temp_humidity_supported(self):
        """Whether this device reports a temperature/humidity sensor."""
        if self._entry and self._entry.data.get(CONF_HAS_TEMP_HUMIDITY_SENSOR):
            return True
        return self.DP_TEMPERATURE in self._dps and self.DP_HUMIDITY in self._dps

    @property
    def temperature(self):
        """Current temperature in Celsius, or None if not reported."""
        raw = self._dps.get(self.DP_TEMPERATURE)
        return raw / 10 if isinstance(raw, (int, float)) else None

    @property
    def humidity(self):
        """Current relative humidity in percent, or None if not reported."""
        raw = self._dps.get(self.DP_HUMIDITY)
        return raw if isinstance(raw, (int, float)) else None

    @property
    def supported_features(self):
        return RemoteEntityFeature.LEARN_COMMAND | RemoteEntityFeature.DELETE_COMMAND

    async def async_added_to_hass(self):
        """Publish this entity into hass.data for infrared.py to find.

        Only fires after a successful add, so a disabled entity (which never
        reaches this hook) correctly leaves nothing for infrared.py to bind to.
        """
        await super().async_added_to_hass()
        if self._entry is not None:
            self.hass.data.setdefault(DOMAIN, {}).setdefault(self._entry.entry_id, {})["remote_entity"] = self

    async def async_will_remove_from_hass(self):
        _LOGGER.debug("Removing device %s from Home Assistant...", self._dev_id)
        if self._entry is not None:
            entry_data = self.hass.data.get(DOMAIN, {}).get(self._entry.entry_id, {})
            if entry_data.get("remote_entity") is self:
                del entry_data["remote_entity"]
        self._deinit()

    def _receive_button(self, timeout):
        with self._lock:
            self._init()
            try:
                return self._device.receive_button(timeout)
            except struct.error as e:
                # tinytuya's receive_button() decodes the response with
                # base64_to_pulses() / print_pulses() right after capture.
                # If the device returned a too-short or odd-length payload
                # (e.g. corrupted/partial IR capture, weak signal, dying
                # batteries in the remote) those helpers raise struct.error
                # instead of returning a usable code. Surface a friendlier
                # message to the user so they know to retry.
                _LOGGER.warning("Received corrupted IR code (struct.error: %s). Likely cause: weak signal, partial capture, or unsupported remote.", e, exc_info=True)
                raise HomeAssistantError("Received a corrupted or too-short IR code. Try again, holding the remote closer to the device, pressing the button firmly, and replacing the remote's batteries if it is weak.")
            except Exception as e:
                _LOGGER.error("Failed to receive button, exception %s: %s", type(e), e, exc_info=True)
                raise HomeAssistantError("tinytuya library internal error, please check the logs.")
    
    def _send_button(self, pulses):
        with self._lock:
            try:
                self._init()
                if type(pulses) == str:
                    _LOGGER.debug("Sending command as base64: '%s'", pulses)
                    try:
                        return self._device.send_button(pulses)
                    except Exception as e:
                        _LOGGER.error("Failed to send command as base64, exception %s: %s", type(e), e, exc_info=True)
                        raise HomeAssistantError("tinytuya library internal error, please check the logs.")
                else:
                    _LOGGER.debug("Sending command as pulses: '%s'", pulses)
                    b64 = Contrib.IRRemoteControlDevice.pulses_to_base64(pulses)
                    _LOGGER.debug("Converted to base64: '%s'", b64)
                    try:
                        return self._device.send_button(b64)
                    except Exception as e:
                        _LOGGER.error("Failed to send command as pulses, exception %s: %s", type(e), e, exc_info=True)
                        raise HomeAssistantError("tinytuya library internal error, please check the logs.")
            except Exception as e:
                self._deinit()
                raise e
    
    def _receive_button_rf(self, timeout):
        with self._lock:
            try:
                self._init_rf()
                try:
                    return self._device_RF.rf_receive_button(timeout=timeout)
                except struct.error as e:
                    # See _receive_button() for the rationale; the same
                    # base64_to_pulses() / print_pulses() chain runs for RF.
                    _LOGGER.warning("Received corrupted RF code (struct.error: %s). Likely cause: weak signal, partial capture, or unsupported remote.", e, exc_info=True)
                    raise HomeAssistantError("Received a corrupted or too-short RF code. Try again, holding the remote closer to the device, pressing the button firmly, and replacing the remote's batteries if it is weak.")
                except Exception as e:
                    _LOGGER.error("Failed to receive RF button, exception %s: %s", type(e), e, exc_info=True)
                    raise HomeAssistantError("tinytuya library internal rf error, please check the logs.")
            except Exception as e:
                self._deinit()
                raise e
    
    def _send_button_rf(self, base64):
        with self._lock:
            try:
                self._init_rf()
                try:
                    _LOGGER.debug("Sending command as base64: '%s'", base64)
                    return self._device_RF.rf_send_button(base64)
                except Exception as e:
                    _LOGGER.error("Failed to send RF button, exception %s: %s", type(e), e, exc_info=True)
                    raise HomeAssistantError("tinytuya library internal rf error, please check the logs.")
            except Exception as e:
                self._deinit()
                raise e

    async def _async_load_storage_files(self):
        if not self._storage:
            self._storage = Store(self.hass, CODE_STORAGE_VERSION, CODE_STORAGE_CODES)
        self._codes.update(await self._storage.async_load() or {})

    async def async_turn_on(self, **kwargs):
        """Turn the device on."""
        raise HomeAssistantError("Turning on is not supported for this device.")

    async def async_turn_off(self, **kwargs):
        """Turn the device off."""
        raise HomeAssistantError("Turning off is not supported for this device.")

    def _err900_means_reachable(self, status):
        """Return True when a protocol 3.5 hub's ERR 900 is a live connection."""
        if not isinstance(status, dict):
            return False
        if str(status.get("Err", "")).strip() not in (str(ERR_JSON), "900"):
            return False
        try:
            version = float(self._protocol_version)
        except (TypeError, ValueError):
            return False
        return (
            version >= 3.5
            and self._device is not None
            and self._device.control_type in (1, 2)
        )

    def _log_unavailable(self, message, *args, **kwargs):
        """Log the start of an outage as an error; later polls of the same outage only at debug level."""
        if self._unavailable_logged:
            _LOGGER.debug(message, *args)
        else:
            _LOGGER.error(message, *args, **kwargs)
            self._unavailable_logged = True

    def _update_availibility(self):
        if not self._lock.acquire(blocking=False):
            _LOGGER.debug("Skipping availability update for busy device %s", self._dev_id)
            return
        try:
            self._update_availibility_locked()
        finally:
            self._lock.release()

    def _update_availibility_locked(self):
        _LOGGER.debug("Updating device %s availibility...", self._dev_id)
        try:
            self._init()
            status = self._device.status()
            # tinytuya documents that an IR bridge can accept a connection after
            # reboot but ignore status() until it receives a command. A power-
            # cycled bridge answers status() with ERR_JSON 900 ("json obj data
            # unvalid") — its DP cache is empty until a SET repopulates it — as
            # well as the ERR_TIMEOUT case. study_end() is its non-transmitting
            # wake probe for the detected control type; retry status() once after.
            if self._device.control_type and (
                status is None
                or (
                    isinstance(status, dict)
                    and str(status.get("Err", "")).strip()
                    in (str(ERR_JSON), str(ERR_TIMEOUT))
                )
            ):
                _LOGGER.debug(
                    "Waking IR device %s after an unresponsive status request",
                    self._dev_id,
                )
                self._device.study_end()
                status = self._device.status()
            # Hubs without DP_QUERY (IRC01_T1 and the same family) keep
            # answering "json obj data unvalid" after the wake probe. The
            # decrypted frame means they are online; do not mark them
            # unavailable and do not store the error dict as datapoints.
            # From @ohle90, issue #46.
            # A protocol 3.5 ERR 900 with a known control type is the same
            # idea for hubs whose payload text differs. Based on @dredwater,
            # issue #24.
            if (
                dp_query_unsupported(status)
                and self._device
                and self._device.control_type in (1, 2)
            ) or self._err900_means_reachable(status):
                _LOGGER.debug(
                    "Treating protocol %s status Err=900 as reachable; control_type=%s was accepted.",
                    self._protocol_version,
                    self._device.control_type if self._device else None,
                )
                status = None
            _LOGGER.debug("Device status: %s", status)
            # None means the device acknowledged the request with an empty
            # packet: it is reachable but has no datapoints to report. Some IR
            # blasters expose none at all, yet send_button() works on the same
            # connection. An unreachable or misconfigured device does not give
            # None; tinytuya returns an error dict for it (901, 902, 904, 905,
            # 914), which still marks the device unavailable.
            self._available = status is None or (bool(status) and "Error" not in status)
            if self._available and isinstance(status, dict):
                self._dps.update(status.get("dps") or {})
            if not self._available:
                self._log_unavailable("Device %s is not available, status: %s", self._dev_id, status)
        except Exception as e:
            self._available = False
            self._log_unavailable(
                "Failed to update device %s, exception %s: %s", self._dev_id, type(e), e, exc_info=True
            )
        # If status succeeded but tinytuya could not detect the control_type
        # (e.g. device was offline at the time of construction), force a
        # full re-init on the next poll so detection is retried with a now
        # responsive device. Without this, send_command() would later raise
        # RuntimeError on tinytuya >= 1.18.0.
        if self._available and self._device and not self._device.control_type:
            _LOGGER.warning(
                "control_type for %s is not detected, will re-initialize on next poll",
                self._dev_id,
            )
            self._available = False
        # If detection succeeded and we did not have it cached, persist so
        # future restarts skip the slow detect_control_type() altogether.
        # We compare against the entry data (not just the in-memory copy)
        # so that a missed persist on a previous tick is retried.
        if self._available and self._device and self._device.control_type:
            self._control_type = self._device.control_type
            self._persist_control_type(self._control_type)
        if self._available:
            self._persist_has_temp_humidity_sensor()
        if not self._available:
            self._deinit()
        elif self._unavailable_logged:
            _LOGGER.info("Device %s is available again", self._dev_id)
            self._unavailable_logged = False
        _LOGGER.debug("Device %s is available: %s", self._dev_id, self._available)

    async def async_update(self):
        """Update the device."""
        if self._lock.locked():
            _LOGGER.debug("Skipping availability update for busy device %s", self._dev_id)
            return
        await self.hass.async_add_executor_job(self._update_availibility)
        await self._async_load_storage_files()

    async def async_send_ir_pulses(self, pulses):
        """Send raw IR pulses (unsigned mark/space durations in µs, tinytuya format)
        through this entity's connection, for infrared.py's emitter entity to reuse."""
        try:
            await self.hass.async_add_executor_job(self._send_button, pulses)
        except HomeAssistantError:
            raise
        except Exception as e:
            _LOGGER.error("Failed to send IR pulses via infrared platform, exception %s: %s", type(e), e, exc_info=True)
            raise HomeAssistantError(str(e)) from e

    async def async_send_command(self, command, **kwargs):
        """Send a list of commands to a device."""
        device = kwargs.get(ATTR_DEVICE, None)
        repeat = kwargs.get(ATTR_NUM_REPEATS, 1)
        repeat_delay = kwargs.get(ATTR_DELAY_SECS, 0)
        hold = kwargs.get(ATTR_HOLD_SECS, 0)
        
        if hold != 0:
            raise NotImplementedError("Hold time is not supported.")
        
        try:
            await self._async_load_storage_files()
            for n in range(repeat):
                for cmd in command:
                    if device:
                        if not device in self._codes:
                            raise KeyError(f"Device '{device}' not found in the codes storage.")
                        if not cmd in self._codes[device]:
                            raise KeyError(f"Command '{cmd}' not found in the codes storage for device '{device}'.")
                        code = self._codes[device][cmd]
                        _LOGGER.debug("Sending command '%s' for device '%s', code: %s", cmd, device, code)
                    else:
                        code = cmd
                        _LOGGER.debug("Sending command, code: '%s'", code)
                    if code.startswith("rf:"):
                        await self.hass.async_add_executor_job(self._send_button_rf, code[3:])
                    else:
                        pulses = rc_auto_encode(code)
                        _LOGGER.debug("Command pulses: %s", pulses)
                        await self.hass.async_add_executor_job(self._send_button, pulses)
                    if n < repeat - 1 and repeat_delay > 0:
                        await asyncio.sleep(repeat_delay)
        except Exception as e:
            _LOGGER.error("Failed to send command, exception %s: %s", type(e), e, exc_info=True)
            raise HomeAssistantError(str(e))

    async def async_learn_command(self, **kwargs):
        """Learn a command to a device, or just show the received command code."""
        device = kwargs.get(ATTR_DEVICE, None)
        commands = kwargs.get(ATTR_COMMAND, [])
        command_type = kwargs.get(ATTR_COMMAND_TYPE, "ir")
        alternative = kwargs.get(ATTR_ALTERNATIVE, None)
        timeout = kwargs.get(ATTR_TIMEOUT, 10)

        if len(commands) != 1:
            raise ValueError("You need to specify exactly one command to learn.")

        command = commands[0]
        notification_id = "learn_command_" + self._dev_id + "_" + str(device) + "_" + command
        
        try:
            if not command: raise ValueError("You need to specify a command name to learn.")
            if command_type != "ir" and command_type != "rf": raise NotImplementedError(f'Unknown command type "{command_type}", only "ir" and "rf" is supported.')
            if alternative != None: raise ValueError('"Alternative" option is not supported.')
            if self._lock.locked():
                raise HomeAssistantError("Device is busy, please wait and try again.")
            async_create(
                self.hass,
                f'Press the "<b>{command}</b>" button.',
                title=NOTIFICATION_TITLE,
                notification_id=notification_id,
            )
            
            _LOGGER.debug(f"Waiting for button press...")
            if command_type == "ir":
                button = await self.hass.async_add_executor_job(self._receive_button, timeout)
            elif command_type == "rf":
                button = await self.hass.async_add_executor_job(self._receive_button_rf, timeout)
            _LOGGER.debug("Button pressed: %s", button)
            if button == None: raise TimeoutError("Timeout. Please try again.")
            if isinstance(button, dict) and "Error" in button:
                self._deinit()
                raise HomeAssistantError(button["Error"])
            if not isinstance(button, str):
                # tinytuya's receive_button() returns the last raw response it
                # saw (typically a dict) when no proper button code was reported
                # before the timeout - e.g. the device only echoed the study
                # command back. Tell the user to retry rather than show the raw
                # dump that mostly looks like an internal error.
                _LOGGER.warning("Did not receive a button code before timeout, last response: %r", button)
                self._deinit()
                raise ValueError("The device did not report a button code in time. Please try again: hold the remote closer, press the button firmly for ~1 second, or increase the learn timeout.")
            
            if command_type == "ir":
                pulses = Contrib.IRRemoteControlDevice.base64_to_pulses(button)
                if len(pulses) < 4:
                    raise ValueError("This IR code is too short and seems to be invalid. Please try to learn the command again.")
                decoded = rc_auto_decode(pulses)
                decoded_raw = rc_auto_decode(pulses, force_raw=True)

                direct_code_example = f'<pre>service: remote.send_command\ntarget:\n  entity_id: {self.entity_id}\ndata:\n  command: {decoded}</pre>'
                direct_code_example_raw = f'If code above is not working, you can try to use the raw code:\n<pre>service: remote.send_command\ntarget:\n  entity_id: {self.entity_id}\ndata:\n  command: {decoded_raw}</pre>But <a href="https://github.com/ClusterM/localtuya_rc/issues">create a bug report</a> in such case, please.'
            elif command_type == "rf":
                decoded = "rf:" + button
                decoded_raw = "rfraw:" + button
                direct_code_example = f'<pre>service: remote.send_command\ntarget:\n  entity_id: {self.entity_id}\ndata:\n  command: {decoded}</pre>'
                direct_code_example_raw = f'If code above is not working, you can try to use the raw code:\n<pre>service: remote.send_command\ntarget:\n  entity_id: {self.entity_id}\ndata:\n  command: {decoded_raw}</pre>But <a href="https://github.com/ClusterM/localtuya_rc/issues">create a bug report</a> in such case, please.'
            
            if device:
                await self._async_load_storage_files()
                self._codes.setdefault(device, {}).update({command: decoded})
                await self._storage.async_save(self._codes)
                self.schedule_update_ha_state() # Update device attributes
                msg = f'Successfully learned command "<b>{command}</b>" for device "<b>{device}</b>", code:\r\n<pre>{decoded}</pre>' + \
                    (f"Raw code:<pre>{decoded_raw}</pre>" if not decoded.startswith("raw:") else "") + \
                    "\n\nNow you can use this device identifier and command name in your automations and scripts with the 'remote.send_command' service. Example:" + \
                    f'<pre>service: remote.send_command\ntarget:\n  entity_id: {self.entity_id}\ndata:\n  device: {_yaml_quote(device)}\n  command: {_yaml_quote(command)}</pre>' + \
                    "\n\nOr you can use the button code directly in your automations and scripts with the 'remote.send_command' service. Example:" + \
                    direct_code_example + \
                    (f"\n\n{direct_code_example_raw}" if not decoded.startswith("raw:") else "")
            else:
                msg = f'Successfully received command "{command}", code:\r\n<pre>{decoded}</pre>' + \
                    (f"Raw code:<pre>{decoded_raw}</pre>" if not decoded.startswith("raw:") else "") + \
                    "\n\nNow you can use this code in your automations and scripts with the 'remote.send_command' service. Example:" + \
                    direct_code_example + \
                    (f"\n\n{direct_code_example_raw}" if not decoded.startswith("raw:") else "")
                
            if decoded.startswith("raw:"):
                msg += "\r\n\r\n<b>Warning</b>: this command is learned in raw format, e.g. it can't be decoded using known protocol decoders. It's better to try to learn the command again but it's ok if you keep seeing this message."

            async_create(
                self.hass,
                msg,
                title=NOTIFICATION_TITLE,
                notification_id=notification_id,
            )
        except Exception as e:
            _LOGGER.error("Failed to learn command, exception %s: %s", type(e), e, exc_info=True)
            async_create(
                self.hass,
                f'Cannot learn command "{command}": {e}',
                title=NOTIFICATION_TITLE,
                notification_id=notification_id,
            )
            raise HomeAssistantError(str(e))

    async def async_delete_command(self, **kwargs):
        """Delete a command from a device."""
        device = kwargs.get(ATTR_DEVICE, None)
        commands = kwargs.get(ATTR_COMMAND, [])
        
        if not device:
            raise HomeAssistantError("You need to specify a device.")

        await self._async_load_storage_files()

        if not device in self._codes:
            raise HomeAssistantError(f"Device '{device}' not found in the codes storage.")

        deleted = False
        for command in commands:
            if device in self._codes and command in self._codes[device]:
                del self._codes[device][command]
                deleted = True
                async_create(
                    self.hass,
                    f'Successfully deleted command "{command}" for device "{device}".',
                    title=NOTIFICATION_TITLE
                )
        if not deleted:
            raise HomeAssistantError(f'Command "{command}" for device "{device}" not found.')

        # Remove device if no commands left
        if device in self._codes and not self._codes[device]:
            del self._codes[device]

        await self._storage.async_save(self._codes)
