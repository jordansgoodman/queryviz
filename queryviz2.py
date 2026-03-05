
import duckdb
import json
import math
from collections import defaultdict, deque

import panel as pn
from bokeh.models import (
    ColumnDataSource,
    HoverTool,
    TapTool,
    WheelZoomTool,
    PanTool,
    ResetTool,
)
from bokeh.plotting import figure

pn.extension()

DB_FILE = "data.duckdb"

# ---------------------------------------------------------
# COLORS + DESCRIPTIONS
# ---------------------------------------------------------

COLOR_MAP = {
    "HASH_JOIN": "#ff9f1c",
    "NESTED_LOOP_JOIN": "#e71d36",
    "SEQ_SCAN": "#3a86ff",
    "PROJECTION": "#8338ec",
    "FILTER": "#06d6a0",
    "HASH_GROUP_BY": "#ffbe0b",
    "CROSS_PRODUCT": "#ef476f",
    "ORDER_BY": "#90be6d",
    "WINDOW": "#577590",
}

DESC_MAP = {
    "SEQ_SCAN": "Sequential scan of an entire table",
    "HASH_JOIN": "Join implemented using hash tables",
    "NESTED_LOOP_JOIN": "Nested-loop join (expensive for large inputs)",
    "FILTER": "Row filtering operation",
    "PROJECTION": "Column selection / expressions",
    "HASH_GROUP_BY": "Aggregation using hash table",
    "CROSS_PRODUCT": "Cartesian product (very expensive)",
    "ORDER_BY": "Sorting operation",
    "WINDOW": "Window function execution",
}

# ---------------------------------------------------------
# DB CONNECT
# ---------------------------------------------------------

con = duckdb.connect(DB_FILE)

views = [
    v[0]
    for v in con.execute(
        """
        SELECT DISTINCT db_object
        FROM query_plans
        ORDER BY db_object
        """
    ).fetchall()
]

if not views:
    raise RuntimeError("No rows in query_plans — run capture_plans first")

# ---------------------------------------------------------
# PLAN PARSING
# ---------------------------------------------------------

def normalize_plan(plan_any):
    if isinstance(plan_any, str):
        plan = json.loads(plan_any)
    else:
        plan = plan_any

    if isinstance(plan, list):
        plan = plan[0]

    return plan


def flatten_plan(plan_root):
    nodes = {}
    edges = []
    idx = 0

    def walk(node, parent=None):
        nonlocal idx

        if not isinstance(node, dict):
            return

        nid = idx
        idx += 1

        op = node.get("name") or node.get("operator") or "UNKNOWN"
        rows = node.get("est_cardinality", node.get("cardinality", 0)) or 0
        cost = node.get("est_cost", node.get("timing", 0)) or 0

        extra = (
            node.get("extra_info")
            or node.get("expression")
            or node.get("filter")
            or ""
        )

        nodes[nid] = dict(
            op=op,
            rows=float(rows),
            cost=float(cost),
            extra=extra,
            raw=node,
        )

        if parent is not None:
            edges.append((parent, nid))

        for child in node.get("children", []) or []:
            walk(child, nid)

    walk(plan_root)
    return nodes, edges


# ---------------------------------------------------------
# LAYOUT
# ---------------------------------------------------------

def compute_layout(nodes, edges):
    children = defaultdict(list)
    parents = defaultdict(list)

    for u, v in edges:
        children[u].append(v)
        parents[v].append(u)

    root = [n for n in nodes if n not in parents][0]

    depth = {root: 0}
    q = deque([root])

    while q:
        u = q.popleft()
        for v in children[u]:
            depth[v] = depth[u] + 1
            q.append(v)

    buckets = defaultdict(list)
    for n in nodes:
        buckets[depth[n]].append(n)

    y = {}
    cursor = 0
    for d in sorted(buckets):
        for n in buckets[d]:
            y[n] = cursor
            cursor += 1

    x = {n: depth[n] for n in nodes}

    def width(cost):
        return max(0.25, math.log1p(cost) * 0.9)

    w = {n: width(nodes[n]["cost"]) for n in nodes}

    return x, y, w


# ---------------------------------------------------------
# DATA SOURCES
# ---------------------------------------------------------

cache = {}

def prepare_sources(view_name):
    if view_name in cache:
        return cache[view_name]

    row = con.execute(
        """
        SELECT query_sql, plan_text
        FROM query_plans
        WHERE db_object = ?
        LIMIT 1
        """,
        [view_name],
    ).fetchone()

    if not row:
        raise RuntimeError("Plan not found")

    sql_text, plan_json = row

    plan_root = normalize_plan(plan_json)
    nodes, edges = flatten_plan(plan_root)
    x, y, w = compute_layout(nodes, edges)

    ids = list(nodes.keys())

    node_source = ColumnDataSource(
        dict(
            node_id=ids,
            op=[nodes[i]["op"] for i in ids],
            desc=[DESC_MAP.get(nodes[i]["op"], "") for i in ids],
            rows=[nodes[i]["rows"] for i in ids],
            cost=[nodes[i]["cost"] for i in ids],
            extra=[nodes[i]["extra"] for i in ids],
            x0=[x[i] for i in ids],
            x1=[x[i] + w[i] for i in ids],
            y=[y[i] for i in ids],
            h=[0.7] * len(ids),
            color=[COLOR_MAP.get(nodes[i]["op"], "#ccc") for i in ids],
        )
    )

    ex0, ey0, ex1, ey1 = [], [], [], []
    for u, v in edges:
        ex0.append(x[u] + w[u] * 0.15)
        ey0.append(y[u])
        ex1.append(x[v])
        ey1.append(y[v])

    edge_source = ColumnDataSource(dict(x0=ex0, y0=ey0, x1=ex1, y1=ey1))

    cache[view_name] = (node_source, edge_source, sql_text)
    return cache[view_name]


# ---------------------------------------------------------
# PLOT
# ---------------------------------------------------------

def make_plot(node_source, edge_source):
    p = figure(
        height=780,
        sizing_mode="stretch_width",
        background_fill_color="#0b0b0b",
        border_fill_color="#0b0b0b",
        outline_line_color="#222",
        tools=[],
    )

    p.add_tools(PanTool(), WheelZoomTool(), ResetTool(), TapTool())

    p.segment("x0", "y0", "x1", "y1", source=edge_source, line_color="#aaa", line_alpha=0.7)

    bars = p.hbar(
        y="y",
        left="x0",
        right="x1",
        height="h",
        source=node_source,
        fill_color="color",
        fill_alpha=0.95,
        line_color="#111",
    )

    p.add_tools(
        HoverTool(
            renderers=[bars],
            tooltips=[
                ("op", "@op"),
                ("rows", "@rows{0,0}"),
                ("cost", "@cost{0,0.00}"),
                ("detail", "@extra"),
            ],
        )
    )

    p.y_range.flipped = True
    return p


# ---------------------------------------------------------
# PANEL UI
# ---------------------------------------------------------

view_select = pn.widgets.Select(name="View", options=views)
detail = pn.pane.Markdown("Select a node", width=320)
sql_box = pn.pane.Code(language="sql", height=300)
plot_pane = pn.pane.Bokeh()

def render_view(view_name):
    node_source, edge_source, sql_text = prepare_sources(view_name)
    plot = make_plot(node_source, edge_source)

    sql_box.object = sql_text

    def on_select(attr, old, new):
        if not new:
            detail.object = "Select a node"
            return

        i = new[0]
        d = node_source.data

        detail.object = f"""
### {d['op'][i]}

**Rows:** {int(d['rows'][i]):,}  
**Cost:** {d['cost'][i]:,.2f}

---

### SQL Mapping

```
{d['extra'][i]}
```

---

{d['desc'][i]}
"""

    node_source.selected.on_change("indices", on_select)
    plot_pane.object = plot


view_select.param.watch(lambda e: render_view(e.new), "value")

render_view(view_select.value)

layout = pn.Row(
    pn.Column("## QueryViz DAG", view_select, detail, sql_box, width=340),
    plot_pane,
)

layout.servable()
