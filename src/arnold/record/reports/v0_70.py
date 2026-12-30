"""0.70: the Resource Profile in the colours of Arnold's parts, and an eye that follows a press as fast as a human one."""
from .. import draw
from . import Report

SOURCE = "Measured from the eye's pose, offscreen, at 120 pictures a second, 2026-12-28"

REPORT = Report(
    version="0.70",
    short="The memory bars of the hardware panel now stand wherever a model's needs are shown, live and in the colours of my parts: beside the big mind and on every model's page. A model that is not running shows its estimated share next to what is measured now. And my eye follows a press in about 0.13 seconds, as quickly as a human glance.",
    deep="ui/resource_profile.py (ResourceProfile) reuses the hardware panel's own parts: monitor_panel.figures for the numbers, meters.MemoryBar and PartsTable for the drawing. core/monitor.py looks at the "
         "computer once a second in a worker thread, and only while the profile is on screen. It stands in the Core inspector of the Overview and on every model's page. For a model that is not running, "
         "with_planned puts its estimate from models/fit.py in place of what that part holds now, keeps the dial's reserve free, and moves what does not fit to ordinary memory.\n"
         "The eye: gaze.POINTER_LATENCY_S went from 0.2 to 0.08 seconds and the time constant of the glance from 0.06 to 0.028; tuning.Touch lets the iris close with it (80 and 140 ms). It starts after 0.08 s "
         "and has gone nine tenths of the way after 0.13 s, at any frame rate from 30 to 120.",
    before="The profile was two grey-blue bars computed from the size of the model's file: they looked the same whether the model ran or not, and knew nothing of other programs. The eye waited 0.2 s and needed 0.32 s to arrive.",
    why="An estimate drawn like a measurement misleads: whether a model fits depends on what else is on the card. And a glance that comes a third of a second late looks like a slow computer, not like an eye.",
    cost="One look at the hardware a second while such a profile is open. The estimate for a model that is not running is still only an estimate.",
    checked="Tests written first; the one for the eye failed with 0.32 s. The profile was looked at in pictures with made-up numbers, in both places. Nobody has yet judged either in the real window.",
    files=("src/arnold/ui/resource_profile.py", "src/arnold/ui/meters.py", "src/arnold/ui/eye/gaze.py", "src/arnold/ui/tuning.py", "tests/test_resource_profile.py"),
    see=("part.governor", "part.eye"),
    words="resource profile graphics memory vram colour bars eye press click iris latency memória de vídeo perfil de recursos olho clique",
    draw=(
        draw.system("Where the memory bars come from", "One look a second at the computer, sorted by the part of me it belongs to.",
                    [("card", "Graphics card driver", "Says how much of the card's memory is in use, by everybody.", "chip", "machine"),
                     ("windows", "Windows", "Says what each process holds.", "gear", "machine"),
                     ("sampler", "One look a second", "In a thread of its own, only while somebody watches.", "clock", "count"),
                     ("figures", "Sorted by part", "Window, visual engine, big model, small model, voice; the rest is other programs.", "filter", "count"),
                     ("fit", "Estimate", "What a model that is not running would need, from its size.", "document", "count"),
                     ("panel", "Hardware panel", "The full picture, at the edge of every page.", "chart", "seen"),
                     ("core", "Core inspector", "The same colours beside the model that runs.", "brain", "seen"),
                     ("page", "A model's page", "The same again, before you load it.", "queue", "seen")],
                    [("card", "sampler", "in use"), ("windows", "sampler", "per process"), ("sampler", "figures"), ("fit", "figures", "if not running", "control"),
                     ("figures", "panel"), ("figures", "core"), ("figures", "page")],
                    [("A model that runs", [("sampler", "Look", "I look at the computer once a second, but only while you watch."), ("figures", "Sort", "Each process belongs to one of my parts and keeps its colour."),
                                            ("core", "Show", "You see what the model really holds, beside everything else.")]),
                     ("A model you consider", [("fit", "Estimate", "I work out what the model would need."), ("figures", "Swap", "It takes the place of the one that runs now; all else stays measured."),
                                               ("page", "Warn", "If a part of it would not fit on the card, I say how much.")])],
                    [("machine", "The computer"), ("count", "Counting"), ("seen", "What you see")]),
        draw.chart("bar_grouped", "How fast my eye answers a press", "Milliseconds from the press. A human glance takes about as long as the new one.", ["Starts to move", "Nine tenths there", "Iris closed"],
                   [("0.69", [200, 317, 350]), ("0.70", [83, 133, 175])], unit="ms", source=SOURCE),
        draw.versus("The Resource Profile, before and now", "The same card in two versions.", ["0.69", "0.70"],
                    [("The numbers", "Computed from the file's size", "Measured, once a second"), ("Other programs", "Not shown", "Grey, with their size"),
                     ("My other parts", "Not shown", "One colour each"), ("What the dial keeps free", "Not shown", "Hatched"), ("A model that is not running", "Looked the same", "Marked as an estimate")]),
    ),
)
