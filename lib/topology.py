from mininet.topo import Topo


class Topology(Topo):

    def build(self):

        border = [
            self.addHost(f"border{i}")
            for i in range(1, 5)
        ]

        core = [
            self.addHost(f"core{i}")
            for i in range(1, 4)
        ]

        aggregator = self.addHost("agg", stp=True)


        edge_router = self.addHost("edge", stp=True)
        internal_net = self.addHost("internal", ip="10.0.0.10/24")

        self.addLink(border[0], core[0])

        self.addLink(border[1], core[0])
        self.addLink(border[1], core[1])

        self.addLink(border[2], core[1])
        self.addLink(border[2], core[2])

        self.addLink(border[3], core[2])

        for switch in core:
            self.addLink(switch, edge_router)

        for switch in border + core:
            self.addLink(aggregator, switch)

        self.addLink(edge_router, internal_net)


# Mininet's `--topo` loader looks for this mapping.
topos = {
    "carpetbombing": lambda: Topology(),
}
