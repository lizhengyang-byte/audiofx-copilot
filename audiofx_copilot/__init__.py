"""AudioFX Copilot — AI-assisted audio effect chain design with head-room-aware
validation and gated perceptual review."""

__version__ = "0.1.0"

from .headroom import plan_headroom  # noqa: F401
from .models import AXIS_ZH, AXES, Chain, ModuleSpec, Node, ParamSpec  # noqa: F401
from .modules import by_axis, find, load_manifest, registry  # noqa: F401
from .pipeline import Pipeline, PipelineConfig  # noqa: F401
