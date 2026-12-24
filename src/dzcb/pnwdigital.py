"""
dzcb.pnwdigital - cache data from PNWDigital.net
"""
import argparse
import logging
from pathlib import Path
import os
import tempfile
from zipfile import ZipFile

import requests

logger = logging.getLogger(__name__)

PNWDIGITAL_REPEATERS = [
    "https://pnwdigital.net/wp-content/files/acb/PNW_Digital_Repeaters.zip",
    "https://github.com/mycodeplug/dzcb/raw/173f84859e4702126d42de0ad86969e5e8b9e8f1/codeplug/mirror/PNW_Digital_Repeaters_2026-11-07.zip"
]
REQUEST_TIMEOUT = 30  # seconds
REPEATER_FILENAME = "Digital-Repeaters__PNWDigital.csv"
TALKGROUPS_FILENAME = "Talkgroups__PNWDigital.csv"


def fetch_repeaters():
    """
    Download the repeaters zip, from the first of PNWDIGITAL_REPEATERS that works.

    :return: tuple of (url, response)
    """
    error = None
    for dr_url in PNWDIGITAL_REPEATERS:
        try:
            resp = requests.get(dr_url, timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()
            return dr_url, resp
        except requests.RequestException as e:
            logger.warning("Cannot retrieve PNWDigital repeaters from %s: %s", dr_url, e)
            error = e
    raise error


def cache_repeaters(output_dir):
    dr_url, resp = fetch_repeaters()
    logger.info(
        "Retrieved PNWDigital repeaters from %s (%s)",
        dr_url,
        resp.status_code,
    )
    with tempfile.TemporaryFile() as tf:
        tf.write(resp.content)
        zf = ZipFile(tf, "r")
        names = zf.namelist()
        zip_repeater_filename = [
            n for n in names if n.startswith("Digital-Repeaters__PNW-all")
        ]
        if len(zip_repeater_filename) > 1:
            raise RuntimeError(
                "Multiple Digital-Repeaters found in the zip: {}".format(
                    zip_repeater_filename
                )
            )
        output_repeaters = Path(output_dir) / REPEATER_FILENAME
        output_repeaters.write_bytes(zf.read(zip_repeater_filename[0]))
        logger.info("Cache PNWDigital k7abd zones to '%s'", output_repeaters)

        zip_talkgroups_filename = [
            n for n in names if n.startswith("Talkgroups__PNW-all")
        ]
        if len(zip_talkgroups_filename) > 1:
            raise RuntimeError(
                "Multiple Talkgroups found in the zip: {}".format(
                    zip_talkgroups_filename
                )
            )
        output_talkgroups = Path(output_dir) / TALKGROUPS_FILENAME
        output_talkgroups.write_bytes(zf.read(zip_talkgroups_filename[0]))
        logger.info("Cache PNWDigital k7abd talkgroups to '%s'", output_talkgroups)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output_dir")
    args = parser.parse_args()
    if not os.path.exists(args.output_dir):
        os.makedirs(args.output_dir)
    cache_repeaters(args.output_dir)
