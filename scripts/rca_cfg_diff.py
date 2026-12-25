# -*- coding: utf-8 -*-
"""Full diff of device config vs kernel tree .config."""
import re

DEV = "<data-dir>/config.txt"
TREE = "<kernel-tree>/.config"


def parse(path):
    d = {}
    for line in open(path, encoding="utf-8", errors="replace"):
        line = line.strip()
        m = re.match(r"(CONFIG_[A-Z0-9_]+)=(.*)", line)
        if m:
            d[m.group(1)] = m.group(2)
            continue
        m = re.match(r"# (CONFIG_[A-Z0-9_]+) is not set", line)
        if m:
            d[m.group(1)] = "not set"
    return d


dev = parse(DEV)
tree = parse(TREE)
print("device keys:", len(dev), "tree keys:", len(tree))
diffs = []
for k in sorted(set(dev) | set(tree)):
    a = dev.get(k, "<absent>")
    b = tree.get(k, "<absent>")
    if a != b:
        diffs.append((k, a, b))
print("diff count:", len(diffs))
for k, a, b in diffs[:120]:
    print("%-52s dev=%-18s tree=%-18s" % (k, a, b))
