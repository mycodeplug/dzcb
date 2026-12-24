"""
dzcb main program

see dzcb.recipe for codeplug generation routines
"""

import argparse

import dzcb.anytone
import dzcb.gb3gf
import dzcb.recipe
import dzcb.repeaterbook


def is_specified(arg):
    if arg is not None and not arg:
        return True
    return arg


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="dzcb: DMR Zone Channel Builder")
    parser.add_argument(
        "--pnwdigital",
        action="store_true",
        help="Fetch the latest pnwdigital K7ABD input files",
    )
    parser.add_argument(
        "--seattledmr",
        action="store_true",
        help="Fetch the latest seattledmr K7ABD input files",
    )
    parser.add_argument(
        "--default-k7abd",
        action="store_true",
        help="Include bundled K7ABD input files (simplex + unlicensed)",
    )
    parser.add_argument(
        "--k7abd",
        nargs="*",
        metavar="DIR",
        help="Specify one or more local directories containing K7ABD CSV files",
    )
    parser.add_argument(
        "--repeaterbook-proximity-csv",
        nargs="*",
        metavar="CSV",
        help="Fetch repeaters within X distance of POIs defined in a CSV file",
    )
    parser.add_argument(
        "--repeaterbook-state",
        nargs="*",
        metavar="STATE",
        help="Download repeaters from the given state(s). Default: '{}'".format(
            "' '".join(dzcb.repeaterbook.REPEATERBOOK_DEFAULT_STATES),
        ),
    )
    parser.add_argument(
        "--repeaterbook-name-format",
        help=(
            "Python format string used to generate channel names from repeaterbook. "
            "See Repeaterbook API response for usable field names. Default: '{}'".format(
                dzcb.repeaterbook.REPEATERBOOK_DEFAULT_NAME_FORMAT,
            )
        ),
    )
    parser.add_argument(
        "--repeaterbook-routes-csv",
        default=None,
        metavar="CSV",
        help="Route zones (Zone Name, Export, ...): one zone per RepeaterBook website "
             "export in --repeaterbook-exports, in the export's order",
    )
    parser.add_argument(
        "--repeaterbook-leads-csv",
        default=None,
        metavar="CSV",
        help="Pinned leads (Zone Name, Callsign, Frequency, ...): those repeaters go "
             "first in the named proximity or route zones",
    )
    parser.add_argument(
        "--repeaterbook-exports",
        default=None,
        metavar="PATH",
        help="RepeaterBook website Custom CSV export, or a folder of them, used for "
             "proximity zones when neither REPEATERBOOK nor DZCB_REPEATERBOOK_TOKEN is set",
    )
    parser.add_argument(
        "--scanlists-json",
        default=None,
        metavar="JSON",
        help="JSON dict mapping scanlist name to list of channel names.",
    )
    parser.add_argument(
        "--include",
        nargs="*",
        metavar="CSV",
        help="Specify one or more CSV files with object names to include",
    )
    parser.add_argument(
        "--exclude",
        nargs="*",
        metavar="CSV",
        help="Specify one or more CSV files with object names to exclude",
    )
    parser.add_argument(
        "--order",
        nargs="*",
        metavar="CSV",
        help="Specify one or more CSV files with object order by name",
    )
    parser.add_argument(
        "--reverse-order",
        nargs="*",
        metavar="CSV",
        help="Specify one or more CSV files with object order by name (reverse)",
    )
    parser.add_argument(
        "--replacements",
        nargs="*",
        metavar="CSV",
        help="Specify one or more CSV files with object name replacements",
    )
    parser.add_argument(
        "--anytone",
        nargs="*",
        metavar="RADIO",
        help="Generate Anytone CPS CSV files in the 'anytone' subdir "
        "for the given radio and CPS versions. If no RADIO+CPS versions "
        "are provided, use default set: ({})".format(
            " ".join(dzcb.anytone.DEFAULT_SUPPORTED_RADIOS)
        ),
    )
    parser.add_argument(
        "--dmrconfig-template",
        "--dmrconfig",
        nargs="*",
        metavar="CONF",
        help="Generate dmrconfig conf files in the 'dmrconfig' subdir "
             "based on the given template conf files. If no "
             "templates are provided, default templates will be used."
    )
    parser.add_argument(
        "--farnsworth-template-json",
        "--editcp",
        nargs="*",
        metavar="JSON",
        help="Generate Farnsworth editcp JSON format codeplugs in the 'editcp' "
             "subdir based on the given template json files. If no templates are "
             "provided, default templates will be used."
    )
    parser.add_argument(
        "--gb3gf",
        nargs="*",
        metavar="RADIO",
        help="Generate GB3GF CSV files in the 'gb3gf' subdir "
             "for the given radio types. If no radios are provided, "
             "use default: ({})".format(" ".join(dzcb.gb3gf.DEFAULT_SUPPORTED_RADIOS)),
    )
    parser.add_argument(
        "--radiofoundry",
        nargs="*",
        metavar="YAML",
        help="Generate YAML codeplugs for the RadioFoundry Codeplug Editor in the "
             "'radiofoundry' subdir based on the given template YAML files, which hold "
             "the DMR ID, callsign and other radio settings. If no templates are "
             "provided, those settings are left out.",
    )
    parser.add_argument("outdir", help="Write codeplug files to this directory")
    args = parser.parse_args()

    dzcb.recipe.CodeplugRecipe(
        source_pnwdigital=args.pnwdigital,
        source_seattledmr=args.seattledmr,
        source_default_k7abd=args.default_k7abd,
        source_k7abd=args.k7abd,
        source_repeaterbook_proximity=args.repeaterbook_proximity_csv,
        repeaterbook_states=args.repeaterbook_state,
        repeaterbook_name_format=args.repeaterbook_name_format,
        repeaterbook_exports=args.repeaterbook_exports,
        source_repeaterbook_routes=args.repeaterbook_routes_csv,
        repeaterbook_leads=args.repeaterbook_leads_csv,
        scanlists_json=args.scanlists_json,
        include=args.include,
        exclude=args.exclude,
        order=args.order,
        reverse_order=args.reverse_order,
        replacements=args.replacements,
        output_anytone=is_specified(args.anytone),
        output_dmrconfig=is_specified(args.dmrconfig_template),
        output_farnsworth=is_specified(args.farnsworth_template_json),
        output_gb3gf=is_specified(args.gb3gf),
        output_radiofoundry=is_specified(args.radiofoundry),
    ).generate(output_dir=args.outdir)
