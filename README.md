# Multi-site Packet Tracer Lab

A three-site IPv4 lab to plan on paper first and optionally recreate in a network simulator. The checker catches overlapping LAN/WAN networks, unusable or duplicate host addresses, malformed links, and disconnected sites. It prints a static-route worksheet: destination LAN, neighboring router address, and hop count in both directions.

## Run it

Python 3.10+, standard library only. No simulator required.

```sh
python topology.py plan.example.json
python topology.py plan.example.json --json
python -B -m unittest -v
```

The example prints three sites, two links and six directional routes. North reaches the West LAN at `10.44.30.0/24` in two hops, via Central's North-facing interface `10.44.250.1`. West reaches North via Central's West-facing interface `10.44.250.5`. An invalid plan exits with status 1 and a diagnostic, without a partial report.

## Optional simulator exercise

1. In a new isolated Packet Tracer project, draw Central, North and West as routers. Add a switch and PC for each LAN. Choose a Central router with three usable interfaces (one LAN and two inter-router connections).
2. Use the example JSON as an address worksheet. Configure each PC with its LAN mask and listed gateway; use the listed interface addresses and /30 masks on the inter-router links. Once interfaces are enabled, check each PC can reach its own gateway first.
3. For each router, use that router's rows to configure static routes to the other two LANs. Test North PC → West PC and West PC → North PC only in the simulator. If the first test fails, check interfaces, both routers' destination routes, and whether the destination PC has a return gateway; comparing only one direction can hide a return-path mistake.
4. In a copy of the JSON, add a North–West link with subnet `10.44.250.8/30`, North `10.44.250.9` and West `10.44.250.10`. Rerun the checker. North–West should now be one hop in both directions. Remove the Central–West link **without** adding this alternate link to a fresh copy; the checker should instead report a disconnected site.

## Scope

The topology is an undirected, unweighted graph. The checker chooses a fewest-hop next hop and breaks ties by alphabetically sorted neighboring site IDs. It does not calculate bandwidth, verify device configuration, predict ICMP results, or distribute routes. It reads one local file and never connects to network devices. No Packet Tracer binary project is included, and the optional simulator exercise was not run as part of the CLI verification. All addresses are synthetic.
