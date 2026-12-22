#!/usr/bin/env python3
"""Plugin Nagios : compare une requête PromQL à deux seuils.
Usage : check_prometheus.py --url URL --query PROMQL --warning N --critical N [--label NOM]"""

import argparse
import json
import math
import sys
import urllib.parse
import urllib.request


def main() -> int:
    parser = argparse.ArgumentParser()
    for name in ("url", "query"):
        parser.add_argument(f"--{name}", required=True)
    for name in ("warning", "critical"):
        parser.add_argument(f"--{name}", required=True, type=float)
    parser.add_argument("--label", default="valeur")
    try:
        args = parser.parse_args()
    except SystemExit:
        return 3  # argparse sort en 2, que Nagios lirait comme CRITICAL
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"{args.url}/api/v1/query?{urllib.parse.urlencode({'query': args.query})}", timeout=10) as r:
            result = json.load(r)["data"]["result"]
        value = max(float(series["value"][1]) for series in result)
        if math.isnan(value):
            raise ValueError("valeur NaN")
    except (OSError, KeyError, ValueError) as exc:
        # Absence de données = UNKNOWN, surtout pas OK.
        print(f"UNKNOWN - {args.label} : {exc}")
        return 3
    code, state = (2, "CRITICAL") if value >= args.critical else (1, "WARNING") if value >= args.warning else (0, "OK")
    print(f"{state} - {args.label} = {value:g} | {args.label}={value:g};{args.warning:g};{args.critical:g}")
    return code


if __name__ == "__main__":
    sys.exit(main())
