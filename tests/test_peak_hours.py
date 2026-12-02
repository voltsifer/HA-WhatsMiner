"""Validate the real blueprint and exercise HA automation, not a parallel scheduler."""
import asyncio
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import AsyncMock, patch

try:
    from homeassistant import loader
    from homeassistant.config_entries import ConfigEntries
    from homeassistant.helpers import area_registry, device_registry, entity_registry
    from homeassistant.auth import auth_manager_from_config
    from homeassistant.components.blueprint.models import Blueprint, BlueprintInputs
    from homeassistant.components.blueprint.schemas import BLUEPRINT_SCHEMA
    from homeassistant.core import HomeAssistant
    from homeassistant.exceptions import HomeAssistantError
    from homeassistant.helpers.template import Template
    from homeassistant.setup import async_setup_component
    from homeassistant.util.yaml import load_yaml
    HAS_HA = True
except ImportError:
    HAS_HA = False

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(HAS_HA, 'Home Assistant is not installed')
class TestPeakHours(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.hass = HomeAssistant(self.tmp.name)
        self.hass.config_entries = ConfigEntries(self.hass, {})
        loader.async_setup(self.hass)
        self.network_patch = patch('homeassistant.components.http.async_get_source_ip', new=AsyncMock(return_value='127.0.0.1'))
        self.network_patch.start()
        await area_registry.async_load(self.hass)
        await device_registry.async_load(self.hass)
        await entity_registry.async_load(self.hass)
        self.hass.auth = await auth_manager_from_config(self.hass, [{'type': 'homeassistant'}], [])
        await async_setup_component(self.hass, 'homeassistant', {})
        await async_setup_component(self.hass, 'persistent_notification', {})
        bp = Blueprint(load_yaml(str(ROOT / 'blueprints/automation/peak_hours.yaml')),
                       schema=BLUEPRINT_SCHEMA, expected_domain='automation')
        values = dict(peak_schedule='schedule.peak', control_enabled='input_boolean.tariff',
                      suspend_button='button.suspend', resume_button='button.resume',
                      power_sensor='sensor.power', hash_sensor='sensor.hash')
        inputs = BlueprintInputs(bp, {'use_blueprint': {'path': 'test.yaml', 'input': values}})
        inputs.validate()
        self.config = inputs.async_substitute()
        self.variables = dict(peak_entity='schedule.peak', enabled_entity='input_boolean.tariff',
                              stop_entity='button.suspend', start_entity='button.resume',
                              power_entity='sensor.power', hash_entity='sensor.hash', standby_watts=150,
                              issued_at=time.time() - 1, peak_now=True)
        self.hass.states.async_set('schedule.peak', 'off')
        self.hass.states.async_set('input_boolean.tariff', 'off')
        self.hass.states.async_set('button.suspend', 'unknown')
        self.hass.states.async_set('button.resume', 'unknown')
        self.readings(0, 80)

    async def asyncTearDown(self):
        await self.hass.async_stop()
        self.network_patch.stop()
        self.tmp.cleanup()

    def readings(self, hash_rate, power, unit='W'):
        self.hass.states.async_set('sensor.hash', hash_rate)
        self.hass.states.async_set('sensor.power', power, {'unit_of_measurement': unit})

    def verified(self):
        expression = next(step['variables']['verified'] for step in self.config['action']
                          if 'verified' in step.get('variables', {}))
        return Template(expression, self.hass).async_render(self.variables)

    async def test_verification_rejects_missing_stale_negative_and_wrong_units(self):
        self.assertTrue(self.verified())
        for hash_rate, power, unit in [(0, 'unavailable', 'W'), ('unknown', 80, 'W'),
                                      (0, -1, 'W'), (0, 0.08, 'kW'), (20, 80, 'W'),
                                      (0, 3000, 'W'), (0, 'nan', 'W'), ('inf', 80, 'W')]:
            self.readings(hash_rate, power, unit)
            self.assertFalse(self.verified(), (hash_rate, power, unit))
        self.readings(0, 80)
        self.variables['issued_at'] = time.time() + 60
        self.assertFalse(self.verified())
        self.variables.update(issued_at=time.time() - 1, peak_now=False)
        self.assertFalse(self.verified())
        self.readings(100, 3200)
        self.assertTrue(self.verified())

    async def install_automation(self, press, delay=1):
        for step in self.config['action']:
            if 'repeat' in step:
                step['repeat']['sequence'] = [{'delay': {'milliseconds': delay}}]
        self.hass.services.async_register('button', 'press', press)
        self.config.update(id='peak_test', alias='Peak test')
        self.assertTrue(await async_setup_component(self.hass, 'automation', {'automation': [self.config]}))
        await self.hass.async_start()
        await self.hass.async_block_till_done()

    async def test_startup_reconciles_enabled_schedule(self):
        calls = []

        async def press(call):
            calls.append(call.data['entity_id'])
            self.readings(100, 3200)

        self.hass.states.async_set('input_boolean.tariff', 'on')
        await self.install_automation(press)
        await asyncio.sleep(0.03)
        await self.hass.async_block_till_done()
        self.assertEqual(len(calls), 1)
        self.assertIn('button.resume', calls[0])

    async def test_boundaries_resume_hold_and_unknown_ack_no_write_retry(self):
        calls = []

        async def press(call):
            target = call.data['entity_id']
            target = target[0] if isinstance(target, list) else target
            calls.append(target)
            self.readings(0 if target == 'button.suspend' else 100,
                          80 if target == 'button.suspend' else 3200)
            if target == 'button.suspend':
                raise HomeAssistantError('Simulated missing acknowledgement after command application')

        await self.install_automation(press)
        self.hass.states.async_set('schedule.peak', 'on')
        await self.hass.async_block_till_done()
        self.assertEqual(calls, [])  # Disabled helper: no writes.
        self.hass.states.async_set('input_boolean.tariff', 'on')
        await self.hass.async_block_till_done()
        await asyncio.sleep(0.03)
        await self.hass.async_block_till_done()
        self.assertEqual(calls, ['button.suspend'])
        self.assertEqual(self.hass.states.get('automation.peak_test').attributes['current'], 0)
        self.hass.states.async_set('schedule.peak', 'off')
        await self.hass.async_block_till_done()
        await asyncio.sleep(0.03)
        await self.hass.async_block_till_done()
        self.assertEqual(calls, ['button.suspend', 'button.resume'])
        self.hass.states.async_set('input_boolean.tariff', 'off')
        self.hass.states.async_set('schedule.peak', 'on')
        await self.hass.async_block_till_done()
        self.assertEqual(len(calls), 2)

    async def test_hold_cancels_active_verification(self):
        calls = []

        async def press(call):
            calls.append(call.data)

        await self.install_automation(press, delay=60000)
        self.hass.states.async_set('input_boolean.tariff', 'on')
        await asyncio.sleep(0.01)
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.hass.states.get('automation.peak_test').attributes['current'], 1)
        self.hass.states.async_set('input_boolean.tariff', 'off')
        await self.hass.async_block_till_done()
        self.assertEqual(self.hass.states.get('automation.peak_test').attributes['current'], 0)
        self.assertEqual(len(calls), 1)

    async def test_unverified_state_notifies_without_retry_or_mains_control(self):
        calls, notices = [], []

        async def press(call):
            calls.append(call.data)

        async def notify(call):
            notices.append(call.data)

        self.config['variables']['start_seconds'] = 0  # Fast deadline for this failure test.
        self.hass.services.async_register('persistent_notification', 'create', notify)
        await self.install_automation(press)
        self.hass.states.async_set('input_boolean.tariff', 'on')
        await self.hass.async_block_till_done()
        await asyncio.sleep(0.03)
        await self.hass.async_block_till_done()
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(notices), 1)
        self.assertIn('did not confirm', notices[0]['message'])
        self.assertEqual(self.hass.states.get('automation.peak_test').attributes['current'], 0)
