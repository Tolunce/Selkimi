"""Project handoffs using the bundled LangGraph StateGraph runtime."""
import sys
from pathlib import Path
from typing import TypedDict

vendor = str(Path(__file__).resolve().parent / ".graphlib_vendor")
if vendor not in sys.path:
    sys.path.append(vendor)

class Flow(TypedDict, total=False):
    phase: str
    outcome: str

def run(t, route, prepare, execute, review, cancel, save):
    import engines
    def node(phase, action):
        def apply(state):
            if cancel.is_set():
                raise engines.Stopped()
            t["flow"] = dict(engine="LangGraph", phase=phase)
            save(t)
            result = action()
            return {"phase": phase, "outcome": result or ""}
        return apply
    from langgraph.graph import StateGraph, START, END
    from langsmith import tracing_context
    graph = StateGraph(Flow)
    graph.add_node("plan",node("定位与规划",prepare))
    graph.add_node("deliver",node("执行与本地校验",execute))
    graph.add_node("review",node("复核交付包",review))
    graph.add_edge(START,"review" if route=="resume" else "plan")
    graph.add_conditional_edges("plan",lambda s: END if s["outcome"] else "deliver",[END,"deliver"])
    graph.add_conditional_edges("deliver",lambda s: END if s["outcome"] else "review",[END,"review"])
    graph.add_edge("review",END)
    with tracing_context(enabled=False):
        result=graph.compile().invoke({"phase":"start","outcome":""})
    t["flow"]["phase"]=result["outcome"]
    return result["outcome"]


