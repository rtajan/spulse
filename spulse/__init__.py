from .annotations import install_slice_recorder
from .codelets import install_codelet_recorder, locate as locate_task
from .dot_parser import parse_sequence_dot
from .monitor import SequenceMonitor
from .pulse import SPUlse, debug
from .sources import SourceRegistry
from .layout import check_layout, load_layout
from .tap import Tap, TapBuffer, probe_all, script_firsts
from .table import Table
tap = Tap  # spulse.tap(socket, name, ...) reads like the plan's API

install_slice_recorder()   # the slices written as x[a:b] are shown in the graph (spulse/annotations.py)
install_codelet_recorder()   # the Python function of each task is remembered, so that an editor can open it (spulse/codelets.py)
