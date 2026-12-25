# Christmas Bouquet

A spinning 3D ASCII Christmas gift that opens into a flower bouquet when you click it, with falling snow, warm fairy lights, and `"Merry Christmas, My Love"`. Includes a zero-dependency Python terminal script and a standalone HTML page you can open or send as a single file.

## Preview

| Wrapped gift (web) | Opened bouquet (web) |
| --- | --- |
| ![Wrapped 3D crimson-and-gold present in the browser](images/web-gift.png) | ![Bloomed Christmas bouquet with snow and fairy lights in the browser](images/web-bouquet.png) |

Terminal version (`python3 christmas_bouquet.py`):

![Terminal rendering of the opened Christmas bouquet](images/terminal-bouquet.png)

## Files

- `christmas_bouquet.py`: Python 3.8+ terminal renderer using only the standard library. Auto-detects 24-bit truecolor and falls back to 256-color ANSI. Supports native left-clicking on Windows PowerShell/Windows Terminal and SGR mouse tracking on macOS/Linux.
- `christmas_bouquet.html`: Standalone browser version with a HiDPI canvas, tumbling 6-point snow crystals, drag-to-orbit, mobile sizing, and a Customize dialog.

## What is inside

- Starts as a 3D crimson-and-gold wrapped present with an overhanging lid, cross ribbons, and a 4-loop gold bow.
- Clicking the gift (or pressing `Enter` / `Space`) pops the lid off, bursts confetti and hearts outward, and raises the bouquet into bloom.
- Bouquet includes 3 scarlet poinsettias, 3 velvet ruby roses, 4 ivory winter roses, 3 blush roses, 3 white/blush hellebores with golden centers, 3 tulips, 3 frosted pine cones, 4 holly berry clusters, evergreen fir boughs, frosted eucalyptus, and 3 cinnamon sticks.
- Wrapped in ivory-cream and forest-emerald pleated paper with gold-foil trim, printed hearts and stars, a ruby-crimson bow with gold knot, swaying tails, curling streamers, and a swinging heart tag.
- 3 parallax snow layers drift diagonally with gentle wind sway alongside pulsing fairy lights, rim baby's breath, fireflies, and sparse drifting hearts.

## Run in the terminal

```bash
python christmas_bouquet.py
```

Make your terminal window large or zoom out (`Ctrl` + `-`) for sharper detail. If hearts render as `?` on Windows, run `chcp 65001` first or open Windows Terminal.

### Controls

| Key | Action |
| --- | --- |
| `click` / `Enter` | Open the present |
| `g` | Wrap the bouquet back into a present |
| `space` | Open the present, or pause/resume spin |
| `+` / `-` | Spin faster or slower |
| `r` | Reverse spin direction |
| `n` | Skip to the next note |
| `s` | Cycle snow (`normal`, `heavy`, `gentle`, `off`) |
| `q` | Quit |

### Customize with environment variables

PowerShell:

```powershell
$env:BOUQUET_TO="Her Name"
$env:BOUQUET_FROM="Your Name"
$env:BOUQUET_MESSAGE="Merry Christmas, my love."
python christmas_bouquet.py
```

macOS / Linux:

```bash
BOUQUET_TO="Her Name" BOUQUET_FROM="Your Name" python3 christmas_bouquet.py
```

Supported variables:

- `BOUQUET_TITLE` (default `"Merry Christmas, My Love"`)
- `BOUQUET_TO` (adds `"for <name>"` below the title)
- `BOUQUET_FROM` (updates the bottom signature line)
- `BOUQUET_SIGNATURE` (overrides the full bottom line)
- `BOUQUET_MESSAGE` (replaces the rotating note list with one message)
- `BOUQUET_GIFT` (`0` skips the wrapped present and starts open)
- `BOUQUET_INTRO` (`0` skips the bloom animation)
- `BOUQUET_SNOW` (`normal`, `heavy`, `gentle`, `off`)
- `BOUQUET_FPS` (default `24`)
- `BOUQUET_SPIN` (default `0.48`)
- `BOUQUET_TILT` (default `0.30`)
- `BOUQUET_CAMERA_DISTANCE` (default `4.1`)
- `BOUQUET_COLOR` (`auto`, `truecolor`, `256`)
- `BOUQUET_ASCII_ONLY` (`1` replaces Unicode symbols with plain ASCII)

Single-frame snapshot helper:

```bash
python christmas_bouquet.py --snapshot 6.5 --size 112x40 --stage open
python christmas_bouquet.py --snapshot 2.0 --size 104x38 --stage gift
```

## Open or share the web version

Open `christmas_bouquet.html` in any browser, or send the single HTML file. Click the present (or `Open Gift`) to reveal the bouquet, drag to rotate and tilt, and click `Wrap` to replay. Click `Customize` to edit the header, names, and rotating notes, or pass query parameters when hosted:

```text
christmas_bouquet.html?title=Merry+Christmas,+My+Love&to=Sam&from=Alex&msg=First+note|Second+note
```

Add `&open=1` to skip the wrapped present on load.

## Credits

Original terminal 3D bouquet concept by Red Ivan Clay (`snappytappyy/probable-waffle`).
