from .annotations import install_slice_recorder
from .dot_parser import parse_sequence_dot
from .monitor import SequenceMonitor
from .pulse import SPUlse, debug
from .sources import SourceRegistry
from .layout import check_layout, load_layout
from .tap import Tap, TapBuffer, probe_all, script_firsts
tap = Tap  # spulse.tap(socket, name, ...) reads like the plan's API

install_slice_recorder()   # the slices written as x[a:b] are shown in the graph (spulse/annotations.py)
