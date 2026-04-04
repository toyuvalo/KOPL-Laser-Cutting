# KOPL Laser Cutting

CNC laser engraving workflow for the Genmitsu CNC Pro 3018 with a 5W 455nm laser module on macOS.

## Hardware Setup

- **CNC Machine:** Genmitsu CNC Pro 3018
- **Laser Module:** 5W 455nm diode laser
- **Controller Firmware:** GRBL 1.1f (2017-08-01)
- **USB Chip:** Shows as `/dev/tty.usbserial-210` on macOS (no driver install needed)
- **Connection:** USB serial at 115200 baud

## Software

- **CNCjs** (v1.11.0+) — open-source GRBL controller, runs at `http://127.0.0.1:8000`
  - Install: `npm install -g cncjs` then run `cncjs`
  - Or download the native arm64 DMG from [GitHub releases](https://github.com/cncjs/cncjs/releases)
- **macOS Compatibility:** Candle/GRBLControl no longer works on macOS Catalina+. CNCjs is the best open-source alternative with native Apple Silicon support.

## GRBL Configuration

Key settings for laser operation:

| Setting | Value | Description |
|---------|-------|-------------|
| `$32=1` | Laser mode | Enables laser mode (required) |
| `$30=1000` | Max spindle speed | S value range is 0-1000 |

**Important:** Use `M4` (dynamic laser mode) instead of `M3` so the laser automatically turns off during `G0` rapid/repositioning moves. Additionally, always set `S0` on `G0` lines as a safety measure — some GRBL 1.1f builds don't fully zero the laser on rapids even in M4 mode.

## G-code Reference

### Basic Commands

| Command | Description |
|---------|-------------|
| `M4 S<power>` | Laser on, dynamic mode (off during G0 moves) |
| `M3 S<power>` | Laser on, constant mode (stays on during G0 — avoid) |
| `M5` | Laser off |
| `G0 X_ Y_` | Rapid move (no cutting) |
| `G1 X_ Y_ F_` | Linear cut move at feed rate |
| `G21` | Set units to millimeters |
| `G90` | Absolute positioning |
| `G91` | Relative positioning |
| `$$` | Print all GRBL settings |
| `$I` | Print firmware version |

### Power Scale (S value)

S value is 0-1000 where 1000 = 100% power. On particle board with the 5W laser:

| Use Case | S Value | Feed Rate | Notes |
|----------|---------|-----------|-------|
| Large text outline | S250 (25%) | F400 | Bold, clean edges |
| Large text cross-hatch fill | S180 (18%) | F500 | Lighter than outline for depth effect |
| Medium text outline | S180 (18%) | F600 | |
| Medium text horizontal fill | S150 (15%) | F700 | |
| Small text outline only | S100 (10%) | F1104 | No fill — too fine for hatch patterns |

### Safety

- **Always wear 455nm laser safety goggles** (OD5+ at 450nm)
- Never stare at the dot or reflections
- Keep emergency stop / power cable accessible
- It is safe to have USB and 24V power connected simultaneously

## SVG to G-code Workflow

The original logo was exported from SVG to G-code using an external converter, but it had issues:

1. **Wrong units:** File declared `G21` (mm) but coordinates were in inches (0.265 x 0.055 range)
2. **Duplicated segments:** Every path was written twice, breaking even-odd fill rules
3. **No laser commands:** Missing M3/M4/M5, no S values, no G0 vs G1 distinction for laser on/off

### Scaling

To scale the G-code to a target size (e.g., 20mm tall):

```
scale_factor = target_height_mm / original_height
```

All X and Y coordinates are multiplied by this factor, and offset so the design starts at (0,0).

### Fill Patterns

Letter fills are generated using scanline intersection with even-odd rule:

- **Cross-hatch (large text):** Two passes at +45 and -45 degrees, 0.6mm line spacing
- **Horizontal hatch (medium text):** Single pass at 0 degrees, 0.5mm line spacing
- **No fill (small text):** Outline only to prevent burn-out

**Hole handling:** Inner contours (letter counters like the holes in B, O, A, e, etc.) must be included in the scanline intersection. The even-odd rule naturally skips these areas — each scanline crossing toggles between "inside" and "outside."

### Deduplication

If your SVG converter outputs duplicate paths, they must be deduplicated before fill generation. Duplicate outer contours cause even-odd fill to invert (holes get filled, solids get skipped).

## File Versions

| File | Description |
|------|-------------|
| `file.gcode` | Original SVG export (broken units, no laser commands) |
| `logo_scaled_v2.gcode` | First scaled version, S150/F600 uniform |
| `logo_scaled_v3.gcode` | Variable power by text size |
| `logo_scaled_v4.gcode` | Switched M3 to M4 (dynamic laser mode) |
| `logo_scaled_v5.gcode` | Reduced small text power (S80/F1200) |
| `logo_scaled_v6.gcode` | Added cross-hatch fill for large/medium text |
| `logo_scaled_v7.gcode` | Removed border rectangle |
| `logo_scaled_v8.gcode` | Added S0 on all G0 moves |
| `logo_scaled_v9.gcode` | Even-odd fill to respect letter holes (broken by duplicates) |
| `logo_scaled_v10.gcode` | Deduplicated segments, proper hole detection, working fills |
| `logo_scaled_v11.gcode` | Final: S100/F1104 small, S150 medium fill, S250 large |
