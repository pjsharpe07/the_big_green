"""Draws the charts a model asks for with the make_chart tool.

The model only picks a chart type and says which columns go where. Everything about
how a chart looks is decided here, so charts are consistent whichever model is used.
Problems raise ChartError with a message that tells the model how to fix them.
"""

import re
import statistics
import textwrap
from dataclasses import dataclass, field, fields

import altair as alt

from chatbot.warehouse import QueryResult

CHART_TYPES = ["bar", "line", "scatter", "histogram", "box", "heatmap"]
REFERENCES = ["average", "diagonal"]
MAX_CHART_ROWS = 2000
MAX_BARS = 40
MAX_SCATTER_COLORS = 3  # more than this can't be told apart when dots mix
MAX_LABELLED_POINTS = 20
CHROME_HEIGHT = 95  # Streamlit counts title, legend and axis in a chart's height


class ChartError(Exception):
    """The chart can't be drawn. The message is written for the model."""


@dataclass
class ChartRequest:
    chart_type: str
    title: str
    x: str
    y: str | None = None
    color: str | None = None
    label: str | None = None
    value: str | None = None
    highlight: list[str] = field(default_factory=list)
    reference: str | None = None
    stacked: bool = False
    x_title: str | None = None
    y_title: str | None = None

    @classmethod
    def from_arguments(cls, arguments: dict) -> "ChartRequest":
        """Models often send null or "" for things they mean to leave out."""
        names = {f.name for f in fields(cls)}
        given = {k: v for k, v in arguments.items() if k in names and v}
        missing = [k for k in ("chart_type", "title", "x") if k not in given]
        if missing:
            raise ChartError(f"Missing: {', '.join(missing)}.")
        highlight = given.get("highlight", [])
        if not isinstance(highlight, list):
            highlight = [highlight]
        given["highlight"] = [str(name) for name in highlight]
        given["stacked"] = str(given.get("stacked", "")).lower() == "true"
        for name in names - {"highlight", "stacked"}:
            if name in given:
                given[name] = str(given[name])
        return cls(**given)


@dataclass(frozen=True)
class Theme:
    series: list[str]  # this order keeps neighbours apart for colorblind readers
    ramp: list[str]  # low to high
    middle: str  # zero, on a scale that goes both ways
    negative: str
    surface: str
    text: str
    muted_text: str
    grid: str
    faded: str  # marks that are only there for context


LIGHT = Theme(
    series=[
        "#257de0",
        "#f47230",
        "#00b894",
        "#f2a600",
        "#ee7fac",
        "#008a17",
        "#6a4ce2",
        "#ec4647",
    ],
    ramp=["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"],
    middle="#efefef",
    negative="#ec4647",
    surface="#ffffff",
    text="#191919",
    muted_text="#666666",
    grid="#e7e7e7",
    faded="#c2c2c2",
)
DARK = Theme(
    series=[
        "#338ced",
        "#e76624",
        "#00a888",
        "#d28e05",
        "#e24d8b",
        "#0aac23",
        "#9887ef",
        "#eb6263",
    ],
    ramp=["#0e3d7e", "#1b64be", "#338ced", "#84b9f3", "#cce3fd"],
    middle="#383838",
    negative="#eb6263",
    surface="#0e1117",
    text="#efefef",
    muted_text="#9c9c9c",
    grid="#303030",
    faded="#575757",
)


def build_chart(
    request: ChartRequest, result: QueryResult, dark: bool = False
) -> alt.TopLevelMixin:
    if request.chart_type not in CHART_TYPES:
        raise ChartError(f"chart_type must be one of: {', '.join(CHART_TYPES)}.")
    if request.reference and request.reference not in REFERENCES:
        raise ChartError(f"reference must be one of: {', '.join(REFERENCES)}.")
    if request.reference == "diagonal" and request.chart_type != "scatter":
        raise ChartError("The diagonal reference only works on a scatter chart.")
    if result.truncated:
        raise ChartError(
            f"The query returns more than {len(result.rows)} rows. Filter or "
            "aggregate it."
        )
    theme = DARK if dark else LIGHT
    draw = {
        "bar": _bar,
        "line": _line,
        "scatter": _scatter,
        "histogram": _histogram,
        "box": _box,
        "heatmap": _heatmap,
    }[request.chart_type]
    chart = draw(_Plot(request, result, theme))
    return (
        chart.properties(
            title=textwrap.wrap(request.title, 70),
            background="transparent",
            height=chart.height + CHROME_HEIGHT,
        )
        .configure(font='"Source Sans", "Segoe UI", sans-serif')
        .configure_title(anchor="start", color=theme.text, fontSize=15, offset=14)
        .configure_view(stroke=None)
        .configure_axis(
            gridColor=theme.grid,
            domainColor=theme.faded,
            ticks=False,
            labelColor=theme.muted_text,
            titleColor=theme.muted_text,
            titleFontWeight="normal",
            labelPadding=6,
            labelFontSize=12,
            titleFontSize=12,
        )
        .configure_legend(
            orient="top",
            title=None,
            labelColor=theme.muted_text,
            titleColor=theme.muted_text,
            labelFontSize=12,
            labelLimit=260,
            symbolType="circle",
        )
    )


class _Plot:
    """The rows for one chart, with columns renamed to the role they play.

    Fixed names (x, y, ...) mean no column name can clash with chart syntax.
    """

    def __init__(self, request: ChartRequest, result: QueryResult, theme: Theme):
        self.request = request
        self.theme = theme
        roles = ["x"] if request.chart_type == "histogram" else ["x", "y"]
        if request.chart_type == "heatmap":
            roles.append("value")
        for role in roles:
            if not getattr(request, role):
                raise ChartError(f"A {request.chart_type} chart needs `{role}`.")
        roles += [r for r in ("color", "label") if getattr(request, r)]
        positions = {name.lower(): i for i, name in enumerate(result.columns)}
        for role in roles:
            column = getattr(request, role)
            if column.lower() not in positions:
                raise ChartError(
                    f"The query has no column {column} (used for `{role}`). "
                    f"Its columns: {', '.join(result.columns)}."
                )
        self.names = {role: getattr(request, role) for role in roles}
        rows = [
            {role: row[positions[name.lower()]] for role, name in self.names.items()}
            for row in result.rows
        ]
        # A gap in a line is meaningful; elsewhere an empty value has no place.
        needed = [
            r
            for r in ("x", "y", "value")
            if r in roles and not (r == "y" and request.chart_type == "line")
        ]
        self.rows = [r for r in rows if all(r[role] is not None for role in needed)]
        if not self.rows or ("y" in roles and not self.values("y")):
            raise ChartError("The query returned no rows that can be plotted.")
        if "color" in roles:
            for row in self.rows:
                row["color"] = "Unknown" if row["color"] is None else str(row["color"])

    def values(self, role: str) -> list:
        return [r[role] for r in self.rows if r.get(role) is not None]

    def distinct(self, role: str) -> list:
        return list(dict.fromkeys(self.values(role)))

    def is_number(self, role: str) -> bool:
        return all(
            isinstance(v, (int, float)) and not isinstance(v, bool)
            for v in self.values(role)
        )

    def is_whole(self, role: str) -> bool:
        return all(isinstance(v, int) for v in self.values(role))

    def require_number(self, *roles: str) -> None:
        for role in roles:
            if not self.is_number(role):
                raise ChartError(
                    f"`{role}` must be a numeric column for a "
                    f"{self.request.chart_type} chart; {self.names[role]} isn't."
                )

    def require_unique(self, *roles: str) -> None:
        """Marks with the same position would hide each other."""
        roles = [r for r in roles if r in self.names]
        seen = set()
        for row in self.rows:
            key = tuple(row[r] for r in roles)
            if key in seen:
                columns = ", ".join(self.names[r] for r in roles)
                raise ChartError(
                    f"More than one row has the same {columns} ({key}). Aggregate "
                    "so there is one row for each, or add a `color` column that "
                    "separates them."
                )
            seen.add(key)

    def title(self, role: str) -> str:
        given = getattr(self.request, f"{role}_title", None)
        return given or self.names[role].replace("_", " ").capitalize()

    def highlighted(self, role: str) -> list:
        """The values of `role` to highlight, matched without case."""
        found = {str(v).lower(): v for v in self.distinct(role)}
        missing = [n for n in self.request.highlight if n.lower() not in found]
        if missing:
            raise ChartError(
                f"Can't highlight {', '.join(missing)}: not in {self.names[role]}. "
                "Use the exact values the query returns."
            )
        return [found[n.lower()] for n in self.request.highlight]

    def tooltip(self, *roles: str) -> list[alt.Tooltip]:
        tips = []
        for role in roles:
            if role not in self.names:
                continue
            tip = {"title": self.title(role)}
            if self.is_number(role):
                tip["type"] = "quantitative"
                tip["format"] = "d" if self.is_whole(role) else ",.3~f"
            else:
                tip["type"] = "nominal"
            tips.append(alt.Tooltip(field=role, **tip))
        return tips

    def color(self, limit: int | None = None):
        """One color for each value of the color column, or one for everything."""
        if "color" not in self.names:
            return alt.value(self.theme.series[0])
        domain = self.distinct("color")
        limit = limit or len(self.theme.series)
        if len(domain) > limit:
            raise ChartError(
                f"`color` has {len(domain)} values, and at most {limit} can be told "
                f"apart on a {self.request.chart_type} chart. Filter or group them, "
                "or use `highlight` to pick out a few."
            )
        return _color_scale(domain, self.theme)

    def categories(self) -> tuple[list, bool, dict]:
        """The x values of a bar or box chart, whether they run left to right, and
        the settings of their axis.

        Names read best down the side; seasons and other numbers along the bottom.
        """
        found = self.distinct("x")
        if len(found) > MAX_BARS:
            raise ChartError(
                f"That's {len(found)} groups on the x axis; the most is {MAX_BARS}. "
                "Filter them, or use a histogram or scatter chart."
            )
        upright = self.is_number("x")
        return (
            found,
            upright,
            {
                "field": "x",
                "type": "ordinal",
                "sort": "ascending" if upright else found,
                "title": self.title("x") if upright else None,
                "axis": alt.Axis(
                    labelAngle=0, grid=False, labelLimit=220, labelOverlap=True
                ),
            },
        )


def _data(rows: list[dict]) -> alt.InlineData:
    return alt.InlineData(values=rows)


def _color_scale(domain: list, theme: Theme, legend: bool = False) -> alt.Color:
    return alt.Color(
        field="color",
        type="nominal",
        scale=alt.Scale(domain=domain, range=theme.series[: len(domain)]),
        legend=alt.Legend() if legend or len(domain) > 1 else None,
    )


def _place_labels(rows: list[dict], chosen: list) -> list[dict]:
    """Pick a side of each dot for its name, so names don't cover each other.

    Works on an estimate of the drawn size. A name with no free spot is left to the
    tooltip. If names are `chosen`, only those are placed, and always.
    """
    width, height, letter, radius = 640, 340, 6, 6

    def pixels(role, size):
        values = [r[role] for r in rows]
        low, span = min(values), (max(values) - min(values)) or 1
        return [16 + (v - low) / span * (size - 32) for v in values]

    dots = list(zip(pixels("x", width), [height - y for y in pixels("y", height)]))
    named = [
        (row, dot)
        for row, dot in zip(rows, dots)
        if row["label"] is not None and (not chosen or row["label"] in chosen)
    ]
    taken = [(x - radius, y - radius, x + radius, y + radius) for _, (x, y) in named]
    sides = [("center", 0, -13), ("left", 10, 0), ("right", -10, 0), ("center", 0, 14)]
    placed = []
    for row, (x, y) in named:
        long = letter * len(str(row["label"]))
        spot = None
        for align, dx, dy in sides:
            left = x + dx - {"center": long / 2, "left": 0, "right": long}[align]
            box = (left, y + dy - 6, left + long, y + dy + 6)
            clear = all(
                box[2] <= t[0] or box[0] >= t[2] or box[3] <= t[1] or box[1] >= t[3]
                for t in taken
            )
            if clear and box[0] >= 0 and box[2] <= width:
                spot = {"align": align, "dx": dx, "dy": dy}
                taken.append(box)
                break
        if spot is None and chosen:
            side = "right" if x > width / 2 else "left"
            spot = {"align": side, "dx": -10 if side == "right" else 10, "dy": 0}
        if spot:
            placed.append(row | spot)
    return placed


def _average_line(plot: _Plot, role: str, channel: str, encoding) -> alt.LayerChart:
    """A dashed line across the plot, labelled with its value."""
    values = plot.values(role)
    mean = sum(values) / len(values)
    base = alt.Chart(_data([{role: mean, "text": f"Average shown: {mean:,.2f}"}]))
    rule = base.mark_rule(
        strokeDash=[6, 4], strokeWidth=1.5, color=plot.theme.muted_text
    ).encode(**{channel: encoding})
    if channel == "x":
        mark = {"align": "left", "dx": 4, "dy": -6}
        other = {"y": alt.value(0)}
    else:
        mark = {"align": "right", "dy": -7}
        other = {"x": alt.value("width")}
    text = base.mark_text(color=plot.theme.muted_text, fontSize=11, **mark).encode(
        text=alt.Text(field="text", type="nominal"), **{channel: encoding}, **other
    )
    return rule + text


def _bar(plot: _Plot):
    plot.require_number("y")
    plot.require_unique("x", "color")
    request, theme = plot.request, plot.theme
    categories, upright, category = plot.categories()
    several = "color" in plot.names
    if request.reference and several:
        raise ChartError("An average line needs a bar chart without `color`.")
    if several and request.highlight:
        raise ChartError("On a bar chart use `color` or `highlight`, not both.")
    if several and request.stacked and min(plot.values("y")) < 0:
        raise ChartError("Negative values can't be stacked. Set stacked to false.")

    color = plot.color()
    chosen = plot.highlighted("x")
    series = plot.distinct("color") if several else []
    for row in plot.rows:
        row["order"] = series.index(row["color"]) if several else 0
        row["faded"] = bool(chosen) and row["x"] not in chosen
    if chosen:
        color = alt.condition(
            "datum.faded", alt.value(theme.faded), alt.value(theme.series[0])
        )

    grouped = several and not request.stacked
    thickness = {} if upright and len(categories) > 20 else {"size": 20}
    if grouped:
        thickness = {} if upright else {"size": 13}
    mark = {**thickness, "cornerRadiusEnd": 0 if several and not grouped else 4}
    if several:
        mark |= {"stroke": theme.surface, "strokeWidth": 1}

    measure = {
        "field": "y",
        "type": "quantitative",
        "title": plot.title("y"),
        "axis": alt.Axis(domain=False, tickCount=6),
        "stack": "zero" if several and request.stacked else None,
    }
    if min(plot.values("y")) < 0:
        measure["scale"] = alt.Scale(padding=40)  # room for labels left of the bars
    if upright:
        x, y = alt.X(**category), alt.Y(**measure)
        height = 340
    else:
        x, y = alt.X(**measure), alt.Y(**category)
        height = len(categories) * (15 * len(series) + 12 if grouped else 28)
    encoding = {
        "x": x,
        "y": y,
        "color": color,
        "tooltip": plot.tooltip("x", "color", "y"),
        "order": alt.Order(field="order", type="quantitative"),
    }
    if grouped:
        offset = alt.XOffset if upright else alt.YOffset
        encoding["xOffset" if upright else "yOffset"] = offset(
            field="color", type="nominal", sort=series
        )
    base = alt.Chart(_data(plot.rows))
    chart = base.mark_bar(**mark).encode(**encoding)

    if not several and len(categories) <= 25:
        style = {"color": theme.text, "fontSize": 12}
        if upright:
            style |= {"dy": alt.expr("datum.y < 0 ? 10 : -9")}
        else:
            style |= {
                "align": alt.expr("datum.y < 0 ? 'right' : 'left'"),
                "dx": alt.expr("datum.y < 0 ? -5 : 5"),
            }
        number = ",d" if plot.is_whole("y") else ",.2f"
        chart += base.mark_text(**style).encode(
            x=x, y=y, text=alt.Text(field="y", type="quantitative", format=number)
        )
    if request.reference:
        chart += _average_line(plot, "y", "y" if upright else "x", y if upright else x)
    return chart.properties(width="container", height=max(height, 90))


def _box(plot: _Plot):
    """Box = middle half of the values, line = median, whiskers = the furthest values
    within 1.5 box lengths of the box, dots = everything beyond them."""
    plot.require_number("y")
    request, theme = plot.request, plot.theme
    if "color" in plot.names:
        raise ChartError("A box chart can't use `color`; put the groups in `x`.")
    if request.highlight and "label" not in plot.names:
        raise ChartError("To highlight points, set `label` to the column naming them.")
    chosen = plot.highlighted("label") if request.highlight else []
    categories, upright, category = plot.categories()

    boxes, outliers = [], []
    for name in categories:
        rows = [r for r in plot.rows if r["x"] == name]
        values = [r["y"] for r in rows]
        low = middle = high = values[0]
        if len(values) > 1:
            low, middle, high = statistics.quantiles(values, n=4, method="inclusive")
        reach = 1.5 * (high - low)
        inside = [v for v in values if low - reach <= v <= high + reach]
        box = {"x": name, "count": len(values), "q1": low, "y": middle, "q3": high}
        boxes.append(box | {"bottom": min(inside), "top": max(inside)})
        outliers += [r for r in rows if not low - reach <= r["y"] <= high + reach]

    def encode(chart, start="y", end=None, **more):
        measure = {
            "field": start,
            "type": "quantitative",
            "title": plot.title("y"),
            "scale": alt.Scale(zero=False, nice=False, padding=16),
            "axis": alt.Axis(domain=False, tickCount=6),
        }
        channels = {
            "x": alt.X(**category) if upright else alt.X(**measure),
            "y": alt.Y(**measure) if upright else alt.Y(**category),
        }
        if end:
            other = alt.Y2(field=end) if upright else alt.X2(field=end)
            channels["y2" if upright else "x2"] = other
        return chart.encode(**channels, **more)

    summary = [
        alt.Tooltip(field="x", type="nominal", title=plot.title("x")),
        alt.Tooltip(field="count", type="quantitative", title="Values"),
    ]
    for key, title in [
        ("top", "Top whisker"),
        ("q3", "75th percentile"),
        ("y", "Median"),
        ("q1", "25th percentile"),
        ("bottom", "Bottom whisker"),
    ]:
        summary.append(
            alt.Tooltip(field=key, type="quantitative", title=title, format=",.3~f")
        )
    base = alt.Chart(_data(boxes))
    blue = theme.series[0]
    layers = [
        encode(
            base.mark_rule(color=blue, strokeWidth=1.5),
            "bottom",
            "top",
            tooltip=summary,
        ),
        # A solid backing, so the whisker doesn't show through the box.
        encode(base.mark_bar(size=20, color=theme.surface), "q1", "q3"),
        encode(
            base.mark_bar(
                size=20, fill=blue, fillOpacity=0.3, stroke=blue, strokeWidth=1.5
            ),
            "q1",
            "q3",
            tooltip=summary,
        ),
        encode(
            base.mark_tick(
                orient="horizontal" if upright else "vertical",
                size=20,
                thickness=3,
                color=theme.text,
            ),
            tooltip=summary,
        ),
    ]
    tooltip = plot.tooltip("label", "x", "y")
    if outliers:
        dots = alt.Chart(_data(outliers)).mark_circle(size=50, color=blue, opacity=0.8)
        layers.append(encode(dots, tooltip=tooltip))
    if chosen:
        middle = (min(plot.values("y")) + max(plot.values("y"))) / 2
        points = alt.Chart(
            _data(
                [
                    r | {"flip": r["y"] > middle}
                    for r in plot.rows
                    if r["label"] in chosen
                ]
            )
        )
        # Names point towards the middle, so the edge of the chart never cuts them.
        inwards = alt.expr("datum.flip ? 'right' : 'left'")
        dots = points.mark_circle(
            size=110, color=theme.series[1], opacity=1, stroke=theme.surface
        )
        names = points.mark_text(
            fontSize=11,
            color=theme.text,
            **(
                {"align": "left", "dx": 14}
                if upright
                else {"dy": -16, "align": inwards}
            ),
        )
        layers += [
            encode(dots, tooltip=tooltip),
            encode(names, text=alt.Text(field="label", type="nominal")),
        ]
    if request.reference:
        channel = "y" if upright else "x"
        encoding = (alt.Y if upright else alt.X)(
            field="y", type="quantitative", title=plot.title("y")
        )
        layers.append(_average_line(plot, "y", channel, encoding))
    height = 340 if upright else max(len(categories) * 40, 110)
    return alt.layer(*layers).properties(width="container", height=height)


def _line(plot: _Plot):
    plot.require_number("y")
    plot.require_unique("x", "color")
    request, theme = plot.request, plot.theme
    if request.highlight and "color" not in plot.names:
        raise ChartError("To highlight lines, set `color` to the column naming them.")

    x_axis = {"grid": False, "labelOverlap": True}
    kind = "ordinal"
    tooltip = plot.tooltip("color", "x", "y")
    if plot.is_number("x"):
        kind = "quantitative"
        if plot.is_whole("x"):
            x_axis |= {"format": "d", "tickMinStep": 1}
    elif all(re.match(r"\d{4}-\d\d-\d\d", str(v)) for v in plot.values("x")):
        kind = "temporal"
        for row in plot.rows:
            # With a time but no zone, browsers don't shift the day.
            day, clock = row["x"][:10], row["x"][11:19]
            row["x"] = f"{day}T{clock or '00:00:00'}"
        date = alt.Tooltip(
            field="x", type="temporal", format="%b %-d, %Y", title=plot.title("x")
        )
        tooltip = [*plot.tooltip("color"), date, *plot.tooltip("y")]
    x = {"field": "x", "type": kind, "title": plot.title("x")}
    if kind == "quantitative":
        x["scale"] = alt.Scale(zero=False, nice=False, padding=12)
    if kind == "ordinal":
        x["sort"] = plot.distinct("x")
        x_axis["labelAngle"] = 0
    encoding = {
        "x": alt.X(**x, axis=alt.Axis(**x_axis)),
        "y": alt.Y(
            field="y",
            type="quantitative",
            title=plot.title("y"),
            scale=alt.Scale(zero=False),
            axis=alt.Axis(domain=False, tickCount=6),
        ),
    }

    rows, color, layers = plot.rows, None, []
    if request.highlight:
        chosen = plot.highlighted("color")
        if len(chosen) > len(theme.series):
            raise ChartError(f"Highlight at most {len(theme.series)} lines.")
        others = [r for r in rows if r["color"] not in chosen]
        rows = [r for r in rows if r["color"] in chosen]
        color = _color_scale(chosen, theme, legend=True)
        if others:
            base = alt.Chart(_data(others)).encode(
                **encoding,
                detail=alt.Detail(field="color", type="nominal"),
                tooltip=tooltip,
            )
            layers += [
                base.mark_line(strokeWidth=1.2, color=theme.faded),
                base.mark_circle(size=80, opacity=0),  # something to hover over
            ]
    base = alt.Chart(_data(rows)).encode(
        **encoding, color=color or plot.color(), tooltip=tooltip
    )
    layers += [
        base.mark_line(strokeWidth=2, strokeJoin="round", strokeCap="round"),
        base.mark_circle(size=64, opacity=1, stroke=theme.surface, strokeWidth=1),
    ]
    if request.reference:
        layers.append(_average_line(plot, "y", "y", encoding["y"]))
    return alt.layer(*layers).properties(width="container", height=340)


def _scatter(plot: _Plot):
    plot.require_number("x", "y")
    request, theme = plot.request, plot.theme
    if request.highlight and "label" not in plot.names:
        raise ChartError("To highlight points, set `label` to the column naming them.")
    color = plot.color(MAX_SCATTER_COLORS)
    chosen = plot.highlighted("label") if request.highlight else []

    def axis(role, channel):
        number = {"format": "d", "tickMinStep": 1} if plot.is_whole(role) else {}
        return channel(
            field=role,
            type="quantitative",
            title=plot.title(role),
            scale=alt.Scale(zero=False, nice=False, padding=16),
            axis=alt.Axis(domain=False, tickCount=6, **number),
        )

    encoding = {"x": axis("x", alt.X), "y": axis("y", alt.Y)}
    layers = []
    if request.reference == "average":
        layers += [
            _average_line(plot, "x", "x", encoding["x"]),
            _average_line(plot, "y", "y", encoding["y"]),
        ]
    if request.reference == "diagonal":
        low = max(min(plot.values("x")), min(plot.values("y")))
        high = min(max(plot.values("x")), max(plot.values("y")))
        if low >= high:
            raise ChartError("x and y don't overlap, so a diagonal means nothing here.")
        ends = [{"x": low, "y": low}, {"x": high, "y": high}]
        layers.append(
            alt.Chart(_data(ends))
            .mark_line(strokeDash=[6, 4], strokeWidth=1.5, color=theme.muted_text)
            .encode(**encoding)
        )

    tooltip = plot.tooltip("label", "color", "x", "y")
    dot = {"size": 75, "stroke": theme.surface, "strokeWidth": 1}
    front = plot.rows
    if chosen:
        front = [r for r in plot.rows if r["label"] in chosen]
        rest = [r for r in plot.rows if r["label"] not in chosen]
        colored = "color" in plot.names
        layers.append(
            alt.Chart(_data(rest))
            .mark_circle(**dot, opacity=0.45 if colored else 0.8)
            .encode(
                **encoding,
                color=color if colored else alt.value(theme.faded),
                tooltip=tooltip,
            )
        )
        dot["size"] = 130
    points = alt.Chart(_data(front)).encode(**encoding)
    layers.append(
        points.mark_circle(**dot, opacity=0.9).encode(color=color, tooltip=tooltip)
    )
    if "label" in plot.names and (chosen or len(front) <= MAX_LABELLED_POINTS):
        layers.append(
            alt.Chart(_data(_place_labels(plot.rows, chosen)))
            .mark_text(
                fontSize=11,
                color=theme.text,
                align=alt.expr("datum.align"),
                dx=alt.expr("datum.dx"),
                dy=alt.expr("datum.dy"),
            )
            .encode(**encoding, text=alt.Text(field="label", type="nominal"))
        )
    return alt.layer(*layers).properties(width="container", height=420)


def _histogram(plot: _Plot):
    plot.require_number("x")
    if "color" in plot.names or plot.request.highlight:
        raise ChartError("A histogram can't use `color` or `highlight`.")
    binned = {"field": "x", "type": "quantitative", "bin": alt.Bin(maxbins=25)}
    count = {"aggregate": "count", "type": "quantitative"}
    count_title = plot.request.y_title or "Count"
    chart = (
        alt.Chart(_data(plot.rows))
        .mark_bar(
            color=plot.theme.series[0],
            stroke=plot.theme.surface,
            strokeWidth=1,
            cornerRadiusEnd=3,
        )
        .encode(
            x=alt.X(
                **binned,
                title=plot.title("x"),
                axis=alt.Axis(grid=False, labelOverlap=True, labelSeparation=8),
            ),
            y=alt.Y(
                **count,
                title=count_title,
                axis=alt.Axis(domain=False, tickCount=6, tickMinStep=1),
            ),
            tooltip=[
                alt.Tooltip(**binned, title=plot.title("x")),
                alt.Tooltip(**count, title=count_title),
            ],
        )
    )
    if plot.request.reference:
        line = alt.X(field="x", type="quantitative", title=plot.title("x"))
        chart += _average_line(plot, "x", "x", line)
    return chart.properties(width="container", height=320)


def _heatmap(plot: _Plot):
    plot.require_number("value")
    plot.require_unique("x", "y")
    request, theme = plot.request, plot.theme
    if request.highlight or request.reference or "color" in plot.names:
        raise ChartError("A heatmap only uses x, y and value.")
    across, down = plot.distinct("x"), plot.distinct("y")
    if len(across) > MAX_BARS or len(down) > MAX_BARS:
        raise ChartError(f"A heatmap fits at most {MAX_BARS} rows and columns.")

    values = plot.values("value")
    if min(values) < 0 < max(values):
        # Same distance each way, so equal colors mean equal sizes.
        reach = max(abs(v) for v in values)
        scale = alt.Scale(
            domain=[-reach, 0, reach],
            range=[theme.negative, theme.middle, theme.series[0]],
        )
    else:
        scale = alt.Scale(range=theme.ramp)

    def side(role, channel, order, **axis):
        return channel(
            field=role,
            type="ordinal",
            sort="ascending" if plot.is_number(role) else order,
            title=None if role == "y" else plot.title(role),
            axis=alt.Axis(domain=False, labelLimit=220, **axis),
        )

    many = len(across) > 8 and not plot.is_number("x")
    return (
        alt.Chart(_data(plot.rows))
        .mark_rect(stroke=theme.surface, strokeWidth=2, cornerRadius=3)
        .encode(
            x=side("x", alt.X, across, labelAngle=-40 if many else 0),
            y=side("y", alt.Y, down),
            color=alt.Color(
                field="value",
                type="quantitative",
                scale=scale,
                legend=alt.Legend(title=plot.title("value"), gradientLength=200),
            ),
            tooltip=plot.tooltip("y", "x", "value"),
        )
        .properties(width="container", height=max(len(down) * 28, 90))
    )
