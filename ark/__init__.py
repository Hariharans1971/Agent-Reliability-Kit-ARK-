"""Agent Reliability Kit: local-first tracing and regression checks."""
from .diff import diff_traces
from .evaluate import evaluate_trace
from .io import load_trace
from .policy import count_event_tokens, evaluate_policy, load_policy, validate_policy
from .recorder import TraceRecorder
from .redact import redact

__version__ = "0.1.0"
__all__ = [
    "TraceRecorder",
    "__version__",
    "count_event_tokens",
    "diff_traces",
    "evaluate_policy",
    "evaluate_trace",
    "load_policy",
    "load_trace",
    "redact",
    "validate_policy",
]
