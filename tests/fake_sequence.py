"""A stand-in for a StreamPU sequence: enough for SequenceMonitor to start without StreamPU.

Tests of what the monitor serves (layout, pages, HTTP API) use it, so they run on any machine.
"""


class FakeModule:
    """Stands for a module that inherits from Interface_reset (a pure Python stand-in is recognised by its `reset`)."""
    def __init__(self, name):
        self.name = name
        self.n_frames = 1
        self.resets = 0

    def reset(self):
        self.resets += 1


class FakeTask:
    def __init__(self, name, module):
        self.name = name
        self.module = module
        self.sockets = []
        self.stats = False
        self.resets = 0
        self.n_calls = 0
        self.total_duration = self.avg_duration = self.min_duration = self.max_duration = 0.0

    def reset(self):
        self.resets += 1
        self.n_calls = 0


class FakeSequence:
    def __init__(self, n_tasks=2, frames=None):
        self.tasks = [FakeTask(f"task{i}", FakeModule(f"Module{i}")) for i in range(n_tasks)]
        self.frames = 0          # frames run
        self.limit = frames      # is_done() once that many frames ran (None: never)
        self.fail_at = None      # exec_n_times raises once that many frames ran
        self.stats_shown = False

    def exec_n_times(self, n):
        if self.fail_at is not None and self.frames >= self.fail_at:
            raise RuntimeError("codelet failed")
        self.frames += n
        for t in self.tasks:
            t.n_calls += n

    def exec_step(self):
        return None

    def show_stats(self, *args):
        self.stats_shown = True

    def get_modules_per_threads(self):
        return [[t.module for t in self.tasks]]

    def get_tasks_per_threads(self):
        return [self.tasks]

    def export_dot(self, path):
        with open(path, "w") as f:
            f.write("digraph Sequence {}\n")

    def is_done(self):
        return self.limit is not None and self.frames >= self.limit
