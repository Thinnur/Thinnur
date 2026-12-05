import argparse
from collections import Counter, deque
from datetime import date, datetime, time, timedelta, timezone
import json
from pathlib import Path
import subprocess


COLUMNS = 52
ROWS = 7
DAYS = COLUMNS * ROWS
# GitHub reports one commit count per date and repository.
# https://docs.github.com/en/graphql/reference/users#object-createdcommitcontribution
COMMITS_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalRepositoriesWithContributedCommits
      commitContributionsByRepository(maxRepositories: 100) {
        repository { visibility }
        contributions(first: 100) {
          nodes { occurredAt commitCount }
          pageInfo { hasNextPage }
        }
      }
    }
  }
}
"""


def public_commits(collection):
    repos = collection["commitContributionsByRepository"]
    if len(repos) != collection["totalRepositoriesWithContributedCommits"]:
        raise ValueError("GitHub returned an incomplete list of repositories")

    daily = Counter()
    for repo in repos:
        if repo["repository"]["visibility"] != "PUBLIC":
            continue
        contributions = repo["contributions"]
        if contributions["pageInfo"]["hasNextPage"]:
            raise ValueError("GitHub returned an incomplete list of commit days")
        for node in contributions["nodes"]:
            count = node["commitCount"]
            if type(count) is not int or count < 0:
                raise ValueError("GitHub returned an invalid commit count")
            daily[date.fromisoformat(node["occurredAt"][:10])] += count
    return daily


def path_to(start, targets, walls):
    # ponytail: Four segments on a square grid only need a no-reverse rule.
    # Track the full body if the Snake grows beyond four segments.
    queue = deque([start])
    parent = {start: None}
    while queue:
        step = queue.popleft()
        (xx, yy), (x, y) = step
        if (x, y) in targets:
            path = []
            while parent[step] is not None:
                path.append(step[1])
                step = parent[step]
            return path[::-1]

        dx, dy = x - xx, y - yy
        for vx, vy in ((dx, dy), (-dy, dx), (dy, -dx)):
            next_point = (x + vx, y + vy)
            if not (0 <= next_point[0] < COLUMNS and 0 <= next_point[1] < ROWS):
                continue
            edge = tuple(sorted(((x, y), next_point)))
            next_step = ((x, y), next_point)
            if edge not in walls and next_step not in parent:
                parent[next_step] = step
                queue.append(next_step)
    raise ValueError("The Snake cannot reach a contribution tile")


def arena(dates):
    walls = {
        ((7, 3), (8, 3)), ((16, 4), (16, 5)), ((23, 2), (24, 2)),
        ((33, 3), (33, 4)), ((37, 5), (38, 5)), ((COLUMNS - 6, 3), (COLUMNS - 5, 3)),
    }
    entry = (COLUMNS, 3)
    route = [entry] + path_to(((COLUMNS + 1, 3), entry), {(COLUMNS - 10, 3)}, walls)
    remaining = {point for point, count in dates.items() if count} - set(route)
    while remaining:
        path = path_to(tuple(route[-2:]), remaining, walls)
        route.extend(path)
        remaining.difference_update(path)
    return route, walls


def render(counts, dark):
    if len(counts) != DAYS:
        raise ValueError(f"Expected {DAYS} daily commit counts")

    if dark:
        frame, screen, edge, ink, muted, brick, mortar = (
            "#0d1117", "#161b22", "#30363d", "#f0f6fc", "#a4afba", "#cc8e57", "#f0b884"
        )
        levels = ("#252c35", "#0e4429", "#006d32", "#26a641", "#39d353")
    else:
        frame, screen, edge, ink, muted, brick, mortar = (
            "#ffffff", "#f6f8fa", "#d0d7de", "#24292f", "#57606a", "#9d613c", "#e8ad80"
        )
        levels = ("#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39")

    def center(point):
        x, y = point
        return 35 + 14 * x, 91 + 14 * y

    dates = {(column, row): counts[column * ROWS + row] for column in range(COLUMNS) for row in range(ROWS)}
    route, walls = arena(dates)
    positions = [center(point) for point in route]
    speed = min(135, max(36, 14000 // len(route)))
    elapsed = [0, *(500 + speed * i for i in range(len(route) - 1))]
    duration = elapsed[-1] + 1600
    timeline = [f"{ms / duration:.6f}" for ms in elapsed] + ["1"]

    def animate(attribute, values, times=timeline, transform=None):
        tag = "animateTransform" if transform else "animate"
        kind = f' type="{transform}"' if transform else ""
        return (
            f'<{tag} attributeName="{attribute}"{kind} calcMode="discrete" dur="{duration}ms" '
            f'keyTimes="{";".join(times)}" values="{";".join(values)}" repeatCount="indefinite"/>'
        )

    def score_text(value, offset=0):
        digits = f"{value:04d}"
        font_size = min(28, 200 // len(digits))
        return f'<text x="744" y="{56 + offset}" text-anchor="end" font-size="{font_size}" font-weight="bold">{digits}</text>'

    def tile(x, y, color):
        return f'x="{x - 5}" y="{y - 5}" width="10" height="10" rx="2" fill="{color}"'

    food = []
    still_food = []
    scores = [0]
    score_times = ["0"]
    peak = max(counts)
    eaten = set()
    for point, (x, y), time in zip(route, positions, timeline):
        count = dates.get(point, 0)
        if not count or point in eaten:
            continue
        eaten.add(point)
        color = levels[(4 * count + peak - 1) // peak]
        rect = f'<rect class="pellet" {tile(x, y, color)}'
        food.append(f'{rect}>{animate("visibility", ["visible", "hidden", "hidden"], ["0", time, "1"])}</rect>')
        still_food.append(f"{rect}/>")
        scores.append(scores[-1] + count)
        score_times.append(time)

    score_strip = "".join(score_text(score, 48 * i) for i, score in enumerate(scores))
    score_offsets = [f"0 {-48 * i}" for i in range(len(scores))]
    score_motion = animate("transform", score_offsets + [score_offsets[-1]], score_times + ["1"], "translate")

    tracks = [f"{x} {y}" for x, y in positions]
    body_frames = []
    for i in range(len(route)):
        body = [positions[max(0, i - offset)] for offset in (3, 2, 1, 0)]
        body_frames.append(" ".join(f"{x},{y}" for x, y in body))
    directions = {(1, 0): "0", (0, 1): "90", (-1, 0): "180", (0, -1): "270"}
    angles = ["180"] + [directions[x - xx, y - yy] for (xx, yy), (x, y) in zip(route, route[1:])]

    squares = "".join(f'<rect {tile(x, y, levels[0])}/>' for x, y in map(center, dates))
    bricks = []
    for first, second in sorted(walls):
        (x, y), (xx, yy) = center(first), center(second)
        width, height = (3, 10) if x != xx else (10, 3)
        bricks.append(f'<rect x="{(x + xx - width) / 2}" y="{(y + yy - height) / 2}" width="{width}" height="{height}"/>')

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="784" height="210" viewBox="0 0 784 210" role="img" aria-labelledby="title desc">
  <title id="title">Commit Snake</title>
  <desc id="desc">Snake dodges small brick walls between contribution tiles. The grid contains {scores[-1]} public commits counted by GitHub, worth one point each.</desc>
  <style>
    .still {{ display: none; }}
    @media (prefers-reduced-motion: reduce) {{
      .motion {{ display: none; }}
      .still {{ display: inline; }}
    }}
  </style>
  <defs>
    <pattern id="bricks" width="5" height="5" patternUnits="userSpaceOnUse">
      <rect width="5" height="5" fill="{brick}"/>
      <path d="M0 0H5M0 0V5" stroke="{mortar}" stroke-width="1"/>
    </pattern>
    <clipPath id="score-window"><rect x="615" y="33" width="140" height="29"/></clipPath>
  </defs>
  <rect width="784" height="210" rx="9" fill="{frame}"/>
  <rect x=".5" y=".5" width="783" height="209" rx="9" fill="none" stroke="{edge}"/>
  <g font-family="monospace" fill="{ink}">
    <text x="25" y="37" font-size="26" font-weight="bold" letter-spacing="2">COMMIT SNAKE</text>
    <text x="27" y="59" font-size="15" letter-spacing="1" fill="{muted}">{COLUMNS} WEEKS OF PUBLIC COMMITS</text>
    <rect x="616" y="12" width="144" height="55" rx="5" fill="{screen}" stroke="{edge}"/>
    <text x="628" y="31" font-size="14" fill="{muted}">SCORE</text>
    <g class="motion" clip-path="url(#score-window)">
      <g id="scores">{score_strip}{score_motion}</g>
    </g>
    <g class="still">{score_text(scores[-1])}</g>
    <g id="calendar">{squares}</g>
    <g id="walls" fill="url(#bricks)">{"".join(bricks)}</g>
    <g class="still">{"".join(still_food)}</g>
    <g class="motion">
      {"".join(food)}
      <polyline points="{body_frames[0]}" fill="none" stroke="{ink}" stroke-width="7" stroke-linecap="square" stroke-linejoin="miter">
        {animate("points", body_frames + [body_frames[-1]])}
      </polyline>
      <g id="head" transform="translate({tracks[0]})">
        {animate("transform", tracks + [tracks[-1]], transform="translate")}
        <g>
          {animate("transform", angles + [angles[-1]], transform="rotate")}
          <rect x="-5" y="-5" width="10" height="10" rx="1"/>
          <path d="M1 -3h2v2H1zM1 1h2v2H1z" fill="{screen}"/>
        </g>
      </g>
    </g>
    <text x="27" y="198" font-size="14" letter-spacing="1" fill="{muted}">1 COMMIT = 1 POINT</text>
  </g>
</svg>
"""


def main():
    parser = argparse.ArgumentParser(description="Render the public commit Snake in two themes.")
    parser.add_argument("login")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    now = datetime.now(timezone.utc).replace(microsecond=0)
    weekday = (now.weekday() + 1) % ROWS
    start = now.date() - timedelta(days=(COLUMNS - 1) * ROWS + weekday)
    daily = Counter()
    for offset in range(0, DAYS, 91):
        first = start + timedelta(days=offset)
        next_window = datetime.combine(first + timedelta(days=91), time.min, timezone.utc)
        last = min(now, next_window - timedelta(seconds=1))
        payload = json.loads(subprocess.check_output([
            "gh", "api", "--hostname", "github.com", "graphql",
            "-f", f"query={COMMITS_QUERY}", "-f", f"login={args.login}",
            "-f", f"from={first}T00:00:00Z", "-f", f"to={last.isoformat()}",
        ]))
        daily.update(public_commits(payload["data"]["user"]["contributionsCollection"]))
    counts = [daily[start + timedelta(days=i)] for i in range(DAYS)]
    args.output.mkdir(parents=True, exist_ok=True)
    for dark, suffix in [(False, ""), (True, "-dark")]:
        artwork = args.output / f"github-contribution-grid-snake{suffix}.svg"
        artwork.write_text(render(counts, dark), encoding="utf-8")
    print(f"Generated Snake with {sum(counts)} public commit points across {DAYS} days.")


if __name__ == "__main__":
    main()
