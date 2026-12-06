"""ONE TRUTH (OTT) - an auditable, project-agnostic test platform."""

__version__ = "0.1.0"

STATES = (
    "PASS",
    "FAIL",
    "BLOCKED",
    "NOT_RUN",
    "OBSERVATION",
    "NON_DEFECT",
    "KNOWN_GAP",
)

STATE_ZH = {
    "PASS": "通过",
    "FAIL": "失败",
    "BLOCKED": "阻塞",
    "NOT_RUN": "未执行",
    "OBSERVATION": "观察项",
    "NON_DEFECT": "非缺陷",
    "KNOWN_GAP": "已知缺口",
}
