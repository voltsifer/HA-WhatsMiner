# Peak-hour mining control

HA-WhatsMiner 0.6.0 adds **Suspend mining** and **Resume mining** buttons when power
control is enabled. They send official API 3.x `set.miner.service` operations `stop`
and `start`. They do not change the boot policy, configured watt target, power
percentage or fan settings. Existing API Write and account credentials are reused.
Setup and polling do not press either button.

A button is deliberate: zero hash rate alone does not distinguish sleep from
startup, a pool outage or a hardware fault. `last_command.status: accepted` means
an API acknowledgement, not verified standby. A missing write acknowledgement is
recorded as `unknown`; it triggers GET-only refresh, never a repeated write.
Diagnostics include this record without credentials.

Mining buttons remain available when polling fails, because stopped firmware may
not return a mining summary. Pressing a button still obtains an authentication
salt from the controller before sending any command. If the controller cannot
be reached, the outcome is `not_sent`. A button's availability is not a network
connectivity indicator. This allows explicit resume even without mining telemetry.

## Set up in Home Assistant

1. Update HA-WhatsMiner to 0.6.0 through HACS and restart HA. Enable power and mining control
   in the integration options if it is not already enabled. Verify API Write and
   permissions for `set.miner.service` on the selected API account.
2. Test **Suspend mining** once. Check that real-time hash rate becomes zero,
   external measured power drops, and the firmware handles cooling correctly.
   Record standby power. Test **Resume mining** once; startup tuning can take time.
   Hardware behavior has not been validated from this development environment.
3. Check **Settings > System > General > Time zone**. For the supplied local tariff
   use **Asia/Irkutsk**. HA uses this time zone for Schedule helpers.
4. Under **Settings > Devices & services > Helpers**, create a **Schedule** named
   **WhatsMiner peak hours**. Add **07:00-09:00** and **17:00-20:00** to every day.
   Schedule on means pause; off means mining is permitted. Blocks include their
   start and exclude their end. Edit days/hours in the helper when the tariff changes;
   holidays are not inferred. An equivalent YAML schedule is in
   [examples/peak-hours-schedule.yaml](examples/peak-hours-schedule.yaml).
5. Create a **Toggle** helper named **WhatsMiner tariff control** and leave it off
   until the automation has been configured. This is the manual hold control.
6. Under **Settings > Automations & scenes > Blueprints > Import blueprint**, use:

   `https://github.com/voltsifer/HA-WhatsMiner/blob/main/blueprints/automation/peak_hours.yaml`

7. Create an automation from it. Select the Schedule helper, Toggle helper, the
   two buttons from the **same miner**, **Hash rate realtime**, and the dedicated
   external power sensor in **W**. Do not select average hash rate or a household
   total power sensor. Set the standby ceiling above measured idle consumption
   but below active mining power; **150 W is only an editable starting value**.
   Use one automation per miner. HACS does not automatically install the blueprint.
8. Enable the Toggle helper. It immediately applies the current schedule. With
   control enabled, HA startup also applies the schedule: sleep during peak,
   resume outside peak. To keep a miner manually stopped outside peak, first turn
   this helper off. Turning the helper off cancels waits; it does not resume mining.

No miner credentials, host, circuit breaker entity, or notification recipient are
entered in the blueprint. Errors appear in HA's persistent notifications.

## Verification and recovery

Each run waits up to three minutes for the schedule and buttons, then sends one
command. Stop verification requires both a fresh measured power reading at or
below the chosen standby ceiling and a fresh zero real-time hash rate. Start
verification requires fresh power above the ceiling and positive hash rate; it
does not wait for full tuned performance. Unknown, unavailable, negative, stale
or non-watt readings do not confirm success. The default verification windows
are 180 seconds for stop and 900 seconds for start, configurable in the blueprint.
Use a power sensor that reports frequently enough for the chosen window.

There is no automatic command retry or mains cutoff after failure. After a
timeout/rejection, inspect measured power, hash rate and the button's `last_command`
before taking action. Once the device is reachable and the cause is resolved,
run the automation manually to apply the **current** schedule. Network recovery
does not silently repeat an ambiguous command. A new schedule boundary or HA
startup is a new scheduled decision.

Test a short temporary peak block in the helper and inspect the automation trace:
one stop, measured drop, then one start when the block ends. Also check that
disabling the Toggle prevents commands and that an unavailable power sensor
produces a notification rather than an invented zero. Restore tariff blocks after testing.

The software stop keeps the controller powered and standby consumption is not
zero. The firmware's post-stop cooling policy is unchanged. This automation does
not fully isolate mains power or prevent the hashboards from cooling down.

## Manual control from HA scripts

Press **Suspend mining** or **Resume mining** on the miner device for a direct
command. Direct button presses do not disable tariff control: the next schedule
boundary can override them. For a manual hold, first turn off the tariff helper.
For example, the following sequence can be placed in any HA script. Replace both
entity IDs with actual IDs from your installation:

```yaml
sequence:
  - action: input_boolean.turn_off
    target:
      entity_id: input_boolean.whatsminer_tariff_control
  - action: button.press
    target:
      entity_id: button.replace_with_suspend_mining
```

Use the **Resume mining** button entity in the same sequence for manual start.
This keeps tariff control off, allowing deliberate manual operation even during
peak hours. To return to the schedule, turn the tariff helper on; the blueprint
immediately applies the current peak/off-peak state.

## Call remotely from another computer

[tools/ha_mining.py](tools/ha_mining.py) works with Python 3.10+ and the standard
library on Windows, Linux or macOS. Download this file separately: HACS installs
the integration component, not repository tools. The calling computer must be
able to reach your HA URL. The miner password stays in HA.

Create a HA long-lived access token in your profile under **Security** and make
it available as the environment variable **HA_WHATSMINER_TOKEN** on that computer.
The token is not accepted as a command-line argument or included in errors.
Use your existing trusted network/remote connection; the CLI follows no redirects.

Replace the example helper/button IDs with your actual IDs. On Windows, use
`py` instead of `python3` if appropriate. Each command is one shell line:

```shell
python3 ha_mining.py stop --ha-url http://10.3.0.2 --helper input_boolean.whatsminer_tariff_control --button button.replace_with_suspend_mining
python3 ha_mining.py start --ha-url http://10.3.0.2 --helper input_boolean.whatsminer_tariff_control --button button.replace_with_resume_mining
python3 ha_mining.py auto --ha-url http://10.3.0.2 --helper input_boolean.whatsminer_tariff_control
```

`stop` and `start` first disable the tariff helper, then press the specified
button. `auto` only enables the helper, leaving the decision to the current
schedule. A manual operation can therefore persist across tariff boundaries until
you select `auto`. If a manual command fails after the helper was disabled,
the helper remains off; it is not automatically re-enabled.

The CLI exits nonzero on invalid input, HTTP/transport failure or an invalid
response. It does not retry and does not claim that a 200 response confirms
physical sleep or mining. Verify actual power/hash and HA's command diagnostics
before repeating an unacknowledged request. To call the buttons from another
language, send authenticated JSON to `POST /api/services/button/press` with
`entity_id`; use `/api/services/input_boolean/turn_off` first for a manual hold.

## Rollback

Turn off **WhatsMiner tariff control**, disable/delete its automation, and choose
**Resume mining** explicitly if mining should continue. Remove helpers/blueprint
when no longer needed. Removing the integration does not automatically resume a
previously suspended miner. Restoring integration 0.5.5 removes the new buttons
without changing miner settings.

## References

- [Official WhatsMiner API](https://apidoc.whatsminer.com/): `set.miner.service`, `set.fan.poweroff_cool`.
- [Home Assistant Schedule](https://www.home-assistant.io/integrations/schedule/).
- [Home Assistant blueprints](https://www.home-assistant.io/docs/blueprint/).
- [HA REST API](https://developers.home-assistant.io/docs/api/rest/).
- [HA access tokens](https://developers.home-assistant.io/docs/auth_api/#long-lived-access-token).
