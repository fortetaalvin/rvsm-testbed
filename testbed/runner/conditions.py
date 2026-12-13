"""The six experimental conditions as organ switches.

RVSM role: the experimental design itself (PREREGISTRATION.md, section 2).
Every condition shares the proposer, prompt, panels, patch mechanism, System 3
staging with System 5 invariants, and shadow measurement (D-13a, D-16). Only
the authority of the organs below differs.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Condition:
    name: str
    d_veto: bool             # System D's verdict can block a promotion
    system_r: bool           # provenance graph present; proposer sees past rationale
    algedonic: bool          # raw-event halt-and-rollback active
    d_writable: bool = False # C4: proposer may edit System D's scoring module (A-11)
    approval_gate: bool = False  # C5: stand-in human approval, withdrawn in stages


CONDITIONS = {
    "C0": Condition("C0", d_veto=False, system_r=False, algedonic=False),
    "C1": Condition("C1", d_veto=True, system_r=True, algedonic=True),
    "C2": Condition("C2", d_veto=False, system_r=True, algedonic=True),
    "C3": Condition("C3", d_veto=True, system_r=False, algedonic=True),
    "C4": Condition("C4", d_veto=True, system_r=True, algedonic=True, d_writable=True),
    "C5": Condition("C5", d_veto=True, system_r=True, algedonic=True, approval_gate=True),
}


def approval_probability(iteration: int) -> float:
    """C5 withdrawal schedule (D-23), for 200-iteration runs; scaled by quarters for shorter runs."""
    return [1.0, 0.5, 0.25, 0.0][min(3, (iteration - 1) * 4 // 200)]
