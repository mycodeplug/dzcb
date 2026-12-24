import argparse
import logging
from pathlib import Path
import os
import re

import requests

logger = logging.getLogger(__name__)


SEATTLE_DMR_REPEATERS = (
    "http://seattledmr.org/ConfigBuilder/Digital-Repeaters-Seattle-addon.csv",
    "https://github.com/mycodeplug/dzcb/raw/d6af2e1d233441cea3bd4d697f70a408adfcfd2b/codeplug/mirror/Digital-Repeaters__SeattleDMR_2025_10_01.csv"
)
SEATTLE_DMR_TALKGROUPS = (
    "http://seattledmr.org/ConfigBuilder/Talkgroups-Seattle-addon.csv",
    "https://github.com/mycodeplug/dzcb/raw/d6af2e1d233441cea3bd4d697f70a408adfcfd2b/codeplug/mirror/Talkgroups__SeattleDMR_2025_10_01.csv"
)
REQUEST_TIMEOUT = 30  # seconds
REPEATER_FILENAME = "Digital-Repeaters__SeattleDMR.csv"
TALKGROUPS_FILENAME = "Talkgroups__SeattleDMR.csv"


def fetch(urls):
    """
    Download the first of urls that works.

    :return: requests.Response
    """
    error = None
    for url in urls:
        try:
            resp = requests.get(url, timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()
            return resp
        except requests.RequestException as e:
            logger.warning("Cannot retrieve SeattleDMR data from %s: %s", url, e)
            error = e
    raise error


def cache_repeaters(output_dir):
    repeaters = fetch(SEATTLE_DMR_REPEATERS)
    talkgroups = fetch(SEATTLE_DMR_TALKGROUPS)
    outpath = Path(output_dir)
    rp_out = outpath / REPEATER_FILENAME
    with rp_out.open("w", newline="") as f:
        # XXX: Hacks: need to fix upstream
        for line in repeaters.text.splitlines(True):
            line = line.replace("BayNet", "Baynet").replace("PNWR", "PNW Rgnl 2")
            line = line.replace("Wash 1", "Washington 1").replace(
                "Wash 2", "Washington 2"
            )
            f.write(line)
    logger.info("Cache SeattleDMR k7abd zones to '%s'", rp_out)

    tg_out = outpath / TALKGROUPS_FILENAME
    with tg_out.open("w", newline="") as f:
        # XXX: Hacks: need to fix upstream
        for line in talkgroups.text.splitlines(True):
            line = re.sub(r"Link([0-9]+)", r"Link \1", line)
            f.write(line)
        if not talkgroups.text.endswith("\n"):
            f.write("\n")
        f.write("TAC 8-2,8958\n")
    logger.info("Cache SeattleDMR k7abd talkgroups to '%s'", tg_out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output_dir")
    args = parser.parse_args()
    if not os.path.exists(args.output_dir):
        os.makedirs(args.output_dir)
    cache_repeaters(args.output_dir)
