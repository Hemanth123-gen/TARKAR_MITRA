"""Intake -> citizen confirm -> Policy gate 1 -> (Memory || Duplicate) -> Prediction -> Policy gate 2 -> Action."""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from app.graph import checkpoints, edges, interrupts, nodes
from app.graph.state import GrievanceState

_compiled = None


def build(checkpointer=None):
    g = StateGraph(GrievanceState)
    g.add_node("intake", nodes.intake)
    g.add_node("wait_confirm", interrupts.wait_for_citizen)
    g.add_node("gate1", nodes.gate1)
    g.add_node("memory", nodes.memory)
    g.add_node("duplicate", nodes.duplicate)
    g.add_node("prediction", nodes.prediction)
    g.add_node("gate2", nodes.gate2)
    g.add_node("action", nodes.action)

    g.add_conditional_edges(START, edges.entry, {"intake": "intake", "gate1": "gate1"})
    g.add_edge("intake", "wait_confirm")
    g.add_edge("wait_confirm", "gate1")
    g.add_edge("gate1", "memory")       # parallel branch 1
    g.add_edge("gate1", "duplicate")    # parallel branch 2
    g.add_edge(["memory", "duplicate"], "prediction")  # waits for both
    g.add_edge("prediction", "gate2")
    g.add_edge("gate2", "action")
    g.add_edge("action", END)
    return g.compile(checkpointer=checkpointer)


async def get_workflow():
    global _compiled
    if _compiled is None:
        _compiled = build(await checkpoints.open_saver())
    return _compiled


def reset() -> None:
    global _compiled
    _compiled = None
