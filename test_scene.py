from manim import *

class ScopeIntro(Scene):
    def construct(self):
        title = Text("Chalkbot", font_size=60)
        sub = Text("Signal Integrity Explainer", font_size=30).next_to(title, DOWN)
        self.play(Write(title))
        self.play(FadeIn(sub))
        self.wait(2)
