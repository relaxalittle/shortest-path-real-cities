# Shortest Path in Real Cities

A CMPT 306 Algorithms project comparing Dijkstra's algorithm and A* on a real
downtown Salt Lake City street network. The program accepts two latitude/longitude
locations, finds shortest routes between their nearest street vertices, and
visualizes the routes with colors showing cumulative distance.

![Dijkstra and A* route comparison](output/routes.png)

## Repository contents

| File or folder | Purpose |
|---|---|
| [city_paths.py](city_paths.py) | Graph construction, both search algorithms, coordinate input, route reconstruction, and visualization |
| [download_map.py](download_map.py) | Downloads and caches the selected OpenStreetMap data |
| [requirements.txt](requirements.txt) | Python dependencies |
| [test_city_paths.py](test_city_paths.py) | Algorithm, input-validation, real-data, and output tests |
| [data/salt_lake_city.json](data/salt_lake_city.json) | Supporting map dataset used for the submitted results |
| [output/](output/) | Example maps, route records, distances, and timing results |

The cached dataset and example outputs are included for reproducibility.
Virtual environments, caches, and local editor settings are excluded.

## Setup and execution

Tested with Python 3.13.7. Install Python 3 and run the commands below from the
repository root after cloning or extracting the project. The included map data
allows the program to run without an API request or API key after dependencies
are installed.

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe city_paths.py --start 40.752 -111.897 --end 40.768 -111.878
.\.venv\Scripts\python.exe -m pytest test_city_paths.py -q
```

### macOS or Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python city_paths.py --start 40.752 -111.897 --end 40.768 -111.878
.venv/bin/python -m pytest test_city_paths.py -q
```

Omit the `--start` and `--end` arguments to enter coordinates interactively.
Each location can use spaces or a comma, such as `40.752 -111.897` or
`40.752, -111.897`. Supply both flags when using command-line input.

Coordinates must be finite and within these bounds:

| Boundary | Coordinate |
|---|---|
| South / north latitude | 40.750 / 40.770 |
| West / east longitude | -111.900 / -111.875 |

Invalid interactive input is requested again. Invalid command-line input
produces an error. Each input is snapped to the nearest graph vertex; the
program reports the snapping distance. Route lengths exclude those off-street
distances. If both inputs snap to one vertex, the route length is zero.
An unreachable destination is reported explicitly.

## Data and graph model

The supporting dataset is a small downtown area, rather than the entire city.
It comes from OpenStreetMap through the
[Overpass API](https://wiki.openstreetmap.org/wiki/Overpass_API/Overpass_QL).
The cached JSON retains the server's snapshot metadata, source, and query bounds.

Each retained OSM node is a vertex, including points along curved streets.
Consecutive nodes in a street way form edges weighted by great-circle distance
in meters, calculated with the haversine formula. The graph contains **6,366
vertices and 11,532 directed edges**.

An adjacency list stores `(neighbor_id, distance_meters)` pairs. Basic one-way
tags, reversed one-way roads, and implied one-way roundabouts determine edge
direction. Selected street types and access filters are defined in the code.
Segments are retained only when both ends are inside the bounding box.

If the cached dataset is absent, run `download_map.py` with the same Python
interpreter used above. It reuses the dataset when the file already exists.
To download another area, change the bounds and area label in that script,
move the previous cached file aside, and download again. The plot titles
currently also name Salt Lake City.

## Algorithms and technical choices

- **Dijkstra:** uses a min-heap to select the smallest known distance from the
  source and relaxes outgoing edges. For a two-location search, it stops when
  the destination's current best entry is removed from the heap. Without a
  destination, it computes all reachable source distances.
- **A*:** uses the same graph and weights, prioritizing `f = g + h`, where
  `g` is distance traveled and `h` is great-circle distance to the destination.
  Both terms use meters. The triangle inequality makes this heuristic
  consistent and admissible for the graph's distance weights.
- **Priority queue:** Python's `heapq` supplies the min-heap; both search
  algorithms are implemented directly. Outdated heap entries are skipped
  after a shorter distance has been recorded.
- **Nearest vertex:** a linear scan is sufficient for this map size and keeps
  coordinate-to-vertex selection straightforward.
- **Route reconstruction:** predecessor records are followed backward and
  reversed. Different optimal paths may tie, so comparisons use distances
  with a floating-point tolerance.
- **Visualization:** Matplotlib line collections draw the streets and route
  segments. The route colors represent cumulative distance from the start,
  using the same scale for both algorithms.

With this lazy min-heap implementation and a consistent A* heuristic, both
searches have an `O((V + E) log(V + E))` worst-case time bound and
`O(V + E)` extra space, including heap entries. Nearest-vertex selection takes
`O(V)` time. Route reconstruction takes `O(L)` time and space for a route
containing `L` vertices.

## Example results and outputs

For start `(40.752, -111.897)` and end `(40.768, -111.878)`, the saved results are:

| Algorithm | Route distance | Edges | Median search time |
|---|---:|---:|---:|
| Dijkstra | 3,393.373 m | 201 | 13.325 ms |
| A* | 3,393.373 m | 201 | 25.147 ms |

Timings are medians of five searches on the same graph and snapped endpoints.
They exclude loading, snapping, reconstruction, plotting, and file writing.
These are observations for one local example, not a general performance
ranking. A* is not guaranteed to be faster, and this experiment does not
isolate the cause of the timing difference. Rerunning the program updates
the output files and timing values.

| Output | Description |
|---|---|
| [map.png](output/map.png) | Map center and its closest vertex, used as the overview source |
| [distances.csv](output/distances.csv) | All-source Dijkstra distances and predecessors from the overview source |
| [routes.png](output/routes.png) | Side-by-side route visualization, start/end markers, and distance color scales |
| [routes.csv](output/routes.csv) | Ordered route vertices, coordinates, and cumulative distances |
| [comparison.csv](output/comparison.csv) | Distance, median search time, repetition count, and route vertex count |

The example's inputs snap approximately 6.1 m and 7.0 m to their respective
street vertices. The overview's center source reaches 6,186 of the 6,366
vertices; unreachable vertices retain blank distances in the exported table.

Every run replaces the five outputs. If no route exists, the new image says
so, the route CSV has no route rows, and the comparison distance is blank.
A zero-length route contains one vertex. Images are saved without opening a
graphical window.

## Verification

The test suite contains **23 tests**, including parameterized cases. It covers:

- Distance units, graph directions, access filtering, and boundary clipping.
- Empty maps, improved heap entries, equal-cost alternatives, zero-length
  edges, and unreachable destinations.
- A* versus Dijkstra on 60 generated graph/source/target cases.
- Real-map Dijkstra distances checked against an independent Bellman-Ford
  calculation.
- Real-map route validity, summed route weights, agreement between both
  algorithms, and heuristic consistency.
- Coordinate validation, interactive input retries, and incomplete flags.
- All output files for successful, same-vertex, and unreachable trips.

## Limitations

- Routes are shortest within the selected map graph. They cannot leave the
  bounding box, and boundary clipping can affect connectivity.
- Input uses coordinates; address geocoding is not included.
- The road model does not include full turn restrictions, conditional access,
  traffic, or travel times.
- Changing edge weights to travel time would require a different A* heuristic.
- The optional larger-map studies, alternative priority-queue implementations,
  and quadtree optimization are not included.

## Sources and acknowledgments

- Project adapted from the
  [BRIDGES shortest-path assignment](https://bridgesuncc.github.io/assignments/data//9-ShortestPathOSM/README.html).
- Map data: © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright),
  available under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/).
  Attribution also appears on the generated maps.
- Data-query and direction-tag references:
  [Overpass QL](https://wiki.openstreetmap.org/wiki/Overpass_API/Overpass_QL) and
  [OSM one-way tags](https://wiki.openstreetmap.org/wiki/Key:oneway).
- Visualization references:
  [Matplotlib LineCollection](https://matplotlib.org/stable/gallery/shapes_and_collections/line_collection.html)
  and [Normalize](https://matplotlib.org/stable/api/_as_gen/matplotlib.colors.Normalize.html).

AI assistance was used for parts of implementation, data-source research,
explanation, and testing.
