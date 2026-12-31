"""Config flow for Qubo Smart Camera integration."""

from __future__ import annotations

import logging
from typing import Any
import uuid

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import aiohttp_client

from .api import QuboApiError, QuboAuthError, QuboCloudClient, QuboLoginLimitError
from .const import (
    AUTH_MODE_EMAIL,
    AUTH_MODE_PHONE,
    CONF_ACCESS_TOKEN,
    CONF_AUTH_MODE,
    CONF_BASE_URL,
    CONF_EMAIL,
    CONF_ENABLE_MQTT,
    CONF_MOTION_HOLD_SECONDS,
    CONF_MQTT_HOST,
    CONF_MQTT_PASSWORD,
    CONF_MQTT_PORT,
    CONF_MQTT_USERNAME,
    CONF_OTP,
    CONF_PASSWORD,
    CONF_PHONE,
    CONF_POLL_INTERVAL,
    CONF_REFRESH_TOKEN,
    CONF_SOURCE_DEVICE_ID,
    CONF_STREAM_QUALITY,
    CONF_STREAM_TYPE_OVERRIDE,
    CONF_SUBSCRIBER_KEY,
    CONF_TOKEN_TYPE,
    CONF_USER_APP_ID,
    CONF_USER_UUID,
    DEFAULT_BASE_URL,
    DEFAULT_ENABLE_MQTT,
    DEFAULT_MOTION_HOLD_SECONDS,
    DEFAULT_MQTT_HOST,
    DEFAULT_MQTT_PORT,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_STREAM_QUALITY,
    DEFAULT_TOKEN_TYPE,
    DOMAIN,
    STREAM_QUALITIES,
)

_LOGGER = logging.getLogger(__name__)


class QuboConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle config flow for Qubo Smart Camera."""

    VERSION = 1

    def __init__(self) -> None:
        self._pending: dict[str, Any] = {}
        self._source_device_id = str(uuid.uuid4())

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> QuboOptionsFlow:
        return QuboOptionsFlow(config_entry)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Choose email/password (recommended) or phone OTP."""
        if user_input is not None:
            mode = user_input[CONF_AUTH_MODE]
            if mode == AUTH_MODE_PHONE:
                return await self.async_step_phone()
            return await self.async_step_email()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_AUTH_MODE, default=AUTH_MODE_EMAIL): vol.In(
                        {
                            AUTH_MODE_EMAIL: "Email & Password (Recommended — long-lived token)",
                            AUTH_MODE_PHONE: "Phone Number & SMS OTP (1-hour token limit)",
                        }
                    )
                }
            ),
        )

    async def async_step_email(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            email = user_input[CONF_EMAIL].strip()
            password = user_input[CONF_PASSWORD]
            base_url = (user_input.get(CONF_BASE_URL) or DEFAULT_BASE_URL).strip()
            subscriber_key = (user_input.get(CONF_SUBSCRIBER_KEY) or "").strip() or None
            token_type = (user_input.get(CONF_TOKEN_TYPE) or DEFAULT_TOKEN_TYPE).strip()
            user_app_id = (user_input.get(CONF_USER_APP_ID) or "").strip() or self._source_device_id

            session = aiohttp_client.async_get_clientsession(self.hass)
            client = QuboCloudClient(
                session,
                base_url=base_url,
                subscriber_key=subscriber_key,
                token_type=token_type,
                source_device_id=self._source_device_id,
                user_app_id=user_app_id,
            )
            try:
                tokens = await client.login_with_email(email, password)
            except QuboLoginLimitError as err:
                _LOGGER.warning("Qubo login limit reached: %s", err)
                errors["base"] = "login_limit_reached"
            except QuboAuthError as err:
                _LOGGER.warning("Qubo email login rejected: %s", err)
                errors["base"] = "invalid_auth"
            except QuboApiError as err:
                _LOGGER.error("Qubo login failed: %s", err)
                errors["base"] = "cannot_connect"
            else:
                unique_id = tokens.user_uuid or email.lower()
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"Qubo ({email})",
                    data={
                        CONF_AUTH_MODE: AUTH_MODE_EMAIL,
                        CONF_EMAIL: email,
                        CONF_BASE_URL: base_url,
                        CONF_SUBSCRIBER_KEY: subscriber_key or "",
                        CONF_TOKEN_TYPE: token_type,
                        CONF_SOURCE_DEVICE_ID: self._source_device_id,
                        CONF_USER_APP_ID: user_app_id,
                        CONF_ACCESS_TOKEN: tokens.access_token,
                        CONF_REFRESH_TOKEN: tokens.refresh_token,
                        CONF_USER_UUID: tokens.user_uuid,
                        CONF_MQTT_USERNAME: tokens.mqtt_username,
                        CONF_MQTT_PASSWORD: tokens.mqtt_password,
                        CONF_MQTT_HOST: DEFAULT_MQTT_HOST,
                        CONF_MQTT_PORT: DEFAULT_MQTT_PORT,
                    },
                    options={
                        CONF_STREAM_QUALITY: DEFAULT_STREAM_QUALITY,
                        CONF_POLL_INTERVAL: DEFAULT_POLL_INTERVAL,
                        CONF_MOTION_HOLD_SECONDS: DEFAULT_MOTION_HOLD_SECONDS,
                        CONF_ENABLE_MQTT: DEFAULT_ENABLE_MQTT,
                        CONF_STREAM_TYPE_OVERRIDE: "",
                    },
                )

        return self.async_show_form(
            step_id="email",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_EMAIL): str,
                    vol.Required(CONF_PASSWORD): str,
                    vol.Optional(CONF_BASE_URL, default=DEFAULT_BASE_URL): str,
                    vol.Optional(CONF_SUBSCRIBER_KEY, default=""): str,
                    vol.Optional(CONF_TOKEN_TYPE, default=DEFAULT_TOKEN_TYPE): str,
                    vol.Optional(CONF_USER_APP_ID, default=""): str,
                }
            ),
        )

    async def async_step_phone(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            phone = user_input[CONF_PHONE].strip()
            base_url = (user_input.get(CONF_BASE_URL) or DEFAULT_BASE_URL).strip()
            subscriber_key = (user_input.get(CONF_SUBSCRIBER_KEY) or "").strip() or None
            session = aiohttp_client.async_get_clientsession(self.hass)
            client = QuboCloudClient(
                session,
                base_url=base_url,
                subscriber_key=subscriber_key,
                source_device_id=self._source_device_id,
            )
            try:
                await client.request_phone_otp(phone)
            except QuboApiError as err:
                _LOGGER.error("OTP request failed: %s", err)
                errors["base"] = "cannot_connect"
            else:
                self._pending = {
                    CONF_PHONE: phone,
                    CONF_BASE_URL: base_url,
                    CONF_SUBSCRIBER_KEY: subscriber_key or "",
                }
                return await self.async_step_otp()

        return self.async_show_form(
            step_id="phone",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PHONE): str,
                    vol.Optional(CONF_BASE_URL, default=DEFAULT_BASE_URL): str,
                    vol.Optional(CONF_SUBSCRIBER_KEY, default=""): str,
                }
            ),
        )

    async def async_step_otp(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            otp = user_input[CONF_OTP].strip()
            phone = self._pending[CONF_PHONE]
            base_url = self._pending[CONF_BASE_URL]
            subscriber_key = self._pending[CONF_SUBSCRIBER_KEY] or None
            session = aiohttp_client.async_get_clientsession(self.hass)
            client = QuboCloudClient(
                session,
                base_url=base_url,
                subscriber_key=subscriber_key,
                source_device_id=self._source_device_id,
            )
            try:
                tokens = await client.verify_phone_otp(phone, otp)
            except QuboAuthError as err:
                _LOGGER.warning("Qubo OTP verification rejected: %s", err)
                errors["base"] = "invalid_auth"
            except QuboApiError:
                errors["base"] = "cannot_connect"
            else:
                unique_id = tokens.user_uuid or phone
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"Qubo ({phone})",
                    data={
                        CONF_AUTH_MODE: AUTH_MODE_PHONE,
                        CONF_PHONE: phone,
                        CONF_BASE_URL: base_url,
                        CONF_SUBSCRIBER_KEY: subscriber_key or "",
                        CONF_TOKEN_TYPE: DEFAULT_TOKEN_TYPE,
                        CONF_SOURCE_DEVICE_ID: self._source_device_id,
                        CONF_USER_APP_ID: self._source_device_id,
                        CONF_ACCESS_TOKEN: tokens.access_token,
                        CONF_REFRESH_TOKEN: tokens.refresh_token,
                        CONF_USER_UUID: tokens.user_uuid,
                        CONF_MQTT_USERNAME: tokens.mqtt_username,
                        CONF_MQTT_PASSWORD: tokens.mqtt_password,
                        CONF_MQTT_HOST: DEFAULT_MQTT_HOST,
                        CONF_MQTT_PORT: DEFAULT_MQTT_PORT,
                    },
                )

        return self.async_show_form(
            step_id="otp",
            errors=errors,
            data_schema=vol.Schema({vol.Required(CONF_OTP): str}),
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> FlowResult:
        self._pending = dict(entry_data)
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}
        entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        if user_input is not None and entry is not None:
            email = user_input[CONF_EMAIL].strip()
            password = user_input[CONF_PASSWORD]
            session = aiohttp_client.async_get_clientsession(self.hass)
            client = QuboCloudClient(
                session,
                base_url=entry.data.get(CONF_BASE_URL, DEFAULT_BASE_URL),
                subscriber_key=entry.data.get(CONF_SUBSCRIBER_KEY) or None,
                token_type=entry.data.get(CONF_TOKEN_TYPE, DEFAULT_TOKEN_TYPE),
                source_device_id=entry.data.get(CONF_SOURCE_DEVICE_ID),
                user_app_id=entry.data.get(CONF_USER_APP_ID),
            )
            try:
                tokens = await client.login_with_email(email, password)
            except QuboLoginLimitError as err:
                _LOGGER.warning("Qubo reauth login limit reached: %s", err)
                errors["base"] = "login_limit_reached"
            except QuboAuthError as err:
                _LOGGER.warning("Qubo reauth login rejected: %s", err)
                errors["base"] = "invalid_auth"
            except QuboApiError:
                errors["base"] = "cannot_connect"
            else:
                self.hass.config_entries.async_update_entry(
                    entry,
                    data={
                        **entry.data,
                        CONF_EMAIL: email,
                        CONF_ACCESS_TOKEN: tokens.access_token,
                        CONF_REFRESH_TOKEN: tokens.refresh_token,
                        CONF_USER_UUID: tokens.user_uuid,
                        CONF_MQTT_USERNAME: tokens.mqtt_username,
                        CONF_MQTT_PASSWORD: tokens.mqtt_password,
                    },
                )
                await self.hass.config_entries.async_reload(entry.entry_id)
                return self.async_abort(reason="reauth_successful")

        return self.async_show_form(
            step_id="reauth_confirm",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_EMAIL,
                        default=self._pending.get(CONF_EMAIL, ""),
                    ): str,
                    vol.Required(CONF_PASSWORD): str,
                }
            ),
        )


class QuboOptionsFlow(config_entries.OptionsFlow):
    """Handle options flow for Qubo Smart Camera."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        opts = self._entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_STREAM_QUALITY,
                        default=opts.get(CONF_STREAM_QUALITY, DEFAULT_STREAM_QUALITY),
                    ): vol.In(STREAM_QUALITIES),
                    vol.Required(
                        CONF_POLL_INTERVAL,
                        default=opts.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL),
                    ): vol.All(vol.Coerce(int), vol.Range(min=15, max=600)),
                    vol.Required(
                        CONF_MOTION_HOLD_SECONDS,
                        default=opts.get(
                            CONF_MOTION_HOLD_SECONDS, DEFAULT_MOTION_HOLD_SECONDS
                        ),
                    ): vol.All(vol.Coerce(int), vol.Range(min=5, max=300)),
                    vol.Required(
                        CONF_ENABLE_MQTT,
                        default=opts.get(CONF_ENABLE_MQTT, DEFAULT_ENABLE_MQTT),
                    ): bool,
                    vol.Optional(
                        CONF_STREAM_TYPE_OVERRIDE,
                        default=opts.get(CONF_STREAM_TYPE_OVERRIDE, ""),
                    ): str,
                }
            ),
        )
