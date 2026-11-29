from __future__ import annotations


class View:
    name: str = ""

    def on_pad(self, conductor, i: int, j: int, velocity: int) -> None:
        return None

    def on_encoder(self, conductor, name: str, delta: int) -> None:
        return None

    def pad_color(self, conductor, i: int, j: int) -> str:
        return "black"
