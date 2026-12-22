"""Typed exceptions raised by the engine."""


class InfeasibleCaseError(ValueError):
    """The requested operating point has no physically valid solution."""


class ConvergenceError(RuntimeError):
    """A numerical solver failed to converge."""
