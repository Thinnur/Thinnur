from datetime import date
from itertools import accumulate
from xml.etree import ElementTree

from snake import COLUMNS, DAYS, ROWS, arena, public_commits, render


def repo(visibility, count, has_next_page=False):
    return {
        "repository": {"visibility": visibility},
        "contributions": {
            "nodes": [{"occurredAt": "2026-12-05T00:00:00Z", "commitCount": count}],
            "pageInfo": {"hasNextPage": has_next_page},
        },
    }


collection = {
    "totalRepositoriesWithContributedCommits": 3,
    "commitContributionsByRepository": [repo("PUBLIC", 2), repo("PUBLIC", 3), repo("PRIVATE", 90)],
}
assert public_commits(collection) == {date(2026, 12, 5): 5}
for incomplete in (
    dict(collection, totalRepositoriesWithContributedCommits=4),
    dict(collection, commitContributionsByRepository=[repo("PUBLIC", 2, True), repo("PUBLIC", 3), repo("PRIVATE", 90)]),
):
    try:
        public_commits(incomplete)
    except ValueError:
        pass
    else:
        raise AssertionError("A truncated contribution response would undercount commits")

dates = {(0, 0): 5, (3, 1): 7, (COLUMNS - 1, ROWS - 1): 2}
route, walls = arena(dates)
assert dates.keys() <= set(route)
assert all(abs(x - xx) + abs(y - yy) == 1 for (x, y), (xx, yy) in zip(route, route[1:]))
assert all(len(body) == len(set(body)) for body in (route[i:i + 4] for i in range(len(route))))
assert 0 < len(walls) <= 8
assert not walls & {tuple(sorted((a, b))) for a, b in zip(route, route[1:])}
assert any(
    tuple(sorted(((x, y), (2 * x - xx, 2 * y - yy)))) in walls
    for (xx, yy), (x, y) in zip(route, route[1:])
)
counts = [dates.get((x, y), 0) for x in range(COLUMNS) for y in range(ROWS)]
meals = sorted((route.index(point), count) for point, count in dates.items())

svg = ElementTree.fromstring(render(counts, dark=True))
ns = {"s": "http://www.w3.org/2000/svg"}
tiles = svg.findall(".//s:g[@id='calendar']/s:rect", ns)
bricks = svg.findall(".//s:g[@id='walls']/s:rect", ns)
assert len(tiles) == DAYS and all(tile.get("width") == tile.get("height") for tile in tiles)
assert len(bricks) == len(walls)
for brick in bricks:
    x, y, width, height = (float(brick.get(name)) for name in ("x", "y", "width", "height"))
    assert max(width, height) <= 18
    for tile in tiles:
        tx, ty, tw, th = (float(tile.get(name)) for name in ("x", "y", "width", "height"))
        assert x + width <= tx or tx + tw <= x or y + height <= ty or ty + th <= y
scoreboard = svg.find(".//s:g[@id='scores']", ns)
assert [int(node.text) for node in scoreboard.findall("s:text", ns)] == [
    0, *accumulate(count for _, count in meals)
]
score_times = scoreboard.find("s:animateTransform", ns).attrib["keyTimes"].split(";")
snake_times = svg.find(".//s:g[@id='head']/s:animateTransform", ns).attrib["keyTimes"].split(";")
pellet_times = [
    node.attrib["keyTimes"].split(";")[1]
    for node in svg.findall(".//s:rect[@class='pellet']/s:animate", ns)
]
assert score_times[1:-1] == pellet_times
assert pellet_times == [snake_times[step] for step, _ in meals]
assert ElementTree.fromstring(render([0] * DAYS, dark=False)).find(
    ".//s:g[@id='scores']/s:text", ns
).text == "0000"
print("Snake: public commit counts, small walls, collision-free route, and synchronized scoring passed.")
