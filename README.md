# generator-remote-pi

Start and stop a remote-start generator from a Raspberry Pi, with no wire to
the generator. A small CC1101 radio board on the Pi sends the same radio code
as the generator's own key fob.

Tested on one machine: a **GENMAX GM10500iETC** with the fob marked FCC ID
`2BEHZCDT458-2`, a Raspberry Pi 5, and a 433 MHz CC1101 board with an SMA
antenna.

## Will it work on my generator?

Only the GENMAX above has been tried. It should work on any generator whose
fob sends a **fixed code** on 433.92 MHz, which is common on portable
generators with a simple two button remote. It will not work as it is when:

- **The fob uses a rolling code** (the code changes on every press, like a
  car key). Replaying an old press does nothing. `decode.py` shows this: the
  same button gives a different code each time, or no repeated code at all.
- **The fob is on another frequency.** 315 MHz is common in North America.
  The frequency is three numbers in `cc1101.py`, and a 433 MHz board's
  antenna circuit is tuned for 433, so a 315 MHz fob wants a 315 MHz board.
- **The generator has no radio fob.** Some are started by a wired remote
  panel, a phone app over Bluetooth, or a two wire start contact. This is
  not for those.
- **The timing is different.** `send.py` uses the timing measured on our fob
  (the table below). `decode.py` prints your fob's short, long and gap times;
  if they are far from ours, the bit rate in `send.py` needs changing.

To find out what your fob does before buying anything, search its FCC ID (on
the back of the fob) at fccid.io: the filing gives the frequency. If you try
this on another make, an issue saying what worked is welcome.

**This starts an engine.** Read "Before you use it" below first.

## What the GENMAX fob sends

| | |
|---|---|
| Frequency | 433.92 MHz |
| Modulation | OOK (on / off keying) |
| Coding | EV1527 style fixed code, 24 bits: a 20 bit ID and 4 button bits |
| Timing | one unit is about 313 microseconds. A 0 bit is 1 unit on, 3 off. A 1 bit is 3 on, 1 off. Each frame starts with 1 unit on and 31 off |
| Frame | 128 units, about 40 ms, repeated for as long as the button is held |
| Buttons | on our fob the last hex digit was `8` for ON and `2` for OFF |

The generator wants the button held for about three seconds, so `send.py`
repeats the frame for three seconds by default. A few quick taps in a row can
also start it.

The code is fixed: it never changes and it is not encrypted. That is why this
works, and it is also why **your code must stay private** (see below).

## Parts

- A Raspberry Pi with the 40 pin header (a Pi 5 was used; any model with SPI should do)
- A CC1101 board for 433 MHz with its antenna (about $10; the common 8 pin kind)
- Eight jumper wires

The board runs on **3.3 V only**. 5 V will kill it.

## Wiring

Most 8 pin CC1101 boards use this pinout. Pin 1 is the square solder pad.
Check your board's listing: some are laid out differently.

| Board pin | Signal | Pi header pin | Pi name |
|---|---|---|---|
| 1 | GND | 20 | Ground |
| 2 | VCC | 17 | 3.3 V |
| 3 | GDO0 | 22 | GPIO25 |
| 4 | CSN | 24 | GPIO8 (SPI0 CE0) |
| 5 | SCK | 23 | GPIO11 (SPI0 SCLK) |
| 6 | MOSI | 19 | GPIO10 (SPI0 MOSI) |
| 7 | MISO | 21 | GPIO9 (SPI0 MISO) |
| 8 | GDO2 | 18 | GPIO24 |

All eight land on Pi pins 17 to 24, one block of the header. GDO0 and GDO2 are
not used by this code; they are wired so other software can use them.

Turn SPI on (`sudo raspi-config`, Interface Options, SPI) so `/dev/spidev0.0`
exists, and make sure your user is in the `spi` group.

## Use

Nothing to install. It is plain Python 3 with no packages: the SPI calls are
made straight to the kernel, so it runs on a Pi with no compiler and no pip.

**1. Check the board answers.**

```bash
python3 -c "from cc1101 import CC1101; c = CC1101(); c.reset(); print('CC1101 found')"
```

**2. Read your fob.** Start listening, then tap the ON button two or three
times within the ten seconds. This only receives.

```bash
python3 listen.py 10 on.bin
```

```bash
python3 decode.py on.bin
```

`decode.py` prints the code it saw most, like `code A1B2C8  id A1B2C  button
bits 1000  seen 9 times`. Do the same for OFF into `off.bin`. The two codes
should share the same ID and differ only in the last digit.

Each tap sends several frames. The first frame of a tap decodes cleanly; the
receiver sometimes garbles the first bits of the repeats, so trust the code
that shows up most and that matches between taps.

**3. Save the two codes** in a file named `fob.json` next to the scripts (see
`fob.example.json`). `fob.json` is in `.gitignore`.

```json
{"on": "A1B2C8", "off": "A1B2C2"}
```

**4. Send.** This transmits, and `on` cranks the engine.

```bash
python3 send.py on
```

```bash
python3 send.py off
```

A number after the word is how many seconds to hold the button (default 3).

## Knowing whether it started

The radio is one way: the generator never answers. To know the engine is
running you need a reading from somewhere else. What worked here was the AC
volts on the inverter's generator input, read from the inverter's own gateway:

- 0 V with the generator off
- about 248 V and 60 Hz within about 8 seconds of the start of the ON send
- the inverter accepted the generator about 50 seconds after ON and was at
  full charge power at about 60 seconds
- back to 0 V about 6 seconds after OFF

So volts tell you "running" long before any power flows. Anything that reads
the generator's output will do: an inverter or transfer switch that reports
its input, or a smart plug or meter on a generator outlet.

## Rules for running it unattended

`rules.py` is the logic we run once a minute between "something wants the
generator on" and the radio. It has no hardware in it, and `tests/` covers
every rule (`python3 -m pytest tests`). In short:

- No fresh volts reading means nothing is sent.
- Every send is checked on the next look. Three tries, then it stops and says so.
- A run that stops by itself (out of fuel, or switched off at the machine) is
  never restarted until a person asks again. It must not crank a dry tank all night.
- A generator someone started by hand is never stopped by the automatic mode.
- A short rest after a stop before the next start, and a cap on starts per day.

Wire it to your own reading and your own idea of "wanted": `step()` takes a
`send` function (call `send.py`) and returns its state as a plain dict to save
for the next call.

## Before you use it

- **Keep your code private.** Anyone with your 24 bit code and a radio like
  this one, within range, can start or stop your generator. Do not post your
  `fob.json`, your capture files, or a screenshot of `decode.py`'s output.
  The same is true of the fob itself: this is how the remote is built.
- **A remote start is an unattended start.** The generator must already be
  somewhere safe to run with nobody there: outdoors, exhaust away from the
  building, nothing against it, and nobody working on it. Put a lockout on it
  before you service it, the same as you would for an automatic standby unit.
- **It can fail silently.** A flat starting battery, an empty tank, choke
  trouble or radio interference all look the same from the Pi: no volts. Do
  not let anything important depend on a start that nobody checks.
- **Radio rules.** 433.92 MHz is a licence-free band for low power devices in
  many countries, with limits on power and on how long you transmit. The
  board's power and your antenna are your responsibility: check your local rules.

## What is and is not tested

Tested, all on the one generator above: reading the fob, starting and
stopping by radio several times, the timings in "Knowing whether it started"
(one measured run), and the rules in `rules.py` (by their tests, and on the
real generator for manual on and off; the automatic mode has not yet made a
real start).

Not tested: any other generator or fob, other CC1101 boards with a different
crystal (the frequency settings assume 26 MHz), how far the radio reaches,
and cold weather starts.

## Files

| File | What it does |
|---|---|
| `cc1101.py` | Small CC1101 driver over `/dev/spidev0.0`, no packages needed |
| `listen.py` | Records what is on 433.92 MHz for a few seconds. Receives only |
| `decode.py` | Finds the repeated 24 bit code in a recording |
| `send.py` | Sends the ON or OFF code from `fob.json`. **Transmits** |
| `rules.py` | When to send and when not to, with no hardware in it |
| `tests/test_rules.py` | Tests for every rule |

MIT licence. Not affiliated with GENMAX or any generator maker.
