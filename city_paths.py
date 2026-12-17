"""Shortest city routes with handwritten Dijkstra and A* algorithms."""

import argparse
import csv
import heapq
import json
import math
from pathlib import Path
from statistics import median
from time import perf_counter

import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import Normalize

from download_map import MAP_FILE, ROAD_TYPES

OUTPUT_DIR = Path(__file__).resolve().parent / "output"


def distance_meters(first, second):
    """Straight-line great-circle distance between two (latitude, longitude) pairs."""
    lat1, lon1 = map(math.radians, first)
    lat2, lon2 = map(math.radians, second)
    a = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 2 * 6371000 * math.asin(min(1.0, math.sqrt(a)))


def build_graph(data):
    """Build a directed adjacency list. AI assisted with map parsing and checks."""
    coordinates = {}
    for element in data["elements"]:
        if element["type"] == "node":
            coordinates[element["id"]] = (element["lat"], element["lon"])

    positions = {}
    graph = {}
    south, west, north, east = data["project_bounds"]
    for element in data["elements"]:
        if element["type"] != "way":
            continue
        tags = element.get("tags", {})
        if tags.get("highway") not in ROAD_TYPES:
            continue
        if (tags.get("access") in ("no", "private")
                or tags.get("vehicle") in ("no", "private")
                or tags.get("motor_vehicle") in ("no", "private")):
            continue

        oneway = tags.get("oneway")
        if oneway is None:
            oneway = "yes" if tags.get("junction") == "roundabout" else "no"

        nodes = element["nodes"]
        for index in range(len(nodes) - 1):
            first, second = nodes[index], nodes[index + 1]
            if first == second:
                continue
            lat1, lon1 = coordinates[first]
            lat2, lon2 = coordinates[second]
            # Keep only segments with both ends inside the chosen map area.
            if not (south <= lat1 <= north and west <= lon1 <= east
                    and south <= lat2 <= north and west <= lon2 <= east):
                continue

            positions[first] = coordinates[first]
            positions[second] = coordinates[second]
            graph.setdefault(first, [])
            graph.setdefault(second, [])
            length = distance_meters(coordinates[first], coordinates[second])
            # Preserve direction here so neither search can take an illegal reverse edge.
            if oneway == "-1":
                graph[second].append((first, length))
            else:
                graph[first].append((second, length))
                if oneway not in ("yes", "1", "true"):
                    graph[second].append((first, length))
    return positions, graph


def nearest_vertex(positions, latitude, longitude):
    """Scan for the vertex nearest to a coordinate."""
    if not positions:
        raise ValueError("The map contains no street vertices.")
    closest = None
    best_distance = math.inf
    # A linear scan is clear and sufficient for this map; a quadtree is optional.
    for vertex, position in positions.items():
        distance = distance_meters(position, (latitude, longitude))
        if distance < best_distance:
            closest = vertex
            best_distance = distance
    return closest


def dijkstra(graph, source, target=None):
    """Find shortest distances; an optional target allows an early stop."""
    distances = {vertex: math.inf for vertex in graph}
    previous = {vertex: None for vertex in graph}
    distances[source] = 0
    # heapq supplies the priority queue; the relaxation algorithm is our code.
    queue = [(0, source)]

    while queue:
        current_distance, vertex = heapq.heappop(queue)
        # A shorter distance may have been pushed after this older entry.
        if current_distance > distances[vertex]:
            continue
        # Nonnegative weights make the destination's distance final here.
        # Without a target, keep going to get all distances for the overview.
        if vertex == target:
            break
        for neighbor, length in graph[vertex]:
            candidate = current_distance + length
            if candidate < distances[neighbor]:
                distances[neighbor] = candidate
                previous[neighbor] = vertex
                heapq.heappush(queue, (candidate, neighbor))
    return distances, previous


def astar(graph, positions, source, target):
    """AI assisted with the heuristic, implementation, and verification."""
    distances = {vertex: math.inf for vertex in graph}
    previous = {vertex: None for vertex in graph}
    distances[source] = 0
    # g is distance traveled; h estimates the remaining distance, both in meters.
    # Straight-line distance cannot exceed a route made of these same segments.
    # The triangle inequality also makes this heuristic consistent.
    heuristic = distance_meters(positions[source], positions[target])
    queue = [(heuristic, 0, source)]

    while queue:
        estimate, current_distance, vertex = heapq.heappop(queue)
        if current_distance > distances[vertex]:
            continue
        if vertex == target:
            break
        for neighbor, length in graph[vertex]:
            candidate = current_distance + length
            if candidate < distances[neighbor]:
                distances[neighbor] = candidate
                previous[neighbor] = vertex
                heuristic = distance_meters(positions[neighbor], positions[target])
                heapq.heappush(queue, (candidate + heuristic, candidate, neighbor))
    return distances, previous


def reconstruct_path(previous, source, target):
    """Follow predecessors backward, then reverse to get start-to-end order."""
    path = []
    vertex = target
    while vertex is not None:
        path.append(vertex)
        if vertex == source:
            return path[::-1]
        vertex = previous[vertex]
    # An unreachable destination never received a predecessor.
    return []


def compare_algorithms(graph, positions, source, target, repeats=5):
    """Compare the same route; measure searches without input or drawing time."""
    results = []
    for name in ("Dijkstra", "A*"):
        times = []
        for repeat in range(repeats):
            started = perf_counter()
            if name == "Dijkstra":
                distances, previous = dijkstra(graph, source, target)
            else:
                distances, previous = astar(graph, positions, source, target)
            times.append((perf_counter() - started) * 1000)
        results.append({
            "algorithm": name,
            "distance": distances[target],
            "distances": distances,
            "path": reconstruct_path(previous, source, target),
            # Several runs reduce the effect of a single scheduling delay.
            "runtime_ms": median(times)
        })

    # Different optimal paths can tie; compare lengths with a float tolerance.
    if not math.isclose(results[0]["distance"], results[1]["distance"],
                        rel_tol=1e-9, abs_tol=1e-6):
        raise ValueError("Dijkstra and A* disagree about the shortest distance.")
    return results


def validate_location(location, bounds):
    """Reject invalid or out-of-map coordinates instead of snapping far away."""
    latitude, longitude = location
    south, west, north, east = bounds
    if not (math.isfinite(latitude) and math.isfinite(longitude)):
        raise ValueError("Coordinates must be finite numbers.")
    if not (south <= latitude <= north and west <= longitude <= east):
        raise ValueError(f"Use latitude {south} to {north} and longitude {west} to {east}.")
    return latitude, longitude


def read_location(prompt, bounds):
    """Read one latitude/longitude pair, allowing spaces or a comma."""
    while True:
        try:
            parts = input(prompt).replace(",", " ").split()
            if len(parts) != 2:
                raise ValueError("Enter two numbers: latitude longitude.")
            return validate_location((float(parts[0]), float(parts[1])), bounds)
        except ValueError as error:
            print(error)


def draw_streets(ax, positions, graph, bounds):
    """Use one line collection to draw thousands of segments efficiently."""
    south, west, north, east = bounds
    segments = []
    for vertex, neighbors in graph.items():
        lat1, lon1 = positions[vertex]
        for neighbor, length in neighbors:
            lat2, lon2 = positions[neighbor]
            segments.append([(lon1, lat1), (lon2, lat2)])
    ax.add_collection(LineCollection(segments, colors="0.75", linewidths=0.6))
    ax.set_xlim(west, east)
    ax.set_ylim(south, north)
    ax.set_aspect(1 / math.cos(math.radians((south + north) / 2)))
    ax.ticklabel_format(axis="both", style="plain", useOffset=False)
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")


def draw_map(positions, graph, bounds, source, filename):
    """Draw streets and mark the map center and selected source."""
    south, west, north, east = bounds
    center_lat = (south + north) / 2
    center_lon = (west + east) / 2
    fig, ax = plt.subplots(figsize=(8, 8))
    draw_streets(ax, positions, graph, bounds)
    ax.scatter(center_lon, center_lat, marker="+", color="blue", s=150,
               label="Map center", zorder=3)
    source_lat, source_lon = positions[source]
    ax.scatter(source_lon, source_lat, color="crimson", s=45,
               label="Closest vertex (Dijkstra source)", zorder=4)
    ax.set_title("Downtown Salt Lake City: map-center source")
    ax.legend(loc="upper left", fontsize=8)
    fig.text(0.5, 0.02,
             "© OpenStreetMap contributors | ODbL | openstreetmap.org/copyright",
             ha="center", fontsize=8)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(filename, dpi=150)
    plt.close(fig)


def draw_routes(positions, graph, bounds, source, target, results, filename):
    """Color each route by cumulative distance, using the same scale in both panels."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 7), layout="constrained")
    distance = results[0]["distance"]
    # The two routes have equal lengths. A shared scale makes their colors comparable.
    norm = Normalize(0, max(distance, 1)) if math.isfinite(distance) else Normalize(0, 1)
    for ax, result in zip(axes, results):
        draw_streets(ax, positions, graph, bounds)
        path = result["path"]
        segments, values = [], []
        for first, second in zip(path, path[1:]):
            lat1, lon1 = positions[first]
            lat2, lon2 = positions[second]
            segments.append([(lon1, lat1), (lon2, lat2)])
            # Use the middle of each segment's cumulative distance for its color.
            values.append((result["distances"][first] + result["distances"][second]) / 2)
        if segments:
            route = LineCollection(segments, cmap="viridis", norm=norm,
                                   linewidths=3, zorder=3)
            route.set_array(values)
            ax.add_collection(route)
            fig.colorbar(route, ax=ax, shrink=0.65, label="Distance from start (m)")

        start_lat, start_lon = positions[source]
        end_lat, end_lon = positions[target]
        if source == target:
            ax.scatter(start_lon, start_lat, color="purple", s=65, zorder=4,
                       label="Start = end vertex")
        else:
            ax.scatter(start_lon, start_lat, color="limegreen", edgecolors="black",
                       s=65, zorder=4, label="Start vertex")
            ax.scatter(end_lon, end_lat, color="red", marker="X", s=70,
                       zorder=4, label="End vertex")
        ax.legend(loc="upper left", fontsize=8)
        if not path:
            ax.text(0.5, 0.5, "No directed route exists", transform=ax.transAxes,
                    ha="center", bbox={"facecolor": "white", "alpha": 0.9})
        label = f"{distance:,.1f} m" if math.isfinite(distance) else "unreachable"
        ax.set_title(f"{result['algorithm']}: {label}\nMedian search: {result['runtime_ms']:.3f} ms")
    fig.suptitle("Downtown Salt Lake City: shortest routes between snapped vertices")
    fig.supxlabel("© OpenStreetMap contributors | ODbL | openstreetmap.org/copyright",
                  fontsize=8)
    fig.savefig(filename, dpi=150)
    plt.close(fig)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare Dijkstra and A* city routes.")
    parser.add_argument("--start", nargs=2, type=float, metavar=("LAT", "LON"))
    parser.add_argument("--end", nargs=2, type=float, metavar=("LAT", "LON"))
    args = parser.parse_args(argv)
    if (args.start is None) != (args.end is None):
        parser.error("Supply both --start and --end, or omit both to enter them interactively.")
    if not MAP_FILE.exists():
        raise FileNotFoundError("Run download_map.py first to obtain the city data.")
    with open(MAP_FILE, encoding="utf-8") as file:
        data = json.load(file)
    positions, graph = build_graph(data)
    south, west, north, east = data["project_bounds"]

    try:
        if args.start is None:
            start_location = read_location("Start (latitude longitude): ", data["project_bounds"])
            end_location = read_location("End (latitude longitude): ", data["project_bounds"])
        else:
            start_location = validate_location(args.start, data["project_bounds"])
            end_location = validate_location(args.end, data["project_bounds"])
    except (ValueError, EOFError) as error:
        parser.error(str(error) or "Provide --start and --end when input is unavailable.")

    source = nearest_vertex(positions, *start_location)
    target = nearest_vertex(positions, *end_location)
    results = compare_algorithms(graph, positions, source, target)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    # Keep the required map-center demonstration separate from the user's route.
    center = nearest_vertex(positions, (south + north) / 2, (west + east) / 2)
    distances, previous = dijkstra(graph, center)
    draw_map(positions, graph, data["project_bounds"], center, OUTPUT_DIR / "map.png")
    with open(OUTPUT_DIR / "distances.csv", "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["vertex", "latitude", "longitude", "distance_m", "previous_vertex"])
        for vertex in sorted(graph):
            distance = distances[vertex]
            saved_distance = round(distance, 3) if math.isfinite(distance) else ""
            writer.writerow([vertex, *positions[vertex], saved_distance, previous[vertex]])

    draw_routes(positions, graph, data["project_bounds"], source, target,
                results, OUTPUT_DIR / "routes.png")
    with open(OUTPUT_DIR / "comparison.csv", "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["algorithm", "distance_m", "median_search_ms", "runs", "path_vertices"])
        for result in results:
            distance = result["distance"]
            writer.writerow([result["algorithm"], distance if math.isfinite(distance) else "",
                             result["runtime_ms"], 5, len(result["path"])])
    with open(OUTPUT_DIR / "routes.csv", "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["algorithm", "step", "vertex", "latitude", "longitude", "distance_m"])
        for result in results:
            for step, vertex in enumerate(result["path"]):
                writer.writerow([result["algorithm"], step, vertex, *positions[vertex],
                                 result["distances"][vertex]])

    print("Vertices:", len(graph))
    print("Directed edges:", sum(len(neighbors) for neighbors in graph.values()))
    print("Map-center vertex:", center)
    print("Start vertex:", source, positions[source],
          f"({distance_meters(start_location, positions[source]):.1f} m from input)")
    print("End vertex:", target, positions[target],
          f"({distance_meters(end_location, positions[target]):.1f} m from input)")
    print("Distances follow the directed graph; off-street snapping distances are excluded.")
    for result in results:
        if result["path"]:
            print(f"{result['algorithm']}: {result['distance']:.3f} m, "
                  f"{len(result['path']) - 1} edges, median {result['runtime_ms']:.3f} ms")
        else:
            print(result["algorithm"] + ": no directed route exists between these vertices.")
    print("Saved map.png, distances.csv, routes.png, routes.csv, and comparison.csv in", OUTPUT_DIR)


if __name__ == "__main__":
    main()
