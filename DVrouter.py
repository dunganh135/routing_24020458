####################################################
# DVrouter.py
# Name: TranAnhDung
# HUID:24020458
#####################################################

import json
from router import Router
from packet import Packet


class DVrouter(Router):
    """Distance vector routing protocol implementation."""

    INFINITY = 200

    def __init__(self, addr, heartbeat_time):
        Router.__init__(self, addr)  # Initialize base class - DO NOT REMOVE
        self.heartbeat_time = heartbeat_time
        self.last_time = 0

        # port -> (endpoint_addr, cost)
        self.neighbors = {}
        # port -> {dst_addr: cost}
        self.neighbor_dvs = {}
        # dst_addr -> (cost, out_port)
        self.dv = {self.addr: (0, None)}

    def _recompute_dv(self):
        """Recompute own distance vector and forwarding table from scratch."""
        new_dv = {self.addr: (0, None)}

        all_dsts = set(self.dv.keys())
        for _, (endpoint, _) in self.neighbors.items():
            all_dsts.add(endpoint)
        for port, ndv in self.neighbor_dvs.items():
            if port in self.neighbors:
                all_dsts.update(ndv.keys())
        all_dsts.discard(self.addr)

        for dst in all_dsts:
            best_cost = self.INFINITY
            best_port = None

            # Direct link to destination
            for port, (endpoint, link_cost) in self.neighbors.items():
                if endpoint == dst and link_cost < best_cost:
                    best_cost = link_cost
                    best_port = port

            # Paths via neighbors
            for port, (_, link_cost) in self.neighbors.items():
                ndv = self.neighbor_dvs.get(port)
                if ndv is not None and dst in ndv:
                    total_cost = link_cost + ndv[dst]
                    if total_cost < best_cost:
                        best_cost = total_cost
                        best_port = port

            if best_cost < self.INFINITY:
                new_dv[dst] = (best_cost, best_port)
            elif dst in self.dv:
                new_dv[dst] = (self.INFINITY, None)

        changed = new_dv != self.dv
        self.dv = new_dv
        return changed

    def _broadcast_dv(self):
        """Broadcast own distance vector to all neighbors with poisoned reverse."""
        for port, (endpoint, _) in self.neighbors.items():
            dv_to_send = {}
            for dst, (cost, next_port) in self.dv.items():
                if next_port == port and dst != self.addr:
                    dv_to_send[dst] = self.INFINITY
                else:
                    dv_to_send[dst] = cost

            content = json.dumps(dv_to_send)
            pkt = Packet(Packet.ROUTING, self.addr, endpoint, content)
            self.send(port, pkt)

    def handle_packet(self, port, packet):
        """Process incoming packet."""
        if packet.is_traceroute:
            dst = packet.dst_addr
            if dst in self.dv:
                cost, out_port = self.dv[dst]
                if out_port is not None and cost < self.INFINITY:
                    self.send(out_port, packet)
        else:
            if port not in self.neighbors:
                return
            received_dv = json.loads(packet.content)
            self.neighbor_dvs[port] = received_dv
            if self._recompute_dv():
                self._broadcast_dv()

    def handle_new_link(self, port, endpoint, cost):
        """Handle new link."""
        if port in self.neighbors:
            old_endpoint, _ = self.neighbors[port]
            if old_endpoint != endpoint:
                self.neighbor_dvs.pop(port, None)
        self.neighbors[port] = (endpoint, cost)
        self._recompute_dv()
        self._broadcast_dv()

    def handle_remove_link(self, port):
        """Handle removed link."""
        self.neighbors.pop(port, None)
        self.neighbor_dvs.pop(port, None)
        self._recompute_dv()
        self._broadcast_dv()

    def handle_time(self, time_ms):
        """Handle current time."""
        if time_ms - self.last_time >= self.heartbeat_time:
            self.last_time = time_ms
            self._broadcast_dv()

    def __repr__(self):
        """Representation for debugging in the network visualizer."""
        return f"DVrouter(addr={self.addr}, dv={self.dv})"