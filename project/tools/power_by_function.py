#!/usr/bin/env python3
"""The power of one measurement split by function: by the design hierarchy in the instance names, and by kind of
cell. Complements flow/tools/power_by_class.py, whose readers and root-clock correction it reuses, cell by cell.

Usage: power_by_function.py <measure dir> [--depth 1] [--rules rules.json] [--top 30] [--json out.json]
Instance names of the flattened netlist keep the RTL hierarchy (e.g. \\g_grp[1].g_n[17].u_n.c5). A cell's group is
the first `depth` levels of its name with every index replaced by [*]: g_grp[*], or g_grp[*].g_n[*] at depth 2.
Cells that the flow adds (buffers, hold cells, clock trees) have no hierarchy; they are grouped by their name
prefix (e.g. rebuffer, hold, clkbuf). --rules maps regular expressions to group names, tried first, for example
{"rom_col": "ROM columns", "u_n\\\\.": "neuron adders"}.
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "flow" / "tools"))
from power_by_class import cell_class, gated_trees  # noqa: E402
from root_clock_correction import read_netlist, read_report, root_network  # noqa: E402


def group_of(name, depth, rules):
    plain = name.lstrip("\\")
    for pattern, label in rules:
        if pattern.search(plain):
            return label
    parts = plain.split(".")
    if len(parts) == 1:                                   # a flat name: a cell of the flow or of the top level
        pat = re.sub(r"\d+", "N", plain)
        if pat == "_N_":
            return "top level (synthesised logic)"
        if pat.startswith(("FILLER", "TAP_", "PHY_EDGE")):
            return "fill, tap and edge cells"
        return "flow: " + pat
    return ".".join(re.sub(r"\[\d+\]", "[*]", p) for p in parts[:depth])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("measure_dir", type=Path)
    ap.add_argument("--depth", type=int, default=1)
    ap.add_argument("--rules", type=Path, default=None)
    ap.add_argument("--top", type=int, default=30)
    ap.add_argument("--json", type=Path, default=None)
    a = ap.parse_args()
    rules = [(re.compile(p), g) for p, g in json.load(open(a.rules)).items()] if a.rules else []

    power_json = json.load(open(a.measure_dir / "power" / "power.json"))
    duty = power_json["clock_duty"]
    report_dir = a.measure_dir / "power" / "sta_macro"
    if not report_dir.is_dir():
        report_dir = a.measure_dir / "power" / "sta"
    cells = read_netlist(a.measure_dir / "gls" / "design.nl.v")
    root = root_network(cells, "clk")
    gated = gated_trees(cells, root)
    power = read_report(report_dir / "power_vcd_by_instance.rpt")
    clock_power = read_report(a.measure_dir / "power" / "sta_clock" / "power_vcd_by_instance.rpt")

    groups = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0, 0.0, 0]))
    for name, (internal, switching, leakage, _) in power.items():
        cell = cells.get(name, ("?", {}))[0]
        kind = root.get(name)
        if kind and name in clock_power:                  # the root-clock correction, as in power_by_class.py
            internal -= (1 - duty) * clock_power[name][0]
            if kind == "buffer":
                switching -= (1 - duty) * clock_power[name][1]
        g = groups[group_of(name, a.depth, rules)][cell_class(cell, name, root, gated)]
        g[0] += internal * 1e6
        g[1] += switching * 1e6
        g[2] += leakage * 1e6
        g[3] += 1

    rows = sorted(((sum(sum(v[:3]) for v in cls.values()), grp, cls) for grp, cls in groups.items()), reverse=True)
    total = sum(r[0] for r in rows)
    print(f"{'group':48s} {'cells':>8s} {'dynamic':>8s} {'leakage':>8s} {'total µW':>9s} {'share':>6s}  main classes")
    for tot, grp, cls in rows[:a.top]:
        n = sum(v[3] for v in cls.values())
        dyn = sum(v[0] + v[1] for v in cls.values())
        leak = sum(v[2] for v in cls.values())
        main = sorted(cls.items(), key=lambda kv: -sum(kv[1][:3]))[:3]
        desc = ", ".join(f"{k} {sum(v[:3]):.3f}" for k, v in main)
        print(f"{grp[:48]:48s} {n:8d} {dyn:8.3f} {leak:8.3f} {tot:9.3f} {100 * tot / total:5.1f}%  {desc}")
    if len(rows) > a.top:
        rest = sum(r[0] for r in rows[a.top:])
        print(f"{'(' + str(len(rows) - a.top) + ' more groups)':48s} {'':8s} {'':8s} {'':8s} {rest:9.3f}")
    print(f"{'total':48s} {sum(v[3] for r in rows for v in r[2].values()):8d} {'':8s} {'':8s} {total:9.3f}"
          f"   (power.json: {power_json['p_total_uW']:.3f} µW)")
    if a.json:
        json.dump({"p_total_uW": power_json["p_total_uW"], "sum_uW": total,
                   "groups": {grp: {c: {"internal_uW": v[0], "switching_uW": v[1], "leakage_uW": v[2], "cells": v[3]}
                                    for c, v in cls.items()} for _, grp, cls in rows}}, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
