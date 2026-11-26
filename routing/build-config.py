#!/usr/bin/env python3
"""Import the public split policy into an existing sing-box profile."""
import argparse
import json
from pathlib import Path

from policy import GROUPS, KINDS, routing_fragment, write_json


def apply_fragment(config, fragment):
    tags = {outbound.get("tag") for outbound in config["outbounds"]}
    if not {"direct", "proxy"} <= tags:
        raise ValueError("direct/proxy outbounds required")
    config["dns"] = fragment["dns"]
    config.setdefault("route", {}).update(fragment["route"])
    return config


def build(config, rule_directory):
    sets = []
    for group in GROUPS:
        for kind in KINDS:
            name = f"{group}-{kind}"
            sets.append({"type": "local", "tag": f"user-{name}", "format": "binary",
                         "path": str(Path(rule_directory) / f"{name}.srs")})
    return apply_fragment(config, routing_fragment(sets))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--rules", type=Path, help="directory with six compiled SRS files")
    source.add_argument("--split", type=Path, default=Path(__file__).resolve().parents[1] / "config/split.json",
                        help="portable JSON split (default: bundled London policy)")
    args = parser.parse_args()
    config = json.loads(args.input.read_text())
    if args.rules is not None:
        build(config, args.rules)
    else:
        apply_fragment(config, json.loads(args.split.read_text()))
    write_json(args.output, config)
