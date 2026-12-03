# Daily schedule in device settings

HA-WhatsMiner 0.7.0 includes a daily schedule in its own configuration.
No Schedule helper, blueprint, external automation or YAML is required.

## Configure once

1. Update HA-WhatsMiner through HACS and restart Home Assistant.
2. Open **Settings > Devices & services > HA-WhatsMiner > Configure** for the miner.
   Keep **Enable power and mining control** enabled and select **Submit**.
3. On **Power, mining and schedule**, keep the existing API credentials and limits.
   Set the four time fields and enable **Enable daily schedule**:

   | Field | Default |
   | --- | --- |
   | Pause 1 start | 07:00:00 |
   | Pause 1 end | 09:00:00 |
   | Pause 2 start | 17:00:00 |
   | Pause 2 end | 20:00:00 |

4. Submit the form. If WEB chip data is enabled, submit that form too: options
   are saved after the final step. Enabling the schedule applies the current
   time window immediately after saving.

The schedule is **off by default**, including existing installations. It runs
**every day** in the **Home Assistant local time zone**. For the supplied tariff,
check **Settings > System > General > Time zone = Asia/Irkutsk**. Holidays are
not inferred. Pause starts are inclusive and ends exclusive. Overnight windows
are supported; overlapping pauses act as a single union. Start and end must differ.

Inside either pause the integration sends `set.miner.service: stop`; outside both
it sends `start`. Only mining service commands are used: configured watt targets,
power percentage, fan settings, miner clock, boot policy and mains power are not changed.

**Disable old time automations/blueprint automations before enabling this schedule**
so their button presses do not compete with the integrated controller.

## Three device controls

| Control | Effect |
| --- | --- |
| Suspend mining | Disable the integrated schedule persistently, then send stop |
| Resume mining | Disable the integrated schedule persistently, then send start |
| Automatic schedule | On applies the current schedule; off cancels future schedule actions without sending a mining command |

A manual start or stop remains in manual mode across schedule boundaries and HA
restarts. Use **Automatic schedule** to return to automatic control. Turning this
switch off does not itself stop or resume mining. It cannot undo a command already
sent to the miner. The options checkbox and device switch share the same saved setting.

The same buttons/switch work from dashboards, HA scripts and HA REST calls.
For a manual stop, the complete HA script action sequence is:

```yaml
sequence:
  - action: button.press
    target:
      entity_id: button.replace_with_suspend_mining
```

Use the actual Resume mining entity for manual start. Return to automatic control:

```yaml
sequence:
  - action: switch.turn_on
    target:
      entity_id: switch.replace_with_automatic_schedule
```

Replace example entity IDs with those from the miner device. Buttons remain
callable when mining telemetry is missing; each command still obtains an API
authentication salt from the controller. A button's availability is not proof
of network connectivity or an actual mining state.

## Startup, failures and verification

If enabled, the schedule applies the **current** window after HA startup and
integration reload, including when HA was off during a scheduled boundary. Saved
control-enabled integrations can load without an initial mining summary, allowing
a scheduled or explicit manual wake while stopped telemetry is absent. Read-only
entries still require their initial telemetry refresh.

HA timers drive the four local boundaries, independently of API and hourly chip
polling. Shared command serialization and generation checks prevent obsolete
queued actions from running after a manual hold, reconfiguration or unload.

An accepted API reply is not physical-state confirmation. Check measured power,
real-time hash rate and firmware cooling behavior on the actual device when
commissioning. The user has confirmed live suspend; unattended wake and repeated
cycles still require device-side checking. Standby consumption is not zero.

A failed or ambiguous command produces a persistent HA notification and a
`last_command` diagnostic record. There is **no automatic write retry**, no mains
cutoff and no re-assertion on every telemetry poll. The next actual schedule state
change, HA startup/reload, or explicitly re-enabling Automatic schedule is a new
decision. After a failure, inspect actual state before manually trying again.
Diagnostic status `accepted` means acknowledgement, never verified sleep/mining.

## Remote script

Download [tools/ha_mining.py](tools/ha_mining.py) onto the calling computer.
It needs Python 3.10+ and no extra packages; HACS does not install repository tools.
Create a HA long-lived access token under your HA profile's **Security** section
and set **HA_WHATSMINER_TOKEN** in that computer's environment. The miner password
stays in HA. The token is not accepted as a command-line argument or included in errors.

Use actual device entity IDs and a reachable HA URL. On Windows, `py` can replace
`python3`. Each command below is a single shell line:

```shell
python3 ha_mining.py stop --ha-url http://10.3.0.2 --schedule-switch switch.replace_with_automatic_schedule --button button.replace_with_suspend_mining
python3 ha_mining.py start --ha-url http://10.3.0.2 --schedule-switch switch.replace_with_automatic_schedule --button button.replace_with_resume_mining
python3 ha_mining.py auto --ha-url http://10.3.0.2 --schedule-switch switch.replace_with_automatic_schedule
```

Manual CLI commands first disable the schedule switch, then press the selected
button. `auto` enables it. A failure leaves automatic control off rather than
unexpectedly resuming. The script does not retry, follow redirects, or claim
physical success from an HTTP acknowledgement. HA scripts can call the standard
`button.press` and `switch.turn_on` actions; other languages can POST their JSON
`entity_id` to `/api/services/button/press` and `/api/services/switch/turn_on`.

The old `--helper input_boolean...` CLI mode and 0.6.0 blueprint files remain
available for compatibility with existing external automations. They are not
needed for this integrated schedule. Do not run both controllers for the same miner.

## Disable or roll back

Turn **Automatic schedule** off. Use Suspend/Resume mining explicitly to choose
the desired manual state. Removing the integration does not automatically resume
a miner. Returning to 0.6.0 removes the integrated scheduler and switch; existing
mining buttons remain usable and API power settings are not automatically changed.

## References

- [Official WhatsMiner API](https://apidoc.whatsminer.com/).
- [HA REST API](https://developers.home-assistant.io/docs/api/rest/).
- [HA access tokens](https://developers.home-assistant.io/docs/auth_api/#long-lived-access-token).
