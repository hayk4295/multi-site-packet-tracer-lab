"""Validate an offline IPv4 site plan and print site-to-site routing hints."""

import argparse
from collections import deque
from ipaddress import IPv4Network, ip_address, ip_network
from itertools import combinations
import json
from pathlib import Path
import re
import sys


class PlanError(ValueError):
    pass


def fields(obj, expected, where):
    if not isinstance(obj, dict) or set(obj) != set(expected.split()):
        raise PlanError(f"{where}: expected exactly {expected}")
    return obj


def entries(value, minimum, where):
    if not isinstance(value, list) or not minimum <= len(value) <= 100:
        raise PlanError(f"{where}: expected {minimum}–100 entries")
    return value


def name(value, where):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,31}", value):
        raise PlanError(f"{where}: expected a lowercase name starting with a letter")
    return value


def network(value, where):
    if not isinstance(value, str) or "/" not in value:
        raise PlanError(f"{where}: expected an IPv4 network prefix")
    try:
        net = ip_network(value, strict=True)
    except ValueError:
        raise PlanError(f"{where}: invalid network prefix: {value}") from None
    if not isinstance(net, IPv4Network) or net.prefixlen > 30:
        raise PlanError(f"{where}: expected IPv4 with at least two usable addresses")
    return net


def host(value, net, where):
    if not isinstance(value, str):
        raise PlanError(f"{where}: expected an address string")
    try:
        addr = ip_address(value)
    except ValueError:
        raise PlanError(f"{where}: invalid address: {value}") from None
    if addr not in net or addr in (net.network_address, net.broadcast_address):
        raise PlanError(f"{where}: {addr} is not a usable host in {net}")
    return addr


def reachable_hops(graph, source):
    """Map each destination to (first neighboring site, peer IP, hop count)."""
    discovered = {source: (None, None, 0)}
    pending = deque([source])
    while pending:
        current = pending.popleft()
        first, ip, hops = discovered[current]
        for peer, peer_ip in sorted(graph[current].items()):
            if peer not in discovered:
                discovered[peer] = (first or peer, ip or peer_ip, hops + 1)
                pending.append(peer)
    return discovered


def validate(plan):
    fields(plan, "sites links", "plan")
    nets, sites, lans, links = [], {}, [], []
    for site in entries(plan["sites"], 2, "sites"):
        fields(site, "id lan gateway clients", "site")
        site_id = name(site["id"], "site id")
        if site_id in sites:
            raise PlanError(f"duplicate site: {site_id}")
        lan = network(site["lan"], f"{site_id} LAN")
        gateway = host(site["gateway"], lan, f"{site_id} gateway")
        clients = [host(ip, lan, f"{site_id} client") for ip in
                   entries(site["clients"], 1, f"{site_id} clients")]
        if len(set(clients + [gateway])) != len(clients) + 1:
            raise PlanError(f"{site_id}: duplicate LAN address")
        nets.append((f"{site_id} LAN", lan))
        sites[site_id] = lan
        lans.append({"site": site_id, "lan": str(lan), "gateway": str(gateway),
                     "clients": [str(ip) for ip in clients]})

    graph = {site_id: {} for site_id in sites}
    for link in entries(plan["links"], 1, "links"):
        fields(link, "sites subnet interfaces", "link")
        endpoints = entries(link["sites"], 2, "link endpoints")
        if (len(endpoints) != 2 or any(not isinstance(site, str) or site not in sites
                                      for site in endpoints) or endpoints[0] == endpoints[1]):
            raise PlanError("link: exactly two distinct known sites required")
        a, b = sorted(endpoints)
        label = f"{a}–{b}"
        if b in graph[a]:
            raise PlanError(f"{label}: duplicate link")
        subnet = network(link["subnet"], label)
        if subnet.prefixlen != 30:
            raise PlanError(f"{label}: use a /30 point-to-point subnet")
        interfaces = link["interfaces"]
        if not isinstance(interfaces, dict) or set(interfaces) != {a, b}:
            raise PlanError(f"{label}: one interface address per endpoint is required")
        a_ip, b_ip = (host(interfaces[site], subnet, label) for site in (a, b))
        if a_ip == b_ip:
            raise PlanError(f"{label}: duplicate link address")
        graph[a][b], graph[b][a] = str(b_ip), str(a_ip)
        nets.append((label, subnet))
        links.append({"sites": [a, b], "subnet": str(subnet),
                      "interfaces": {a: str(a_ip), b: str(b_ip)}})

    for (left, left_net), (right, right_net) in combinations(nets, 2):
        if left_net.overlaps(right_net):
            raise PlanError(f"overlap: {left} {left_net} and {right} {right_net}")

    routes = []
    for source in sorted(sites):
        hops = reachable_hops(graph, source)
        if missing := sorted(sites.keys() - hops.keys()):
            raise PlanError(f"{source}: disconnected from {', '.join(missing)}")
        for destination in sorted(sites.keys() - {source}):
            peer, via, count = hops[destination]
            routes.append({"from": source, "to": destination,
                           "lan": str(sites[destination]), "peer": peer,
                           "next_hop": via, "hops": count})
    return {"lans": sorted(lans, key=lambda row: row["site"]),
            "links": sorted(links, key=lambda row: row["sites"]),
            "routes": routes}


def unique_json_keys(pairs):
    values = {}
    for key, value in pairs:
        if key in values:
            raise PlanError(f"duplicate JSON key: {key}")
        values[key] = value
    return values


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, help="Local JSON plan")
    parser.add_argument("--json", action="store_true", help="Machine-readable report")
    args = parser.parse_args(argv)
    try:
        with args.plan.open(encoding="utf-8") as stream:
            raw = stream.read(1_000_001)
        if len(raw) > 1_000_000:
            raise PlanError("plan exceeds 1,000,000 characters")
        report = validate(json.loads(raw, object_pairs_hook=unique_json_keys))
    except (OSError, ValueError, RecursionError) as error:
        print(f"Invalid plan: {error}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"Valid plan: {len(report['lans'])} sites, {len(report['links'])} links")
        for row in report["routes"]:
            print(f"{row['from']} -> {row['to']} ({row['lan']}): "
                  f"via {row['next_hop']} ({row['peer']}), {row['hops']} hop(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
