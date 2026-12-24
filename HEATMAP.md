# Chip heatmap card

The heatmap is a dashboard card; it does not automatically create a dashboard or appear as a full map on the miner device page. The card requires individual chip readings from the web adapter. API board minimum/average/maximum statistics are insufficient to reconstruct individual temperatures.

## Add the card

Starting in 0.7.1, the integration serves the card locally and registers it once per Home Assistant startup using the frontend module API. It does not write to dashboard storage or require an entry in Resources. Restart Home Assistant and refresh your browser. Existing manual resource entries can be removed after upgrading, especially old URLs with version query strings.

In **Edit dashboard → Add card → Manual**, use:

```yaml
type: custom:ha-whatsminer-heatmap-card
```

With multiple miners, the selector shows the configured host, the number of maps with chip data and the peak reported temperature. Select a host to render only its boards. All boards are shown initially. The count covers discovered maps, not an expected number of slots. A host is metadata on each map sensor (`miner_host`), not a new network connection. Hostnames/IPs are visible to users and exporters with access to those sensors. Discovery uses exact case-insensitive host matching, without DNS lookup.

For a fixed miner, use its configured hostname or IP (replace the example):

```yaml
type: custom:ha-whatsminer-heatmap-card
host: "192.0.2.10"
layout: m60vk2a
```

Each discovered miner gets its own column in the all-boards view, including when you specify multiple entities carrying miner_host. Older maps without host metadata stay together. Scroll sideways to reach additional miners or select one in the header. Labels and numeric values are visible by default. On narrow cards, scroll within a board to read all values. **Fit board** switches to a color-only M60VK2A overview. **Show labels** restores the readings. Tap a cell for its full telemetry. The layout is an unverified reconstruction.

### Find the lowest and highest readings

Each board marks its own minimum in cyan (lower left) and maximum in orange (upper right) for the selected metric. Tap **min** or **max** to select the chip and bring it into view. Repeated taps cycle through equal readings. Rankings use the original values before display rounding. Missing samples are excluded. Single readings and uniform boards show a summary without highlighting the entire board. In temperature deviation mode the same chips remain the lowest and highest.

### Metric selector

The selector changes chip readings, colors, board statistics and the legend together. The small miner buttons always show peak temperature. Use an optional `metric` setting for the initial selection:

```yaml
type: custom:ha-whatsminer-heatmap-card
layout: m60vk2a
metric: errors
```

Supported keys are `temperature` (default), `frequency_raw`, `voltage_raw`, `nonce`, `errors`, `crc_errors`, `x`, `x_secondary`, `repeat`, `pct`, and `pct_secondary`. Availability depends on firmware. Missing readings use a striped cell and a dash. Zero is a valid sample. The temperature delta toggle changes colors relative to each board's median while retaining the temperature labels. Other metrics use one observed min/max range across the visible boards, recomputed on selection changes. Identical values use a single color. Colors indicate relative magnitude, not severity. Raw frequency and voltage have no assumed conversion.

Optional settings for automatic discovery:

```yaml
type: custom:ha-whatsminer-heatmap-card
title: WhatsMiner chip temperatures
auto_discover: true
columns: 14
min_temperature: 70
max_temperature: 110
```

Automatic discovery finds enabled Board N web chip map sensors by their source/slot/chips attributes, including renamed entities. It discovers all available miners, not just the first miner or three fixed boards. Board friendly names identify the sources. A new board appears on the next HA state update; known sources that become unavailable display a data error rather than stale temperatures. No entities or settings are changed by discovery. `columns` controls the logical grid width, not physical board geometry. A board with 172 readings produces 172 chip cells, including cells whose readings are missing. The 70–110°C values define only the color scale, not recommended operating limits. The card picker also provides an automatic-discovery starter configuration without placeholder entity IDs.


## Explicit selection (optional)

If several miners are configured and a card should show only selected boards, omit `auto_discover` and specify the actual board map entity IDs:

```yaml
type: custom:ha-whatsminer-heatmap-card
entities:
  - sensor.replace_with_actual_board_map
columns: 14
```

This explicit example requires replacing its placeholder. Find the actual IDs under **Developer tools → States** or on the miner device page. A non-existent entity is reported as **entity does not exist**, with instructions to use real IDs or automatic discovery. Do not combine `auto_discover: true` with `entity` or `entities`. When neither is specified, discovery is enabled by default.

## Display

- Chip label and selected reading. The M60VK2A preset shows only `U1…U172` on its cells; other layouts show source IDs.
- Board minimum, average, maximum and available reading count.
- Selected chip details, including deviation from its board median and available frequency/voltage raw values, nonce/error/CRC/repeat snapshots, and both x/pct values. Hover or select a chip to inspect them; the color scale still represents temperature.
- A switch between absolute temperature and median deviation. The deviation scale is fixed at −15 to +15°C.
- Gray hatching for missing measurements.
- Last successful update time. A source error replaces the old map with an unavailable message.

Raw voltage and frequency units/scales and x/pct meanings are unverified. Counters are snapshots; the card does not calculate error rates. Other telemetry remains selectable when chip temperature is missing.

The card does not infer missing temperatures from neighbors. A statistical temperature deviation alone does not prove a hardware fault.

All card labels and error messages are English. Existing Home Assistant entity IDs and customized names remain under HA's entity registry control.

## Exclude chip data from InfluxDB

HeatMap uses live Home Assistant states, so chip entities can remain enabled while their export to InfluxDB is excluded. Merge these filters into your existing `influxdb:` section in `configuration.yaml`; do not add a second section or replace your connection settings:

```yaml
influxdb:
  exclude:
    entity_globs:
      - sensor.*_chip_*_web_temperature
      - sensor.*_web_chip_map
```

These patterns target the default individual chip and board-map entity IDs. Check the actual IDs under **Developer tools → States**. For renamed entities that no longer match, add their actual IDs to `exclude.entities`.

Existing `include.entities` entries and matching `include.entity_globs` take priority over these exclusion globs. Remove or narrow conflicting include rules. The integration's Recorder `_unrecorded_attributes` setting is separate and does not act as an InfluxDB entity filter.

Validate the Home Assistant configuration, then restart Home Assistant to apply the YAML changes. Verify that HeatMap still updates and that no new points arrive for the excluded entities. Previously stored InfluxDB data is unaffected. See the official [InfluxDB configuration and filter documentation](https://www.home-assistant.io/integrations/influxdb/).

## Physical layout

Without verified geometry, the card explicitly labels its arrangement as a **logical grid**. Response order does not establish a chip's physical location.

### M60VK2A preset

Version 0.5.3 adds an optional, photo-based reconstruction for an **M60VK2A board with 172 chips**. Select it explicitly:

```yaml
type: custom:ha-whatsminer-heatmap-card
title: M60VK2A chip temperatures
auto_discover: true
layout: m60vk2a
compact: true
min_temperature: 60
max_temperature: 100
```

A ready-to-copy card configuration is also available in [examples/m60vk2a-heatmap.yaml](examples/m60vk2a-heatmap.yaml). The preset supplies its own 22-column arrangement; `columns` is not needed for it. It creates no additional entities and uses the existing web board maps.

The orientation follows the supplied board photographs: **power contacts on the left, signal connector on the right**. There are eight chip rows, with an upper block of 84 positions and a lower block of 88 positions, separated by a central gap. Visible PCB labels support the alternating direction of the four-chip columns. Partly covered positions and endpoints are reconstructed from that pattern; horizontal alignment and spacing are schematic rather than a measurement of the PCB.

**The mapping from WEB IDs `C0…C171` to PCB labels `U1…U172` is unverified.** The preset currently assumes `Cn → U(n+1)`. It keeps a visible warning, and any PCB labels it shows are assumed labels. The temperature and other telemetry still come from the source `C…` records; the assumption affects their placement. Verify this correspondence before using a cell to locate a physical chip.

Since version 0.5.4, M60VK2A cells show only the `U…` label and selected reading, without a second `C…` label. Hover or select a chip to see its original WEB `C…` ID, assumed PCB label and available telemetry. Removing the duplicate cell label does not verify the numbering correspondence or change the source data.

This is not a manufacturer schematic or an automatically detected board profile. No supplied photographs or board serial numbers are distributed with the preset. Selecting `layout: m60vk2a` applies it to all board maps in that card. If automatic discovery would include miners with different board models, use explicit entity selection instead.

An unknown `layout` value is rejected. Do not combine the named `layout` option with the manual `layouts` option below.

### Compact display and full-width view

Version 0.5.4 enables `compact: true` by default for `layout: m60vk2a`. The 22 columns resize to the card width, while smaller cells and reduced spacing keep three boards stacked vertically. Shared explanatory text is kept outside the individual board grids. Use `compact: false` if larger cells are preferred.

For three boards on a desktop monitor, give the card the full dashboard width. Home Assistant's [Panel view](https://www.home-assistant.io/dashboards/panel/) renders exactly one card at full width. A narrow masonry or sidebar column remains narrow regardless of the card's compact setting.

The following is a complete **view** configuration. Use it for the dedicated WhatsMiner dashboard view, not in the card-only editor or `configuration.yaml`. If editing the whole dashboard YAML, this object belongs as one entry under its existing `views:` list; preserve other views.

```yaml
title: WhatsMiner
path: whatsminer
type: panel
cards:
  - type: custom:ha-whatsminer-heatmap-card
    title: M60VK2A chip temperatures
    auto_discover: true
    layout: m60vk2a
    compact: true
    min_temperature: 60
    max_temperature: 100
```

The same view is available in [examples/m60vk2a-panel.yaml](examples/m60vk2a-panel.yaml). A full-width view at normal browser zoom is the intended setup for a 1080p desktop display with three boards. Available height, browser zoom, custom themes and additional discovered boards affect whether the entire card fits without vertical scrolling. On phones, scrolling may still be necessary and the 22-column physical arrangement has smaller cells. Use explicit `entities` instead of automatic discovery if other miners would add extra boards.

Chip temperatures and other chip metrics are hourly snapshots by default from version 0.5.4. The per-board **Chip data** timestamp shows the last successful WEB read and stays unchanged between reads. API telemetry continues at its configured frequency. Adjust **Chip data polling interval (seconds)** in the integration WEB options if needed.

From 0.7.4 the integration automatically appends the installed manifest version to the module URL, e.g. `/ha-whatsminer/ha-whatsminer-heatmap-card.js?v=0.7.4`. Remove legacy manual HeatMap resources, restart Home Assistant after upgrading and reopen the dashboard. A loaded page cannot replace an already registered custom element. The browser console expression `customElements.get("ha-whatsminer-heatmap-card")?.cardVersion` reports the active card version from 0.7.4 onward. An undefined result means the card is absent or older.

### Manual layout

After checking the labels against a photo or documentation for the actual hashboard, provide a layout indexed by slot. This is a syntax example, not a model-specific board diagram:

```yaml
layouts:
  "0":
    - [C0, C1, C2]
    - [C5, C4, C3]
```

Use the actual IDs returned by your source. LuCI logs commonly use `C0` and subsequent zero-based IDs. A normalized JSON source can use other explicit IDs; the integration preserves them.

`null` entries leave empty physical positions. Chips omitted from a configured layout remain visible in a separate section. A layout position whose chip is absent from the response shows a missing reading. If all source chips include explicit `row` and `column` fields, the card can use them, while still asking you to verify the mapping against the board.

Manual `layouts` continue to use the supplied source IDs without applying the preset's assumed PCB numbering. Each slot can have its own matrix. When several miners share the same slot numbers, restrict the card to the intended entities so a slot's matrix is not applied to unrelated boards.

`examples/heatmap-demo.html` demonstrates one logical board with 172 chips and synthetic data, without miner requests. Serve the project with `python -m http.server 8000` to open it locally.

## Troubleshooting

- **Custom element does not exist**: check that HA-WhatsMiner loaded successfully, restart HA and hard-refresh the browser.
- **Entity does not exist**: the configuration points to an unknown ID, often an unchanged example. Remove `entity`/`entities` and use `auto_discover: true`, or select actual board map entities.
- **No web chip maps found**: no suitable source is visible yet. Enable web chip data and the board map sensors, then check Web chip data status.
- **No fresh chip data**: check that the selected entity is a Board N web chip map sensor, is enabled and available, and exposes a non-empty `chips` attribute. Check Web chip data status for a source/login/certificate failure.
- **No separate voltage/error entities**: optional chip metrics are attributes of each chip, not additional sensor entities. Select or hover a chip to inspect them. The map color scale remains temperature-only.
- **Unknown layout**: use the supported `layout: m60vk2a` value with card version 0.5.3 or later, then reload the browser after updating. Remove `layout` to return to the logical grid, or use a manual `layouts` matrix instead.
- **Both layout options specified**: keep either the named `layout` preset or manual `layouts`, not both.
- **M60VK2A mapping warning**: this is intentional. The preset's `Cn → U(n+1)` correspondence has not been verified; selecting the preset does not establish that correspondence or turn it into a manufacturer drawing.
- **Only part of a board is visible or the card occupies a narrow column**: use the full-width Panel view above with card version 0.5.4 or later and `compact: true`. Compact cells cannot change the surrounding dashboard view layout. Reload the browser after updating.

## Historical snapshots in Grafana

The Home Assistant card displays live HA states. For archived M60VK2A maps with a date/time selector and multiple metrics, use the separate [Grafana dashboard](GRAFANA.md). Its export settings keep individual chip series excluded while allowing complete board snapshots into InfluxDB. The broad board-map exclusion above stops that archive and must be removed when enabling the Grafana snapshot export.
