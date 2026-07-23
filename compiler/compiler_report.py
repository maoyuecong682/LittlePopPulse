"""Stable compile report construction."""

from __future__ import annotations

from compiler.compiler_model import COMPILER_VERSION


def make_report(profile, retries, notices, scaling_history):
    return {
        "compiler_version": COMPILER_VERSION,
        "status": "success",
        "time_scaling_retries": retries,
        "time_scaling_history": scaling_history,
        "notices": notices,
        "limit_sources": {
            name: dict(profile.joints[name].sources) for name in profile.joint_order
        },
        "float_model": "IEEE-754 binary64 (Python float)",
        "determinism": (
            "one canonical compiler evaluates and quantizes once; all platforms "
            "consume the same integer trajectory binary"
        ),
    }
