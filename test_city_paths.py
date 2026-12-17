"""Algorithm, input, real-map, and output checks for the completed project."""

import csv
import json
import math
import random

import pytest

import city_paths
from city_paths import (astar, build_graph, compare_algorithms, dijkstra,
                        distance_meters, nearest_vertex, read_location,
                        reconstruct_path, validate_location)
from download_map import MAP_FILE


def test_distance_units():
    assert distance_meters((0, 0), (0, 0)) == 0
    assert distance_meters((0, 0), (0, 1)) == pytest.approx(111195, abs=1)
    assert distance_meters((40, -111), (41, -112)) == pytest.approx(
        distance_meters((41, -112), (40, -111)))


def test_graph_directions_and_filters():
    data = {"project_bounds": [-1, -1, 1, 1], "elements": [
        {"type": "node", "id": 1, "lat": 0, "lon": 0},
        {"type": "node", "id": 2, "lat": 0, "lon": 0.01},
        {"type": "node", "id": 3, "lat": 0.01, "lon": 0.01},
        {"type": "node", "id": 4, "lat": 0.01, "lon": 0},
        {"type": "node", "id": 5, "lat": 2, "lon": 2},
        {"type": "way", "nodes": [1, 2], "tags": {"highway": "residential", "oneway": "yes"}},
        {"type": "way", "nodes": [2, 3], "tags": {"highway": "residential", "oneway": "-1"}},
        {"type": "way", "nodes": [3, 4], "tags": {"highway": "residential"}},
        {"type": "way", "nodes": [4, 1], "tags": {"highway": "residential", "junction": "roundabout"}},
        {"type": "way", "nodes": [1, 3], "tags": {"highway": "residential", "access": "private"}},
        {"type": "way", "nodes": [1, 4], "tags": {"highway": "footway"}},
        {"type": "way", "nodes": [4, 5], "tags": {"highway": "residential"}}
    ]}
    positions, graph = build_graph(data)
    assert set(positions) == {1, 2, 3, 4}
    assert {node: [end for end, weight in edges] for node, edges in graph.items()} == {
        1: [2], 2: [], 3: [2, 4], 4: [3, 1]
    }
    assert all(weight > 0 for edges in graph.values() for end, weight in edges)
    assert nearest_vertex(positions, 0.009, 0.001) == 4


def test_empty_map():
    with pytest.raises(ValueError):
        nearest_vertex({}, 0, 0)


def test_dijkstra_improves_an_older_distance():
    graph = {0: [(1, 10), (2, 1)], 1: [(3, 1)],
             2: [(1, 1), (3, 10)], 3: [], 4: []}
    distances, previous = dijkstra(graph, 0)
    assert distances == {0: 0, 1: 2, 2: 1, 3: 3, 4: math.inf}
    assert previous == {0: None, 1: 2, 2: 0, 3: 1, 4: None}


def test_equal_routes_and_zero_length_edge():
    graph = {0: [(1, 0), (2, 0)], 1: [(3, 2)], 2: [(3, 2)], 3: []}
    distances, previous = dijkstra(graph, 0)
    assert distances[3] == 2
    assert previous[3] in (1, 2)


def test_real_map_against_bellman_ford():
    if not MAP_FILE.exists():
        pytest.skip("Download the real map before running the integration check.")
    with open(MAP_FILE, encoding="utf-8") as file:
        data = json.load(file)
    positions, graph = build_graph(data)
    south, west, north, east = data["project_bounds"]
    source = nearest_vertex(positions, (south + north) / 2, (west + east) / 2)
    actual, previous = dijkstra(graph, source)

    # Independent relaxation order, without a priority queue.
    expected = {vertex: math.inf for vertex in graph}
    expected[source] = 0
    for iteration in range(len(graph) - 1):
        changed = False
        for vertex, neighbors in graph.items():
            for neighbor, weight in neighbors:
                candidate = expected[vertex] + weight
                if candidate < expected[neighbor]:
                    expected[neighbor] = candidate
                    changed = True
        if not changed:
            break

    assert len(graph) > 1
    for vertex in graph:
        assert actual[vertex] == pytest.approx(expected[vertex])
        if previous[vertex] is not None:
            assert any(end == vertex and actual[previous[vertex]] + weight
                       == pytest.approx(actual[vertex])
                       for end, weight in graph[previous[vertex]])


def test_astar_improvements_and_unreachable_vertex():
    graph = {0: [(1, 10), (2, 1)], 1: [(3, 1)],
             2: [(1, 1), (3, 10)], 3: [], 4: []}
    # A zero heuristic is admissible for these artificial, non-geographic weights.
    positions = {vertex: (0, 0) for vertex in graph}
    distances, previous = astar(graph, positions, 0, 3)
    assert distances[3] == 3
    assert reconstruct_path(previous, 0, 3) == [0, 2, 1, 3]
    distances, previous = astar(graph, positions, 0, 4)
    assert math.isinf(distances[4])
    assert reconstruct_path(previous, 0, 4) == []


def test_same_vertex_and_zero_length_edges():
    graph = {0: [(1, 0)], 1: [(2, 1)], 2: []}
    positions = {vertex: (0, 0) for vertex in graph}
    for target in [0, 1, 2]:
        results = compare_algorithms(graph, positions, 0, target, repeats=1)
        for result in results:
            assert result["distance"] == (1 if target == 2 else 0)
            assert result["path"] == list(range(target + 1))


def test_targeted_dijkstra_stops_after_settling_target():
    graph = {0: [(1, 1), (2, 10)], 1: [], 2: [(3, 1)], 3: []}
    targeted, previous = dijkstra(graph, 0, 1)
    complete, previous_all = dijkstra(graph, 0)
    assert targeted[1] == complete[1] == 1
    assert math.isinf(targeted[3])
    assert complete[3] == 11


def test_astar_on_generated_geographic_graphs():
    rng = random.Random(306)
    for trial in range(20):
        positions = {vertex: (40.75 + rng.random() * 0.02,
                              -111.90 + rng.random() * 0.02) for vertex in range(8)}
        graph = {vertex: [] for vertex in positions}
        for first in graph:
            for second in graph:
                if first != second and rng.random() < 0.25:
                    length = distance_meters(positions[first], positions[second])
                    graph[first].append((second, length))
        for source, target in [(0, 7), (2, 5), (7, 0)]:
            expected, previous = dijkstra(graph, source)
            actual, previous_a = astar(graph, positions, source, target)
            assert actual[target] == pytest.approx(expected[target])


@pytest.mark.parametrize("location", [
    (40.74, -111.89), (40.78, -111.89), (40.76, -111.91),
    (40.76, -111.87), (math.nan, -111.89), (math.inf, -111.89),
    (40.76, -math.inf)
])
def test_invalid_locations(location):
    with pytest.raises(ValueError):
        validate_location(location, (40.75, -111.90, 40.77, -111.875))


def test_location_boundaries_and_interactive_retry(monkeypatch):
    bounds = (40.75, -111.90, 40.77, -111.875)
    assert validate_location((40.75, -111.90), bounds) == (40.75, -111.90)
    answers = iter(["invalid", "nan -111.89", "40.751, -111.89"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    assert read_location("Location: ", bounds) == (40.751, -111.89)


def test_incomplete_cli_arguments():
    with pytest.raises(SystemExit) as error:
        city_paths.main(["--start", "40.752", "-111.897"])
    assert error.value.code == 2


def test_real_map_astar_routes_and_heuristic():
    if not MAP_FILE.exists():
        pytest.skip("Download the map before running the real-data test.")
    with open(MAP_FILE, encoding="utf-8") as file:
        data = json.load(file)
    positions, graph = build_graph(data)
    locations = [(40.752, -111.897), (40.768, -111.878), (40.760, -111.8875)]
    vertices = [nearest_vertex(positions, *location) for location in locations]
    for source, target in [(vertices[0], vertices[1]), (vertices[1], vertices[0]),
                           (vertices[2], vertices[0])]:
        results = compare_algorithms(graph, positions, source, target, repeats=1)
        for result in results:
            path = result["path"]
            if not path:
                assert math.isinf(result["distance"])
                continue
            assert path[0] == source and path[-1] == target
            total = 0
            for first, second in zip(path, path[1:]):
                weights = [weight for end, weight in graph[first] if end == second]
                assert weights
                total += min(weights)
            assert total == pytest.approx(result["distance"])
        # Consistency is the reason stopping when A* pops the goal is safe.
        for first, neighbors in graph.items():
            h_first = distance_meters(positions[first], positions[target])
            for second, weight in neighbors:
                h_second = distance_meters(positions[second], positions[target])
                assert h_first <= weight + h_second + 1e-6


@pytest.mark.parametrize("end, expected_distance", [
    ((0.01, 0.01), "positive"), ((0, 0), "zero"), ((0.02, 0), "unreachable")
])
def test_main_outputs(tmp_path, monkeypatch, end, expected_distance):
    data = {"project_bounds": [-1, -1, 1, 1], "elements": [
        {"type": "node", "id": 1, "lat": 0, "lon": 0},
        {"type": "node", "id": 2, "lat": 0, "lon": 0.01},
        {"type": "node", "id": 3, "lat": 0.01, "lon": 0.01},
        {"type": "node", "id": 4, "lat": 0.02, "lon": 0},
        {"type": "node", "id": 5, "lat": 0.02, "lon": 0.01},
        {"type": "way", "nodes": [1, 2, 3], "tags": {"highway": "residential"}},
        {"type": "way", "nodes": [4, 5], "tags": {"highway": "residential"}}
    ]}
    map_file = tmp_path / "map.json"
    map_file.write_text(json.dumps(data), encoding="utf-8")
    output = tmp_path / "output"
    monkeypatch.setattr(city_paths, "MAP_FILE", map_file)
    monkeypatch.setattr(city_paths, "OUTPUT_DIR", output)
    city_paths.main(["--start", "0", "0", "--end", str(end[0]), str(end[1])])
    for name in ["map.png", "distances.csv", "routes.png", "routes.csv", "comparison.csv"]:
        assert (output / name).stat().st_size > 0
    with open(output / "comparison.csv", newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert [row["algorithm"] for row in rows] == ["Dijkstra", "A*"]
    for row in rows:
        if expected_distance == "unreachable":
            assert row["distance_m"] == "" and row["path_vertices"] == "0"
        elif expected_distance == "zero":
            assert float(row["distance_m"]) == 0 and row["path_vertices"] == "1"
        else:
            assert float(row["distance_m"]) > 0 and row["path_vertices"] == "3"
