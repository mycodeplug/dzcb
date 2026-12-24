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

Repeaters become FM channels, so the ones that RepeaterBook lists as not FM, such
as DMR only, are left out.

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

RepeaterBook subscribers can use exports, which don't need a token:

1. Run a proximity search on repeaterbook.com and export it as **Custom CSV**.
2. Include Callsign, Frequency, Input Frequency, PL Tone, TSQ Tone, City,
   Landmark, State, Latitude, Longitude and FM (analog).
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

These are off until RepeaterBook approves the `dzcb` application. After that, with your
own `dzcb` token in `DZCB_REPEATERBOOK_TOKEN`, `dzcb` will:

* download US amateur repeaters from the North America export (`api.export`), one state
  at a time, 30 seconds apart
* reuse each state's results for 24 hours, then delete them the next time it needs
  RepeaterBook data
* keep the raw results in your user cache folder, readable only by you (on Linux and macOS)

## Sharing

Codeplugs and other build output with RepeaterBook data are for your own use only.
Sharing them with other operators, or publishing them as CI artifacts or releases, needs
separate written permission from RepeaterBook. This applies to website exports too.
