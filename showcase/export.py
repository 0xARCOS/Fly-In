"""Record real WHCA* runs and build the interactive page `docs/index.html`.

Usage: `make showcase` or `python -m showcase.export`.

Nothing here reimplements the algorithm. `TracingPathfinder` inherits from
the real `WhcaPathfinder` and only takes notes: which states A* expands, in
which order, and which moves the reservation table forbids and why.
"""

import base64
import json
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

from fly_in.models.graph import Graph
from fly_in.models.zone import UNLIMITED, Zone
from fly_in.parsing.map_parser import MapParser
from fly_in.pathfinding.reservation_table import ReservationTable
from fly_in.pathfinding.whca import (
    DroneLike,
    SearchNode,
    Step,
    WhcaPathfinder,
)
from fly_in.simulation.drone import Drone
from fly_in.simulation.simulator import Simulator
from fly_in.visualization.palette import Palette

ROOT = Path(__file__).resolve().parent.parent
MAPS = ROOT / "maps" / "oficial_maps"
OUTPUT = ROOT / "docs" / "index.html"

# (file, name shown on the page, subject's turn limit)
SHOWN: Tuple[Tuple[str, str, int], ...] = (
    ("challenger/01_the_impossible_dream.txt", "El sueño imposible", 44),
    ("easy/02_simple_fork.txt", "Bifurcación", 8),
    ("medium/02_circular_loop.txt", "Bucle circular", 15),
    ("medium/03_priority_puzzle.txt", "Prioridades", 12),
    ("hard/01_maze_nightmare.txt", "Laberinto", 30),
    ("hard/02_capacity_hell.txt", "Cuellos de botella", 35),
)

# Why the reservation table forbids a move.
ZONE_FULL, LINK_FULL, HEAD_ON = 0, 1, 2

Json = Dict[str, Any]


class TracingPathfinder(WhcaPathfinder):
    """The real pathfinder, writing down everything it looks at."""

    def __init__(self, sim: Simulator) -> None:
        """Take over from the pathfinder of `sim`, sharing its table."""
        super().__init__(
            sim.graph, sim.heuristic, sim.table, sim.window
        )
        self.index = {name: i for i, name in enumerate(sim.graph.zones)}
        self.searches: List[Json] = []
        self._expanded: List[List[int]] = []
        self._rejected: List[List[Any]] = []
        self._parent_of: Dict[int, int] = {}
        self._ties = 0

    def find_path(self, drone: DroneLike, start_turn: int) -> List[Step]:
        """Search as usual and keep the trace."""
        self._expanded, self._rejected = [], []
        self._parent_of, self._ties = {}, 0
        path = super().find_path(drone, start_turn)
        self.searches.append({
            "s": start_turn,
            "d": drone.id,
            "z": self.index[drone.current_zone.name],
            "x": self._expanded,
            "r": self._rejected,
            "p": [[self.index[step.zone.name], step.arrival_turn, step.cost]
                  for step in path],
        })
        return path

    def _successors(
        self, node: SearchNode, zone: Zone
    ) -> List[Tuple[Zone, int, int]]:
        """Legal successors, noting the expansion and the forbidden moves."""
        result = super()._successors(node, zone)
        number = len(self._expanded)
        self._expanded.append([
            self.index[zone.name], node.turn,
            self._parent_of.get(node.tie, -1), node.f,
        ])
        # find_path numbers the children in this same order.
        for _ in result:
            self._ties += 1
            self._parent_of[self._ties] = number

        allowed = {target.name for target, _, _ in result}
        for connection in self.graph.neighbors(zone):
            target = connection.other_end(zone)
            if target.name in allowed or not target.is_traversable():
                continue
            if self.heuristic.is_reachable(target):
                self._rejected.append([
                    number, self.index[target.name],
                    *self._why_not(zone, target, node.turn),
                ])
        return result

    def _why_not(
        self, frm: Zone, to: Zone, turn: int
    ) -> Tuple[int, List[int]]:
        """Reason the move is forbidden and the drones that cause it."""
        connection = self.graph.connection_between(frm, to)
        cost = to.movement_cost()
        if not self.table.zone_has_room(to, turn + cost):
            return ZONE_FULL, self.table.zone_occupants(to, turn + cost)
        for slot in range(turn, turn + cost):
            if not self.table.link_has_room(connection, slot):
                return LINK_FULL, self.table.link_occupants(connection, slot)
        return HEAD_ON, []


class Showcase:
    """Build the page from the recorded runs."""

    @staticmethod
    def record(path: Path, title: str, target: int) -> Json:
        """Simulate one map and return everything the page draws."""
        nb_drones, graph = MapParser.parse(path.read_text(encoding="utf-8"))
        assert graph.start_hub is not None and graph.end_hub is not None
        sim = Simulator(graph, nb_drones)
        tracer = TracingPathfinder(sim)
        sim.pathfinder = tracer
        turns = len(sim.run())
        return {
            "title": title,
            "drones": nb_drones,
            "turns": turns,
            "target": target,
            "window": sim.window,
            "start": tracer.index[graph.start_hub.name],
            "goal": tracer.index[graph.end_hub.name],
            "zones": [Showcase.zone(zone) for zone in graph.zones.values()],
            "links": Showcase.links(graph, tracer.index),
            "searches": tracer.searches,
            "alone": Showcase.alone(sim, tracer.index),
        }

    @staticmethod
    def zone(zone: Zone) -> Json:
        """One zone; capacity 0 means unlimited."""
        unlimited = zone.max_drones == UNLIMITED
        return {
            "n": zone.name, "x": zone.x, "y": zone.y,
            "k": zone.zone_type.value,
            "c": 0 if unlimited else int(zone.max_drones),
        }

    @staticmethod
    def links(graph: Graph, index: Dict[str, int]) -> List[List[int]]:
        """Every connection once, as [zone, zone, capacity]."""
        found = {
            link.name: [index[link.zone_a.name], index[link.zone_b.name],
                        int(link.max_link_capacity)]
            for zone in graph.zones.values()
            for link in graph.neighbors(zone)
        }
        return list(found.values())

    @staticmethod
    def alone(sim: Simulator, index: Dict[str, int]) -> List[List[int]]:
        """Shortest route of a drone that believes it is alone."""
        assert sim.graph.start_hub is not None
        horizon = 2 * len(sim.graph.zones) + 1
        finder = WhcaPathfinder(
            sim.graph, sim.heuristic, ReservationTable(sim.graph), horizon
        )
        path = finder.find_path(Drone(1, sim.graph.start_hub), 0)
        return [[index[s.zone.name], s.arrival_turn, s.cost] for s in path]

    @staticmethod
    def build(runs: Sequence[Json]) -> str:
        """The template with data and fonts inside: one single file."""
        folder = Path(__file__).resolve().parent
        page = (folder / "template.html").read_text(encoding="utf-8")
        most = max(run["drones"] for run in runs)
        data = {
            "maps": runs,
            "colors": [Palette.drone_color(i) for i in range(1, most + 1)],
        }
        page = page.replace(
            "/*DATA*/null", json.dumps(data, separators=(",", ":"))
        )
        for weight in ("400", "700"):
            font = folder / "fonts" / f"b612-latin-{weight}-normal.woff2"
            encoded = base64.b64encode(font.read_bytes()).decode("ascii")
            page = page.replace(f"FONT_{weight}", encoded)
        return page

    @staticmethod
    def main() -> None:
        """Record every map and write the page."""
        runs = [Showcase.record(MAPS / f, title, target)
                for f, title, target in SHOWN]
        OUTPUT.parent.mkdir(exist_ok=True)
        OUTPUT.write_text(Showcase.build(runs), encoding="utf-8")
        for run in runs:
            states = sum(len(s["x"]) for s in run["searches"])
            print(f"{run['title']:22} {run['turns']:3} turns "
                  f"{len(run['searches']):4} searches {states:6} states")
        print(f"{OUTPUT.relative_to(ROOT)}: "
              f"{OUTPUT.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    Showcase.main()
