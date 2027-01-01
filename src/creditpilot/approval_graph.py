"""Approval workflow as a LangGraph graph with a human pause.

    review  ->  await_human  ->  execute  ->  END
                (graph pauses here and waits for a named human)

- review:       runs the normal agent loop (every tool call still passes the policy gate).
- await_human:  the graph PAUSES with langgraph's interrupt(). Nothing continues until a human resumes
                it with a reviewer name and an action. The decision is then written by Store.decide(),
                which refuses reviewers such as "agent" or "ai". The model never sees this node.
- execute:      only if the human approved, calls approve_loan through Tools.call(), so the gate checks
                everything again (decision on record, Key Fact Statement, no duplicate).

The node functions are plain Python and are tested without langgraph; only build_graph() needs it.
Synthetic data only."""
from typing import TypedDict

from .agent import run_case
from .tools import Tools


class ApprovalState(TypedDict, total=False):
    case_id: str
    approval_id: int
    recommendation: str
    status: str
    decision: str
    result: dict


def make_nodes(store, kb, llm):
    tools = Tools(store, kb)

    def review(state):
        r = run_case(state["case_id"], llm, store, kb)
        m = r["memo"]
        return {"approval_id": m["approval_id"], "recommendation": m["recommendation"], "status": m["status"]}

    def route_after_review(state):
        return "await_human" if state.get("approval_id") is not None else "done"

    def await_human(state):
        from langgraph.types import interrupt
        answer = interrupt({"case_id": state["case_id"], "approval_id": state["approval_id"],
                            "recommendation": state.get("recommendation"),
                            "ask": "A named human must decide: reviewer, action (approve or reject), note"})
        store.decide(state["approval_id"], answer.get("reviewer", ""), answer.get("action", ""), answer.get("note", ""))
        return {"decision": "approved" if answer.get("action") == "approve" else "rejected"}

    def execute(state):
        if state.get("decision") != "approved":
            return {"result": {"status": "not_executed", "reason": "human did not approve"}}
        return {"result": tools.call("approve_loan", {"case_id": state["case_id"], "approval_id": state["approval_id"]}, actor="human")}

    return review, route_after_review, await_human, execute


def build_graph(store, kb, llm):
    from langgraph.graph import StateGraph, START, END
    from langgraph.checkpoint.memory import MemorySaver
    review, route, await_human, execute = make_nodes(store, kb, llm)
    g = StateGraph(ApprovalState)
    g.add_node("review", review)
    g.add_node("await_human", await_human)
    g.add_node("execute", execute)
    g.add_edge(START, "review")
    g.add_conditional_edges("review", route, {"await_human": "await_human", "done": END})
    g.add_edge("await_human", "execute")
    g.add_edge("execute", END)
    return g.compile(checkpointer=MemorySaver())


def _cfg(case_id):
    return {"configurable": {"thread_id": case_id}}


def start(graph, case_id):
    """Run the review; the graph stops at the human step. Returns the graph state (has '__interrupt__' while waiting)."""
    return graph.invoke({"case_id": case_id}, _cfg(case_id))


def resume(graph, case_id, reviewer, action, note=""):
    """A named human decides; the graph continues."""
    from langgraph.types import Command
    return graph.invoke(Command(resume={"reviewer": reviewer, "action": action, "note": note}), _cfg(case_id))


def waiting(state):
    """True while the graph is paused for a human."""
    return bool(state.get("__interrupt__"))
