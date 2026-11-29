from __future__ import annotations


class View:
    name: str = ""

    def on_pad(self, conductor, i: int, j: int, velocity: int) -> None:
        return None
