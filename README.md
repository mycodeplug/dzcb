# dzcb

**D**MR **Z**one **C**hannel **B**uilder

* Fetch - fetch input files from local directories or urls
* Assemble - combine information from multiple sources
* Filter - rename, exclude, reorder zones, and talkgroups
* Format - output to common export formats

## [Overview Video](https://youtu.be/RfokJM5rpsM)

<img src="/doc/dzcb-overview.svg">

## See [Releases](https://github.com/mycodeplug/dzcb/releases) for Default Codeplugs

## Github Actions

For more information on generating customized codeplugs in the cloud without
installing any software, see **[WALKTHROUGH](./doc/WALKTHROUGH.md)**.

The walkthrough uses
[mycodeplug/example-codeplug](https://github.com/mycodeplug/example-codeplug)
[[input files](https://github.com/mycodeplug/example-codeplug/tree/main/input/default)]

# Output Formats

## Farnsworth JSON

For import into [editcp](https://www.farnsworth.org/dale/codeplug/editcp/),
with theoretical support for:

* TYT
  * MD-380, MD-390
  * MD-UV380 (tested), MD-UV390
  * MD-2017 
* Alinco DJ-MD40 
* Retevis RT3, RT3-G, RT3S, and RT82 radios

Use `--farnsworth-template-json` to specify an exported codeplug to
use as the template for settings and radio capabilities.

`dzcb` includes basic template files for [MD380/390](./codeplug/default-tyt-md380)
and [MD-UV380/390](./src/dzcb/data/farnsworth).

Generated JSON files will be written to the `editcp` subdir of the output directory.

## [OpenRTX/dmrconfig](https://github.com/OpenRTX/dmrconfig)

For import into [`dmrconfig`](https://github.com/OpenRTX/dmrconfig) 1.1
utility with theoretical support for:

* Anytone AT-D868UV
* Anytone AT-D878UV
* BTECH DMR-6x2
* Baofeng DM-1801
* Radioddity GD-77
* TYT MD-380
* TYT MD-390
* Zastone D900
* Zastone DP880
* Radtel RT-27D
* Baofeng RD-5R
* TYT MD-UV380
* TYT MD-UV390
* TYT MD-2017
* TYT MD-9600
* Retevis RT84

Use `--dmrconfig-template` to specify an exported codeplug config to use as a
template for radio type, messages, DMR ID,  and startup text. The `dmrconfig` subdir
of the output directory will contain a dmrconfig config per template specified.

## Anytone CPS

For import into the official Anytone CPS (windows-only).

`dzcb` generates Channels.CSV, Talkgroups.CSV, ScanList.CSV, and Zone.CSV in the `anytone` subdir
of the output directory.

### Versions Supported

* **AT-D578UV** [CPS 1.11](https://cdn.shopify.com/s/files/1/0833/9095/files/D578UV_V1.11_official_release_200918.zip)
  * [Bridgecom Support](https://bridgecomsystems.freshdesk.com/support/solutions/articles/63000106309-anytone-578-cps-and-firmware-downloads)
* **AT-D868UV** [CPS 1.39](https://cdn.shopify.com/s/files/1/0833/9095/files/D868UV_2.39_official_200807.zip)
  * [Bridgecom Support](https://bridgecomsystems.freshdesk.com/support/solutions/articles/63000105671-anytone-868-cps-firmware-and-driver-versions)
* **AT-D878UV** [CPS 1.21](https://cdn.shopify.com/s/files/1/0833/9095/files/D878UV_V1.21_official_release_200918.zip)  
  * [Bridgecom Support](https://bridgecomsystems.freshdesk.com/support/solutions/articles/63000105978-anytone-878-878-plus-cps-firmware-and-driver-downloads)

(links fetched 2021/01/24)

* **AT-D578UV III Plus** CPS 1.21 (`578_1_21`)
* **AT-D578UV III Plus** CPS 1.22 (`578_1_22`; exported from firmware 2.09)
* **AT-D878UVII Plus** CPS 4.00 (`878_4_00`): 2 m and 70 cm only
* **AT-D890UV** CPS 1.05 (`890_1_05`; `890_1_03` is an alias): 2 m and 70 cm only

The newer formats' column names and defaults are copied from real CPS exports.
They aren't in the default set; ask for them with
`--anytone 578_1_22 878_4_00 890_1_05` or `CodeplugRecipe(output_anytone=[...])`.

With `CodeplugRecipe(anytone_talkgroup_metadata=True)`, the newer formats'
talkgroup State, Country and Remarks columns are filled from Brandmeister's
talkgroup list (cached for 7 days; skipped when offline). Because other networks
reuse Brandmeister IDs for unrelated groups, they're only filled when the
codeplug's talkgroup name matches Brandmeister's.

## GB3GF OpenGD77 CSV

For import into [GB3GF CSV tool](http://www.gb3gf.co.uk/downloads.html).
Currently only supporting OpenGD77 target. Tool is "windows-only" but
runs decently under wine.

If `--gb3gf` is specified, the `gb3gf/opengd77` subdir of the output directory will
contain the 4 CSV files used by the program:

  * `Channels.csv`
  * `Contacts.csv`
  * `TG_Lists.csv`
  * `Zones.csv`
  
Note: these files are actually semicolon separated.

## RadioFoundry YAML

For radios running [RadioFoundry](https://github.com/RadioFoundry/RadioFoundry)
firmware. If `--radiofoundry` is specified, the `radiofoundry` subdir of the output
directory will contain `codeplug.yaml`. Open it in the
[Codeplug Editor](https://radiofoundry.org/docs/user/04-programming), set your DMR ID
and callsign if the editor doesn't have them yet, and write it to the radio. Opening
the file replaces the channels, zones, contacts and RX group lists in the editor.

To fill in the radio's own settings too, give one or more template files, such as
`--radiofoundry my-radio.yaml`. Each one makes an output file of the same name:

```yaml
settings:
  defaultID: id1
  boot:
    message1: N0CALL        # boot text, 16 characters a line
    message2: Your Name
radioIDs:
  - dmr: {id: id1, name: N0CALL, number: 1234567}   # name: 8 characters
radioFoundry:
  modeSettings:
    YSF: {callsign: N0CALL}                         # 10 characters
```

`$DATE` in a template becomes the build date, as in a dmrconfig template.
`dzcb` copies the `settings`, `radioIDs` and `radioFoundry` sections as they are and
ignores the rest, so a YAML file saved from the Codeplug Editor also works. The format is
in the [spec](https://github.com/RadioFoundry/RadioFoundry/blob/main/docs/spec/qdmr-yaml.md).
With a `radioFoundry` section, opening the file also replaces the trunked systems and the
P25, NXDN and YSF settings in the editor, and resets the ones the section leaves out.

Each repeater is one channel, with its static talkgroups in an RX group list. Choosing
a talkgroup on the radio also switches to that talkgroup's timeslot.

* The radio hears one timeslot at a time: the one the chosen talkgroup is on.
* An RX group list holds 32 talkgroups. The ones left out are named in the log. They are
  still in the radio's contacts.
* If a talkgroup ID is on timeslot 1 at some repeaters and timeslot 2 at others, the radio
  uses the same timeslot for it everywhere. `dzcb` picks the one that is right at the most
  repeaters, and logs a warning that names the others.
* Scan lists are written as zones, because the editor doesn't import scan lists.
* YSF channels only transmit if the radio has a YSF callsign. Opening a file with YSF
  channels replaces the callsign in the editor, so set it in the template as above.
* Channels outside 136-174 MHz and 400-480 MHz are left out.

# Input Format

## K7ABD style

A directory of inter-related CSV files describing the common settings
needed to program all radios. This is a common format used by K7ABD's
original [anytone-config-builder](https://www.k7abd.net/anytone-config-builder/)
and N7EKB's [cps-import-builder](https://github.com/n7ekb/cps-import-builder).

An arbitrary number of files and folders will be combined. At this time duplicate
zone names in different files may be problematic. Keep zone names unique.
Particularly be wary of trucated names.

* `Analog__ZoneName.csv`
  * Zone, Channel Name, Bandwidth, Power, RX Freq, TX Freq, CTCSS Decode, CTCSS Encode, TX Prohibit
* `Talkgroups__ZoneName.csv`
  * **No Header Row** tuples of: talkgroup_name,talkgroup_number
  * To specify a **Private** call, suffix the talkgroup number with a "P"
* `Digital-Other__ZoneName.csv` -- only really useful for digital simplex channels or private call
  * Zone, Channel Name, Power, RX Freq, TX Freq, Color Code, Talk Group, TimeSlot, Call Type, TX Permit
  * TX Permit is one of "Always", "ChannelFree", "Same Color Code" (used when blank) or "Different Color Code".
    dmrconfig and editcp output honor it, except that editcp has no "Different Color Code" and uses
    "Color code" instead. Anytone output ignores it: "Always" for simplex, "Same Color Code" for repeaters.
* `Digital-Repeaters__ZoneName.csv` -- each line is a digital channel with static talkgroup timeslot assignments
  * Zone Name, Comment, Power, RX Freq, TX Freq, Color Code, talkgroup1, talkgroup2, talkgroup3, ...
  * Typically the Zone Name field is semicolon separated: "Longer Name;LNM"
  * The value for the talkgroup column should be "-", "1", or "2"
  * The talkgroup names must exist in the talkgroups file.
  * Some codeplug targets will create a zone for each frequency with channels for each static talkgroup.
* `YSF__ZoneName.csv` -- System Fusion (C4FM) repeaters and simplex. This is a `dzcb` extension to the format.
  * Zone, Channel Name, Power, RX Freq, TX Freq, TX DG-ID, RX DG-ID, Voice, TX Prohibit
  * Only Zone, Channel Name, RX Freq and TX Freq are required.
  * DG-IDs are 0 to 99, and 0 when blank. An RX DG-ID of 0 hears every DG-ID.
  * Voice is what the radio transmits: "DN" (used when blank) or "VW". It receives both.
  * Only the RadioFoundry output has YSF channels. The others leave them out, so for a repeater that also
    does FM, add it to an Analog file too.
  
## Data Sources

### [PNWdigital.net](http://PNWDigital.net)

**Before using this network, please read the [quick start](http://www.pnwdigital.net/quick-start.html)**

When building a codeplug with the `--pnwdigital` switch, 
data is downloaded from [PNWDigital.net/files/acb](http://www.pnwdigital.net/files/acb/).
The files are updated regularly from the cBridge, so there
could be test data or repeaters that are not yet active.

The data is cached by [`dzcb.pnwdigital`](./src/dzcb/pnwdigital.py)

### [SeattleDMR](https://seattledmr.org/)

**Before using these repeaters, please read the website**

When building a codeplug with the `--seattledmr` switch,
data is downloaded from [seattledmr.org/ConfigBuilder/Digital-Repeaters-Seattle-addon.csv](https://seattledmr.org/ConfigBuilder/Digital-Repeaters-Seattle-addon.csv)
and cleaned up a bit in [`dzcb.seattledmr`](./src/dzcb/seattledmr.py)

### Repeaterbook Proximity

Download live analog Repeaterbook data within distance of point of
interest.

**Data provided by [repeaterbook.com](https://www.repeaterbook.com/).** `dzcb` also
logs this whenever it uses their data.

`--repeaterbook-proximity-csv` references a csv file with the fields:

* Zone Name,Lat,Long,Distance,Unit,Band(2m;1.25m;70cm),Use,Operational Status,etc

See example: [`src/dzcb/data/repeaterbook_proximity_zones.csv`](/src/dzcb/data/repeaterbook_proximity_zones.csv)

The fields after Band are optional and correspond directly to the field names
and values in the [Repeaterbook API](https://www.repeaterbook.com/wiki/doku.php?id=api)
(see examples).

`--repeaterbook-state` is a space-separated list of US states or territories
(name, postal code or FIPS number) that should be included in the proximity
search. Canadian provinces aren't served by the state_id API; with website
exports, give the code used in the export's State column (e.g. `BC`). Including more
states will increase the time required to generate the codeplug.

RepeaterBook's export API only answers approved applications (since
2026-03-31), and `dzcb` isn't one yet. The unofficial
[`repeaterbook`](https://pypi.org/project/repeaterbook/) package is, so `dzcb`
can fetch the data with it (Python 3.11 or newer):

1. Install it along with `dzcb`: `pip install 'dzcb[repeaterbook]'`
2. Log in to RepeaterBook, open
   [API Applications](https://www.repeaterbook.com/user/api_apps.php), find
   **App #114** (RepeaterBook Python Client) and generate a token.
3. Set the `REPEATERBOOK` environment variable to that token.

If you have your own approved application, `dzcb` can make the requests itself.
Request access at <https://www.repeaterbook.com/api/token_request.php>, then set:

* `DZCB_REPEATERBOOK_TOKEN`: your personal token, sent as `X-RB-App-Token`
* `DZCB_REPEATERBOOK_UA`: the User-Agent RepeaterBook approved for your application

If `REPEATERBOOK` is also set, the package is used instead.

Without a token, proximity zones are skipped with a warning and the rest of the
codeplug still builds. RepeaterBook data may not be redistributed without their
written permission, so don't publish codeplugs that contain it.

dzcb can also read RepeaterBook's website exports, without a token. Run a
proximity search on repeaterbook.com while logged in, export the results with
**Custom CSV** (offered to RepeaterBook subscribers), and include at least
Callsign, Frequency, Input Frequency, PL Tone, TSQ Tone, City, Landmark, State,
Latitude, Longitude and FM (analog). Then point dzcb at one export file, or a
folder of `*.csv` exports, with the recipe's `repeaterbook_exports`,
`--repeaterbook-exports`, or `DZCB_REPEATERBOOK_EXPORTS`. A missing or empty
folder skips proximity zones, like a missing token, so a git-ignored exports
folder can sit beside your other inputs.

Rows are merged across files by callsign, output frequency and site, so overlapping
searches are fine; rows outside `--repeaterbook-state` are dropped. Exports
without Latitude/Longitude (CHIRP, TravelPlus, the Anytone CPS export) are
refused, because proximity zones need coordinates. Custom CSV has no Use or
Operational Status column, so those prox criteria are skipped with a warning.
RepeaterBook allows exports for the member's own non-commercial use only. A
token takes precedence when both are set.

States are queried one at a time by FIPS `state_id`, with a 30 second delay
between requests when `dzcb` makes them itself. Responses are cached in a user
and platform-specific cache directory for 1 hour, in line with RepeaterBook's retention terms. HTTP 429
responses are retried after `Retry-After`.

The optional `Exclusive` column keeps zones from overlapping: each repeater
goes only to the nearest `Exclusive=Yes` zone whose radius, bands and other
criteria accept it. An exclusive zone needs Lat, Long and Distance. Zones
without the column still get every repeater in range.

The optional `Analog` column matches either `Analog Capable` or `FM Analog`,
whichever the API returns. An empty criteria cell matches anything.

The optional `Lead` column puts that many repeaters at the front of the zone,
ahead of the distance order, so the first channels are the ones most likely to
be heard (for example in the middle of the night):

* Pinned leads first: `--repeaterbook-leads-csv` (recipe: `repeaterbook_leads`)
  has the columns `Zone Name`, `Callsign` and `Frequency`. A pinned repeater
  goes first even if it isn't in the zone (it's taken from the rest of the
  RepeaterBook data), and optional `Input Frequency`, `PL Tone`, `TSQ Tone`,
  `City` and `Landmark` columns define one that isn't in RepeaterBook at all.
  Pins work in route zones too.
* Then the highest-scoring repeaters, up to `Lead` in total. The score adds
  Wide Area 3, linked to AllStar/EchoLink/IRLP/WIRES 3, and ARES, RACES,
  SKYWARN, CANWARN and Emergency Power 1 each, using whichever fields the data
  has, then subtracts 1 point per 10 miles from the zone center. Repeaters with
  no flags are never promoted, only one repeater per callsign and site is
  chosen, and an optional `Lead Bands` column (e.g. `2m;70cm`) limits the
  bands a scored lead may be on.

RepeaterBook has no measure of how busy a repeater is, so pin the ones local
hams know are monitored.

#### Route zones

`--repeaterbook-routes-csv` (recipe: `source_repeaterbook_routes`) builds one
zone per RepeaterBook website highway or route export, keeping the export's
order, which is the direction of travel. Its columns are `Zone Name`, `Export`
(a file name relative to the exports folder), the band column and optional
criteria such as `Analog`. Several rows may share a zone name, e.g. one
highway export per state (RepeaterBook exports highways one state at a time);
their exports are joined in row order without duplicates. Keep route exports in a subfolder (e.g.
`routes/`) so they stay out of the proximity pool. Route zones need website
exports; the API has no route search.

Please respect their servers and submit changes requests to repeaterbook
directly.

See [`dzcb.repeaterbook`](./src/dzcb/repeaterbook.py).

#### Example Format

```
Zone Name,Lat,Long,Distance,Unit,Band(2m;1.25m;70cm),Use,Operational Status
Longview WA 35mi,46.13819885,-122.93800354,35,miles,2m;70cm,OPEN,On-air
Longview WA VHF 35mi,46.13819885,-122.93800354,35,miles,2m,open,On-air
Longview WA UHF 35mi,46.13819885,-122.93800354,35,miles,70cm,OPEN,On-Air
```

(it's easy to search on repeaterbook and copy the info from the URL!)

### Simplex, GMRS, etc

Some common [Digital](./src/dzcb/data/k7abd/Digital-Others__Simplex.csv)
and [Analog](./src/dzcb/data/k7abd/Analog__Simplex.csv) simplex frequencies,
and [GMRS/FRS and MURS channels](./src/dzcb/data/k7abd/Analog__Unlicensed.csv) are
included if `--default-k7abd` is specified.

# Customization

The channels, zones, and contacts present and the ordering of such in the
final generated codeplug is controlled by one or more CSV files passed
as parameters.

The column headers correspond to the codeplug objects (zones, contacts, channels,
etc) and may appear in any order or be omitted (if no change is requested to
that type of codeplug object).

The names used in include, exclude, and order are *python regular expressions*
that match from the beginning of the object name. They are prefix match by
default.  To opt-out of prefix match, add a `$` at the end. All regular
expression special characters should be escaped (`\`).

## `--include`

If the CSV file is passed as a `--include` parameter, then any objects not explicitly
mentioned in the file will be removed.

## `--exclude`

If the CSV file is passed as an `--exclude` parameter, then any objects mentioned
will be removed.

See example: [`codeplug/default-tyt-md380/exclude.csv`](/codeplug/default-tyt-md380/exclude.csv)
(for radios with lower channel/zone capacity)

## `--order`

Alphabetic sorting by filename is used when initially building the zones and channels
from K7ABD input files. No implicit sorting by object name occurs.

Any remaining objects are sorted according to the order specified in the file
passed to `--order`. Similarly, a file may be specified as `--reverse-order` which
will sort in reverse, starting from the end of the list.

Channels named in the file also go first (or last, for `--reverse-order`) in each zone
that has them. The other channels in a zone keep their order, such as nearest first.

See example: [`codeplug/default/order.csv`](/codeplug/default/order.csv)

## `--replacements`

The replacements CSV column headers are like `object_pattern,object_repl` and
correspond exactly to the arguments passed to python's
[`re.sub`](https://docs.python.org/3/library/re.html#re.sub). Similar to the
ordering csv, `object` would refer to zones, contacts, channels, etc.

The replacements will be applied to the name of each object of the given
type in the listed order. Subsequent patterns will affect previous
replacements. Unlike the previous group, these regular expressions are
case sensitive, support capturing groups, and indexed replacement.

See example: [`codeplug/default/replacements.csv`](/codeplug/default/replacements.csv)

## `--repeaterbook-name-format`

Python format string used to generate channel names from repeaterbook.

The format string will be passed the Repeaterbook API response dictionary
for the repeater, so all valid fields are usable in the format string.

The default name format is: `"{Callsign} {Nearest City} {Landmark}"`

## Mixed analog and digital zones (`merge_zones`)

By default, zones with the same name in different K7ABD files stay separate,
and the later ones are numbered. With the recipe's `merge_zones=True` they
become one zone: analog channels first (Analog files), then digital
(Digital-Others, then Digital-Repeaters), each file in name order. A channel
that is in more than one of the files is added once. Anytone zones can hold
both kinds, so a route zone can carry its FM repeaters and a wide-area DMR
talkgroup's sites (from a Digital-Others file) together. Outputs that make a
zone per repeater still do that for Digital-Repeaters entries.

# Bonus: Trim the Contact List

Download the usersDB.bin with Farnsworth editcp.

    python -m dzcb.contact_trim \
        < "~/.cache/codeplug/Codeplug Editor/usersDB.bin" \
        > "~/.cache/codeplug/Codeplug Editor/usersDB-trimmed.bin"


# Basic Usage

## Installation

```
pip install dzcb
```

## Example

Download live pnwdigital and seattledmr networks and generate a dmrconfig style
codeplug in `/tmp/my-codeplug` with local simplex zones included.

```
python -m dzcb \
    --pnwdigital \
    --seattledmr \
    --default-k7abd \
    --dmrconfig -- /tmp/my-codeplug
```

## Docker Container

A docker container for dzcb can be built and run as follows:

```
# Build container
tools/build_docker.sh

# Run dzcb
docker run --rm -ti \
      -v /tmp/my-codeplug:/my-codeplug \
      dzcb \
      --pnwdigital \
      --seattledmr \
      --default-k7abd \
      --dmrconfig \
      -- \
      /my-codeplug
```


# Complex Usage

See **[WALKTHROUGH](./doc/WALKTHROUGH.md)** for a step-by-step guide
to getting started with your own customized codeplug build. (The walkthrough
uses [mycodeplug/example-codeplug](https://github.com/mycodeplug/example-codeplug))

## CLI

```
$ python -m dzcb --help
usage: python -m dzcb [-h] [--pnwdigital] [--seattledmr] [--default-k7abd] [--k7abd [DIR [DIR ...]]]
                   [--repeaterbook-proximity-csv [CSV [CSV ...]]] [--repeaterbook-state [STATE [STATE ...]]]
                   [--repeaterbook-name-format REPEATERBOOK_NAME_FORMAT] [--scanlists-json JSON] [--include [CSV [CSV ...]]]
                   [--exclude [CSV [CSV ...]]] [--order [CSV [CSV ...]]] [--reverse-order [CSV [CSV ...]]]
                   [--replacements [CSV [CSV ...]]] [--anytone [RADIO [RADIO ...]]] [--dmrconfig-template [CONF [CONF ...]]]
                   [--farnsworth-template-json [JSON [JSON ...]]] [--gb3gf [RADIO [RADIO ...]]]
                   [--radiofoundry [YAML [YAML ...]]]
                   outdir

dzcb: DMR Zone Channel Builder

positional arguments:
  outdir                Write codeplug files to this directory

optional arguments:
  -h, --help            show this help message and exit
  --pnwdigital          Fetch the latest pnwdigital K7ABD input files
  --seattledmr          Fetch the latest seattledmr K7ABD input files
  --default-k7abd       Include bundled K7ABD input files (simplex + unlicensed)
  --k7abd [DIR [DIR ...]]
                        Specify one or more local directories containing K7ABD CSV files
  --repeaterbook-proximity-csv [CSV [CSV ...]]
                        Fetch repeaters within X distance of POIs defined in a CSV file
  --repeaterbook-state [STATE [STATE ...]]
                        Download repeaters from the given state(s). Default: 'Washington' 'Oregon'
  --repeaterbook-name-format REPEATERBOOK_NAME_FORMAT
                        Python format string used to generate channel names from repeaterbook. See Repeaterbook API response
                        for usable field names. Default: '{Callsign} {Nearest City} {Landmark}'
  --scanlists-json JSON
                        JSON dict mapping scanlist name to list of channel names.
  --include [CSV [CSV ...]]
                        Specify one or more CSV files with object names to include
  --exclude [CSV [CSV ...]]
                        Specify one or more CSV files with object names to exclude
  --order [CSV [CSV ...]]
                        Specify one or more CSV files with object order by name
  --reverse-order [CSV [CSV ...]]
                        Specify one or more CSV files with object order by name (reverse)
  --replacements [CSV [CSV ...]]
                        Specify one or more CSV files with object name replacements
  --anytone [RADIO [RADIO ...]]
                        Generate Anytone CPS CSV files in the 'anytone' subdir for the given radio and CPS versions. If no
                        RADIO+CPS versions are provided, use default set: (578_1_11 868_1_39 878_1_21)
  --dmrconfig-template [CONF [CONF ...]], --dmrconfig [CONF [CONF ...]]
                        Generate dmrconfig conf files in the 'dmrconfig' subdir based on the given template conf files. If no
                        templates are provided, default templates will be used.
  --farnsworth-template-json [JSON [JSON ...]], --editcp [JSON [JSON ...]]
                        Generate Farnsworth editcp JSON format codeplugs in the 'editcp' subdir based on the given template
                        json files. If no templates are provided, default templates will be used.
  --gb3gf [RADIO [RADIO ...]]
                        Generate GB3GF CSV files in the 'gb3gf' subdir for the given radio types. If no radios are provided,
                        use default: (opengd77)
  --radiofoundry [YAML [YAML ...]]
                        Generate YAML codeplugs for the RadioFoundry Codeplug Editor in the 'radiofoundry' subdir based on
                        the given template YAML files, which hold the DMR ID, callsign and other radio settings. If no
                        templates are provided, those settings are left out.
```

## Python API

`dzcb` exposes a python API that is identical to the command line interface
which can be extended to further customize the generation process without
having to directly patch dzcb.

The documentation should improve as the project matures, but for now, see 
[`generate.py`](https://github.com/mycodeplug/example-codeplug/blob/main/input/default/generate.py)
for a real example and [`dzcb.recipe.CodeplugRecipe`](/src/dzcb/recipe.py#L207-L259)
for the implementation details.
        
# Development Usage

## Installation

pip install -e ./dzcb

## Development Docker Container

A docker container for dzcb development can be built and run as follows:

```
# Build container
tools/build_docker_dev.sh

# Run dzcb
docker run --rm -ti \
      -v /tmp/my-codeplug:/my-codeplug \
      -v .:/app/dzcb \
      dzcb:dev
```

## Bugs?

Please submit the entire output directory including log files when submitting [issues](/issue/new).
