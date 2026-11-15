"""A stand-in for a StreamPU sequence: enough for SequenceMonitor to start without StreamPU.

Tests of what the monitor serves (layout, pages, HTTP API) use it, so they run on any machine.
"""


class FakeModule:
    def __init__(self, name):
        self.name = name
        self.n_frames = 1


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
    def __init__(self, n_tasks=2):
        self.tasks = [FakeTask(f"task{i}", FakeModule(f"Module{i}")) for i in range(n_tasks)]

    def get_tasks_per_threads(self):
        return [self.tasks]

    def export_dot(self, path):
        with open(path, "w") as f:
            f.write("digraph Sequence {}\n")

    def is_done(self):
        return False
