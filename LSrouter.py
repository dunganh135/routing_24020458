####################################################
# LSrouter.py
# Name:TranAnhDung
# HUID:24020458
#####################################################

import heapq
import json
from router import Router
from packet import Packet


class LSrouter(Router):
    """Link state routing protocol implementation."""

    def __init__(self, addr, heartbeat_time):
        Router.__init__(self, addr)  # Initialize base class - DO NOT REMOVE
        self.heartbeat_time = heartbeat_time
        self.last_time = 0

        # port -> (endpoint_addr, cost)
        self.neighbors = {}
        self.seq_num = 0
        # router_addr -> (seq_num, {neighbor_addr: cost})
        self.lsdb = {self.addr: (self.seq_num, {})}
        # dst_addr -> out_port
        self.forwarding_table = {}

    def _get_own_links(self):
        """Build {neighbor_addr: min_cost} from active local links."""
        adj = {}
        for _, (endpoint, cost) in self.neighbors.items():
            if endpoint not in adj or cost < adj[endpoint]:
                adj[endpoint] = cost
        return adj

    def _recompute_forwarding_table(self):
        """Run Dijkstra's algorithm on the LSDB to rebuild the forwarding table."""
        dist = {self.addr: 0}
        first_hop = {}
        pq = [(0, self.addr)]

        while pq:
            d, u = heapq.heappop(pq)
            if d > dist.get(u, float("inf")):
                continue

            entry = self.lsdb.get(u)
            if entry is None:
                continue

            _, adj = entry
            for v, weight in adj.items():
                nd = d + weight
                if nd < dist.get(v, float("inf")):
                    dist[v] = nd
                    first_hop[v] = v if u == self.addr else first_hop[u]
                    heapq.heappush(pq, (nd, v))

        neighbor_port = {}
        neighbor_cost = {}
        for port, (endpoint, cost) in self.neighbors.items():
            if endpoint not in neighbor_cost or cost < neighbor_cost[endpoint]:
                neighbor_port[endpoint] = port
                neighbor_cost[endpoint] = cost

        new_table = {}
        for dst, hop in first_hop.items():
            if hop in neighbor_port:
                new_table[dst] = neighbor_port[hop]

        self.forwarding_table = new_table

    def _send_lsp(self, port, endpoint, origin, seq_num, adj):
        """Send a single LSP to a neighbor on the given port."""
        content = json.dumps({
            "origin": origin,
            "seq_num": seq_num,
            "links": adj,
        })
        pkt = Packet(Packet.ROUTING, self.addr, endpoint, content)
        self.send(port, pkt)

    def _broadcast_own_lsp(self):
        """Broadcast this router's latest LSP to all active neighbors."""
        _, own_links = self.lsdb[self.addr]
        for port, (endpoint, _) in self.neighbors.items():
            self._send_lsp(port, endpoint, self.addr, self.seq_num, own_links)

    def handle_packet(self, port, packet):
        """Process incoming packet."""
        if packet.is_traceroute:
            out_port = self.forwarding_table.get(packet.dst_addr)
            if out_port is not None:
                self.send(out_port, packet)
        else:
            if port not in self.neighbors:
                return

            data = json.loads(packet.content)
            origin = data["origin"]
            seq_num = data["seq_num"]
            adj = data["links"]

            if origin == self.addr:
                return
            if origin in self.lsdb:
                old_seq, _ = self.lsdb[origin]
                if seq_num <= old_seq:
                    return

            self.lsdb[origin] = (seq_num, adj)
            self._recompute_forwarding_table()

            for p, (endpoint, _) in self.neighbors.items():
                if p != port:
                    fwd_pkt = Packet(Packet.ROUTING, self.addr, endpoint, packet.content)
                    self.send(p, fwd_pkt)

    def handle_new_link(self, port, endpoint, cost):
        """Handle new link."""
        self.neighbors[port] = (endpoint, cost)
        self.seq_num += 1
        self.lsdb[self.addr] = (self.seq_num, self._get_own_links())
        self._recompute_forwarding_table()
        self._broadcast_own_lsp()

        for origin, (seq, adj) in self.lsdb.items():
            if origin != self.addr:
                self._send_lsp(port, endpoint, origin, seq, adj)

    def handle_remove_link(self, port):
        """Handle removed link."""
        self.neighbors.pop(port, None)
        self.seq_num += 1
        self.lsdb[self.addr] = (self.seq_num, self._get_own_links())
        self._recompute_forwarding_table()
        self._broadcast_own_lsp()

    def handle_time(self, time_ms):
        """Handle current time."""
        if time_ms - self.last_time >= self.heartbeat_time:
            self.last_time = time_ms
            self.seq_num += 1
            self.lsdb[self.addr] = (self.seq_num, self._get_own_links())
            self._broadcast_own_lsp()

    def __repr__(self):
        """Representation for debugging in the network visualizer."""
        return f"LSrouter(addr={self.addr}, table={self.forwarding_table})"