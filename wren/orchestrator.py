"""Agent orchestration. Uses LangGraph's StateGraph when it's installed; otherwise a tiny
built-in runner with the same API runs the same graph, so Wren never breaks on a missing package.

understand → scout → skeptic → novelty → architect → pitch → judge ─┬→ report
                                   ↑___________ (score < bar, once) ┘
"""
from __future__ import annotations

import re
import time
from typing import Any, Callable, TypedDict

from wren import agents
from wren.agents import Ctx

END = "__end__"


class ResearchState(TypedDict, total=False):
    topic: str
    hours: int
    team: int
    understanding: str
    queries: list
    keywords: list
    sources: list
    source_errors: list
    skeptic: str
    realities: list
    novelty: str
    specialists: list
    plan: str
    build_recipes: list
    pitch: str
    scores: dict
    score_avg: float
    judge_notes: str
    judge_feedback: str
    loops: int
    deep: dict
    decision: str
    decision_pick: str
    decision_confidence: str
    engine: str


class MiniGraph:
    """Subset of langgraph.graph.StateGraph: nodes return partial updates that merge into state."""

    def __init__(self, _schema=None):
        self.nodes: dict[str, Callable] = {}
        self.edges: dict[str, str] = {}
        self.cond: dict[str, tuple[Callable, dict]] = {}
        self.entry = None

    def add_node(self, name, fn):
        self.nodes[name] = fn

    def add_edge(self, a, b):
        self.edges[a] = b

    def add_conditional_edges(self, a, router, mapping):
        self.cond[a] = (router, mapping)

    def set_entry_point(self, name):
        self.entry = name

    def compile(self):
        return self

    def invoke(self, state: dict, config: dict | None = None) -> dict:
        state = dict(state)
        node, steps = self.entry, 0
        limit = (config or {}).get("recursion_limit", 25)
        while node and node != END:
            steps += 1
            if steps > limit:
                raise RuntimeError("graph recursion limit hit")
            state.update(self.nodes[node](state) or {})
            if node in self.cond:
                router, mapping = self.cond[node]
                node = mapping[router(state)]
            else:
                node = self.edges.get(node, END)
        return state


def _graph_class():
    try:
        from langgraph.graph import StateGraph  # type: ignore
        from langgraph.graph import END as LG_END  # type: ignore
        return StateGraph, LG_END, "langgraph"
    except Exception:  # noqa: BLE001
        return MiniGraph, END, "builtin"


QUALITY_BAR = 7.0


def build_graph(ctx: Ctx, prefer: str = "auto"):
    Graph, end, engine = _graph_class() if prefer != "builtin" else (MiniGraph, END, "builtin")
    g = Graph(ResearchState)

    def wrap(fn):
        return lambda st: fn(st, ctx)

    for name in ("understand", "scout", "skeptic", "novelty", "decide", "architect", "pitch", "judge"):
        g.add_node(name, wrap(getattr(agents, name)))

    def bump(st):
        return {"loops": st.get("loops", 0) + 1}

    g.add_node("retry", bump)
    g.set_entry_point("understand")
    for a, b in [("understand", "scout"), ("scout", "skeptic"), ("skeptic", "novelty"),
                 ("novelty", "decide"), ("decide", "architect"), ("architect", "pitch"), ("pitch", "judge"), ("retry", "novelty")]:
        g.add_edge(a, b)

    def after_judge(st):
        weak = st.get("score_avg", 10) < QUALITY_BAR
        if weak and st.get("loops", 0) < 1 and not ctx.provider.offline:
            ctx.say("judge", f"score {st.get('score_avg')} < {QUALITY_BAR}: sending back for one more round")
            return "retry"
        return "done"

    g.add_conditional_edges("judge", after_judge, {"retry": "retry", "done": end})
    return g.compile(), engine


def run_research(topic: str, ctx: Ctx, hours: int = 24, team: int = 4, prefer: str = "auto") -> dict:
    graph, engine = build_graph(ctx, prefer)
    t0 = time.time()
    state = graph.invoke({"topic": topic, "hours": hours, "team": team, "loops": 0},
                         {"recursion_limit": 40})
    state["engine"] = engine
    state["seconds"] = round(time.time() - t0, 1)
    state["errors"] = list(dict.fromkeys(ctx.errors))
    state["provider"] = ctx.provider.name
    return state


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "research"
