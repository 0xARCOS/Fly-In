"""The showcase page must tell the truth about the algorithm."""

from typing import Any, Dict

import pytest

from fly_in.parsing.map_parser import MapParser
from fly_in.simulation.simulator import Simulator
from fly_in.visualization.recorder import ReplayRecorder
from showcase.export import MAPS, SHOWN, Showcase


@pytest.mark.parametrize("file,title,target", SHOWN)
def test_trace_matches_the_real_run(
    file: str, title: str, target: int
) -> None:
    """Following the traced routes gives the simulator's own positions."""
    run = Showcase.record(MAPS / file, title, target)
    nb_drones, graph = MapParser.parse(
        (MAPS / file).read_text(encoding="utf-8")
    )
    sim = Simulator(graph, nb_drones)
    recorder = ReplayRecorder(sim.drones)
    assert len(sim.run(recorder)) == run["turns"] <= target

    where: Dict[int, Dict[int, int]] = {
        drone: {0: run["start"]} for drone in range(1, nb_drones + 1)
    }
    for search in run["searches"]:
        track = where[search["d"]]
        for turn in [t for t in track if t > search["s"]]:
            del track[turn]
        track.update({turn: zone for zone, turn, _ in search["p"]})
    names = [zone["n"] for zone in run["zones"]]
    for turn, frame in enumerate(recorder.positions):
        for drone, position in frame.items():
            if position[0] == "z":
                assert names[where[int(drone)][turn]] == position[1]


def test_parents_and_rejections_are_consistent() -> None:
    """Every expanded state hangs from an earlier, connected one."""
    run: Dict[str, Any] = Showcase.record(MAPS / SHOWN[0][0], "", 44)
    links = {frozenset(link[:2]) for link in run["links"]}
    for search in run["searches"]:
        for number, (zone, turn, parent, _) in enumerate(search["x"]):
            if parent < 0:
                assert (number, zone, turn) == (0, search["z"], search["s"])
                continue
            before = search["x"][parent]
            assert parent < number and before[1] < turn
            assert before[0] == zone or frozenset((before[0], zone)) in links
        for number, target, *_ in search["r"]:
            origin = search["x"][number][0]
            assert frozenset((origin, target)) in links
