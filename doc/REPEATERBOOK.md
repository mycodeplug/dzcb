# RepeaterBook options

Setup and basic use are in the [README](../README.md#repeaterbook-proximity).

## Optional zone columns

These go in the `--repeaterbook-proximity-csv` file.

| Column | Effect |
| --- | --- |
| `Exclusive` | With `Yes`, each repeater goes only to the nearest exclusive zone that accepts it. Needs `Lat`, `Long` and `Distance`. |
| `Lead` | Number of repeaters to put first, ahead of the distance order. See below. |
| `Lead Bands` | Bands a scored lead may use, such as `2m;70cm`. |

Any other column is a RepeaterBook field that must match. Empty cells match
anything.

An FM channel is made for each repeater, except the ones that RepeaterBook lists as
not FM. With an `Analog` column of `Yes`, the zone has FM channels only.

## Digital repeaters

A DMR, P25, NXDN or YSF repeater gets a channel for each of those modes, with the mode
in its name. They're in order of distance with the zone's FM channels, after any lead
repeaters, so if a zone is over a radio's channel limit, the farthest ones are cut off.
The RadioFoundry output puts those in an overflow zone. Route zones are FM only.

* **Repeaters you already have:** one that is in a `Digital-Repeaters` or `YSF` file is
  left out. Those files have no location, and distant repeaters share frequencies, so
  `dzcb` compares both frequencies and the place name. If it can't tell from the name,
  the repeater is added, and may be there twice.
* **Talkgroups:** RepeaterBook's API has no field for them. `dzcb` reads them from the
  notes if they are listed with a timeslot, such as `TS2 TG 31531`. A number that is
  already in your contacts keeps its name. A new number is left out if its name
  belongs to another contact.
* **DMR without talkgroups:** the channel has no contact or group list. RadioFoundry and
  OpenGD77 let you choose a talkgroup on the radio. On other radios, set one in the CPS.
* **Missing details:** DMR repeaters without a color code are left out, as are digital
  repeaters with input and output on different bands. P25 without a NAC uses 293.
  NXDN without a RAN hears every RAN and sends RAN 1. YSF without a DG-ID uses 0.

## Lead repeaters

Pinned repeaters go first, then the highest scores until there are `Lead` repeaters.

To pin repeaters, pass `--repeaterbook-leads-csv` a file with the columns
`Zone Name`, `Callsign` and `Frequency`. A pinned repeater can be outside the
zone. If it isn't in RepeaterBook, define it with `Input Frequency`, `PL Tone`,
`TSQ Tone`, `City` and `Landmark`.

Scores add up as follows:

* Wide Area: 3
* Linked by AllStar, EchoLink, IRLP or WIRES: 3
* ARES, RACES, SKYWARN, CANWARN, Emergency Power: 1 each
* Every 10 miles from the zone center: -1

Repeaters with none of these features are never moved up, and each callsign gets
one scored lead per site.

## Website exports

RepeaterBook subscribers can use exports instead of a token:

1. Run a proximity search on repeaterbook.com and export it as **Custom CSV**.
2. Include Callsign, Frequency, Input Frequency, PL Tone, TSQ Tone, City,
   Landmark, State, Latitude, Longitude and FM (analog). For digital repeaters, add
   the columns for their modes, such as DMR and DMR Color Code.
3. Pass the file, or a folder of them, to `--repeaterbook-exports` or
   `DZCB_REPEATERBOOK_EXPORTS`.

Overlapping exports are merged. Rows outside `--repeaterbook-state` are dropped;
for Canada, use the code in the State column, such as `BC`. Custom CSV has no Use
or Operational Status, so `dzcb` skips those filters with a warning. Exports are
ignored when a token is set.

RepeaterBook allows exports for your own non-commercial use only. See [Sharing](#sharing).

## Route zones

`--repeaterbook-routes-csv` makes a zone from a RepeaterBook highway or route
export and keeps its order, which is the direction of travel. These zones always
need website exports.

The columns are `Zone Name`, `Export` (a file name inside the exports folder),
`Band(2m;1.25m;70cm)` and any of the optional columns above except `Exclusive`.
Rows with the same zone name are joined, for a highway that crosses states.

Keep route exports in a subfolder such as `routes/`. Otherwise they are also used
for proximity zones.

## API requests

With your own `dzcb` token in `DZCB_REPEATERBOOK_TOKEN`, `dzcb`:

* downloads US amateur repeaters from the North America export (`api.export`), one state
  at a time, 30 seconds apart
* reuses each state's results for 24 hours, then deletes them the next time it needs
  RepeaterBook data
* keeps the raw results in your user cache folder, readable only by you (on Linux and macOS)

## Sharing

Codeplugs and other build output with RepeaterBook data are for your own use only.
Sharing them with other operators, or publishing them as CI artifacts or releases, needs
separate written permission from RepeaterBook. This applies to website exports too.
