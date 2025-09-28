"""BGH Smart integration."""

import logging
from datetime import timedelta

import voluptuous as vol

import homeassistant.helpers.config_validation as cv

try:
    from homeassistant.components.climate import ClimateEntity, PLATFORM_SCHEMA
except ImportError:
    from homeassistant.components.climate import ClimateDevice as ClimateEntity, PLATFORM_SCHEMA

from homeassistant.components.climate.const import (
    ClimateEntityFeature,
    HVACMode,
    ATTR_HVAC_MODE,
    SWING_ON,
    SWING_OFF,
    PRESET_NONE,
    PRESET_SLEEP,
    PRESET_BOOST,
    PRESET_ECO,
    FAN_LOW,
    FAN_MEDIUM,
    FAN_HIGH,
    FAN_AUTO,
)
from homeassistant.const import (
    ATTR_TEMPERATURE,
    CONF_USERNAME,
    CONF_PASSWORD,
    STATE_UNKNOWN,
    UnitOfTemperature,
)

_LOGGER = logging.getLogger(__name__)

PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend({
    vol.Required(CONF_USERNAME): cv.string,
    vol.Required(CONF_PASSWORD): cv.string
})

MAP_MODE_ID = {
    0: HVACMode.OFF,
    1: HVACMode.COOL,
    2: HVACMode.HEAT,
    3: HVACMode.DRY,
    4: HVACMode.FAN_ONLY,
    254: HVACMode.AUTO,
}

MAP_FAN_MODE_ID = {
    1: FAN_LOW,
    2: FAN_MEDIUM,
    3: FAN_HIGH,
    254: FAN_AUTO,
}

MAP_SWING_MODE_ID = {
    0: SWING_OFF,
    8: SWING_OFF,
    16: SWING_ON,
    24: SWING_ON,
}

MAP_PRESET_MODE_ID = {
    0: PRESET_NONE,
    8: PRESET_BOOST,
    16: PRESET_NONE,
    24: PRESET_BOOST,
}

SCAN_INTERVAL = timedelta(seconds=10)


def setup_platform(hass, config, add_entities, discovery_info=None):
    """Set up the BGH Smart platform."""
    from . import solidmation

    username = config[CONF_USERNAME]
    password = config[CONF_PASSWORD]

    client = solidmation.SolidmationClient(username, password)

    if not client.token:
        _LOGGER.error("Could not connect to BGH Smart cloud")
        return

    devices = []
    for home in client.get_homes():
        home_devices = client.get_devices(home['HomeID'])
        for _device_id, device in home_devices.items():
            devices.append(device)

    add_entities(SolidmationHVAC(device, client) for device in devices)


class SolidmationHVAC(ClimateEntity):
    """Representation of a BGH Smart HVAC."""

    def __init__(self, device, client):
        """Initialize a BGH Smart HVAC."""
        self._device = device
        self._client = client

        self._device_name = self._device['device_name']
        self._device_id = self._device['device_id']
        self._home_id = self._device['device_data']['HomeID']
        self._min_temp = None
        self._max_temp = None
        self._current_temperature = None
        self._target_temperature = None
        self._mode = STATE_UNKNOWN
        self._fan_speed = FAN_AUTO
        self._swing_mode = SWING_OFF
        self._preset_mode = PRESET_NONE

        self._parse_data()

        self._hvac_modes = [
            HVACMode.AUTO,
            HVACMode.COOL,
            HVACMode.HEAT,
            HVACMode.DRY,
            HVACMode.FAN_ONLY,
            HVACMode.OFF,
        ]
        self._fan_modes = [FAN_AUTO, FAN_LOW, FAN_MEDIUM, FAN_HIGH]
        self._swing_modes = [SWING_ON, SWING_OFF]
        self._preset_modes = [PRESET_NONE, PRESET_ECO, PRESET_BOOST, PRESET_SLEEP]

        self._support = (
            ClimateEntityFeature.TARGET_TEMPERATURE
            | ClimateEntityFeature.FAN_MODE
            | ClimateEntityFeature.SWING_MODE
            | ClimateEntityFeature.PRESET_MODE
        )

    def _parse_data(self):
        """Parse the data in self._device."""
        self._min_temp = 17
        self._max_temp = 30

        if self._device['raw_data']:
            self._current_temperature = self._device['data']['temperature']
            self._target_temperature = self._device['data']['target_temperature']
            self._mode = MAP_MODE_ID[self._device['data']['mode_id']]
            self._fan_speed = MAP_FAN_MODE_ID[self._device['data']['fan_speed']]
            self._swing_mode = MAP_SWING_MODE_ID[self._device['data']['swing_mode']]
            self._preset_mode = MAP_PRESET_MODE_ID[self._device['data']['swing_mode']]

    def update(self):
        """Fetch new state data for this HVAC."""
        self._device = self._client.get_status(self._home_id, self._device_id)
        self._parse_data()

    @property
    def name(self):
        """Return the display name of this HVAC."""
        return self._device_name

    @property
    def unique_id(self):
        return self._device_id

    @property
    def temperature_unit(self):
        """BGH Smart API uses Celsius on the backend."""
        return UnitOfTemperature.CELSIUS

    @property
    def current_temperature(self):
        return self._current_temperature

    @property
    def target_temperature(self):
        return self._target_temperature

    @property
    def min_temp(self):
        return self._min_temp

    @property
    def max_temp(self):
        return self._max_temp

    @property
    def supported_features(self):
        return self._support

    @property
    def hvac_mode(self):
        return self._mode

    @property
    def hvac_modes(self):
        return self._hvac_modes

    @property
    def fan_mode(self):
        return self._fan_speed

    @property
    def fan_modes(self):
        return self._fan_modes

    @property
    def preset_modes(self):
        return self._preset_modes

    def set_mode(self):
        """Push the settings to the unit."""
        self._client.set_mode(
            self._device_id,
            self._mode,
            self._target_temperature,
            self._fan_speed,
            self._swing_mode,
            self._preset_mode,
        )
        self.update()

    def set_temperature(self, **kwargs):
        temperature = kwargs.get(ATTR_TEMPERATURE)
        operation_mode = kwargs.get(ATTR_HVAC_MODE)

        if temperature:
            self._target_temperature = temperature
        if operation_mode:
            self._mode = operation_mode

        self.set_mode()

    def set_hvac_mode(self, operation_mode):
        self._mode = operation_mode
        self.set_mode()

    def set_fan_mode(self, fan_mode):
        self._fan_speed = fan_mode
        self.set_mode()

    @property
    def swing_mode(self):
        return self._swing_mode

    @property
    def swing_modes(self):
        return self._swing_modes

    def set_swing_mode(self, swing_mode):
        self._swing_mode = swing_mode
        self.set_mode()

    @property
    def preset_mode(self):
        return self._preset_mode

    def set_preset_mode(self, preset_mode):
        self._preset_mode = preset_mode
        self.set_mode()
