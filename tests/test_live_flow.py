"""Live flow statistics: frames stopped by a task, frames waiting in the buffers of a pipeline."""

from types import SimpleNamespace

from spulse.monitor import SequenceMonitor
from spulse.pipeline import PipelineView


def test_a_task_that_stops_frames_is_counted():
    # 0 source -> 1 filter -> 2 detector (stops 97 frames of 100) -> 3 demodulator; 4 a constant read by 3
    producers = {1: {0}, 2: {1}, 3: {2, 4}}
    stopped = SequenceMonitor._stopped(producers, [100, 100, 3, 3, 100])
    assert stopped == [None, 0, 97, 0, None]


def _task(name, n, module="Adaptor_m_to_n"):
    return SimpleNamespace(name=name, n_calls=n, module=type(module, (), {})())


def test_buffer_levels_are_pushed_minus_pulled():
    view = PipelineView.__new__(PipelineView)
    view.stages = [0, 1, 2]
    view.buffers = [16, 4]
    view._pushes = [[_task("push", 50)], [_task("push", 30), _task("push", 12)], []]   # stage 1 on two threads
    view._pulls = [[], [_task("pull", 45)], [_task("pull", 40)]]
    assert view.buffer_levels() == [5, 2]
    view._pushes[1] = [_task("push", 100)]   # more than the buffer holds: a counter read late, clipped to its size
    assert view.buffer_levels() == [5, 4]
