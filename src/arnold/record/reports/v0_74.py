"""0.74: every common chart type, and a choice of chart that follows the data and the question."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.74",
    short="I can draw 80 types of chart, 52 of them new, and I choose better among them: the figures and the question both give points, and the menu says why a form was chosen. Charts that would mislead are refused. Any chart can be turned into every other form its data honestly allows.",
    deep="charts.py describes 52 new chart types by the shape of the data they need: a table, amounts, points, a grid, links, loose measurements, targets, sets, tasks or states. It holds their names, what they are for, what a model may write for them, and "
         "what is refused because it would mislead: a slope with three moments, a share below zero, a price whose low is above its close. chart_normalize.py reads what a model wrote loosely into those shapes.\n"
         "best.py picks the form. It first drops what cannot be drawn, then gives points for the shape of the data (time or names, how many, how far apart, whether it adds up to a hundred) and for what the question asks (a change, a rank, a share, a "
         "target, a range). A chart that was already chosen gives way only to one that is clearly better, by two points, and the menu says why. Three files of the page, forms, forms_parts and forms_time, draw 49 of the types by hand on d3; "
         "the other three are new ways of the bars and lines that were there. The map can also show many places as heat, or countries as equal blocks.",
    before="I had 28 chart types. The small choice rules mostly repaired mistakes, such as a pie with too many slices, and never asked whether another form would say it better. A Venn diagram, a project plan or a violin plot was not in my list, so a model had to pick something else.",
    why="The owner asked for the chart types of a published overview, all working, and for a better way to pick the right one for the information at hand.",
    cost="The page grew by 0.1 MB. A model now reads a longer list of types when it chooses one. The points in best.py are my judgement, written down as rules; they have not been measured with readers. Forms that catch the eye more than they inform, "
         "such as round bars and streams, come only when somebody names them. A sound choice of form does not make invented figures true.",
    checked="Every type drawn in the real page, wide, and a dozen of them narrow, and looked at; every form a chart offers was turned to and back by a test, with a part picked in each. About a hundred new tests in both languages for names, refusals, loose "
            "data and the choice. The first pictures showed totals of a set that read as if they were only outside the overlap, and that was corrected. No real model has filled in the new forms yet.",
    files=("src/arnold/visual/charts.py", "src/arnold/visual/best.py", "src/arnold/visual/chart_normalize.py", "src/arnold/visual/web/forms.js", "src/arnold/visual/web/forms_parts.js", "src/arnold/visual/web/forms_time.js"),
    see=("part.visual", "decision.data-not-code"),
    words="chart types charts graph venn gantt violin candlestick slope waffle sankey chord choose best form gráfico tipos de gráfico escolha melhor forma",
    draw=(
        draw.system("How I pick a chart", "From the figures and the question to a form.",
                    [("ask", "The question", "What do you want to know?", "person", "in"), ("data", "The figures", "A table, amounts, points, sets, tasks.", "table", "in"),
                     ("can", "What can be drawn", "Forms that would mislead drop out.", "filter", "pick"), ("points", "Points", "For the shape of the data and for the question.", "gear", "pick"),
                     ("stay", "Clearly better?", "Two points more, or the first choice stays.", "lock", "pick"), ("page", "The page", "Draws it, and says why in the menu.", "chart", "out"),
                     ("menu", "Your turn", "Every other honest form, one click away.", "screen", "out")],
                    [("ask", "points", "wants"), ("data", "can", "shape"), ("can", "points", "candidates"), ("points", "stay", "best"), ("stay", "page", "form and reason"), ("page", "menu", "other forms")],
                    [("An interest rate", [("ask", "Ask", "How did the interest rate change?"), ("data", "Read", "Ten years, and the same value several years in a row."), ("can", "Sort out", "It is one series in time, so a pie is out."),
                                           ("points", "Weigh", "A value that holds and then jumps is best drawn as steps."), ("stay", "Compare", "Steps win over the bars that were chosen first."), ("page", "Draw", "Each jump stands at its year.")]),
                     ("Two moments", [("ask", "Ask", "Which countries grew between 1990 and 2020?"), ("data", "Read", "Many names, and exactly two moments."), ("points", "Weigh", "One line for each country shows who rose and who fell."),
                                      ("page", "Draw", "A slope chart, with names at both ends."), ("menu", "Turn", "You can still see it as bars or as a table.")])],
                    [("in", "What comes in"), ("pick", "The choice"), ("out", "What you see")]),
        draw.graph("Which form for which question", "The main roads. The points weigh more than this.",
                   [("s", "What is it?", "The shape of the data decides first.", "start"), ("t", "In time?", "Years, months, hours.", "decision"), ("h", "Does it hold?", "The same value for a while.", "decision"),
                    ("step", "Steps", "Rates, prices, limits.", "end"), ("line", "Line", "One or a few courses.", "end"), ("w", "Parts of a whole?", "They add up to a hundred.", "decision"), ("ring", "Ring or squares", "Few parts.", "end"),
                    ("m", "Many measurements?", "Loose values, not one each.", "decision"), ("v", "Violin or swarm", "Their spread is the message.", "end"), ("b", "Bars or dots", "Names on one scale.", "end")],
                   [("s", "t"), ("t", "h", "yes"), ("h", "step", "yes"), ("h", "line", "no"), ("t", "w", "no"), ("w", "ring", "yes"), ("w", "m", "no"), ("m", "v", "yes"), ("m", "b", "no")]),
        draw.chart("bar_stacked", "Chart types I can draw", "Counted by the data they need: 28 before, 80 now.",
                   ["Tables", "Amounts", "Points", "Grids and links", "Measurements", "Targets, sets, plans"], [("Before", [15, 6, 3, 2, 1, 1]), ("New", [22, 10, 4, 5, 7, 4])], unit="types", source="Counted in the catalogue of 0.73 and 0.74"),
        draw.versus("What the same figures become", "The form the choice rules of each version leave for the same data.", ["0.73", "0.74"],
                    [("A rate that holds, then jumps", "A sloping line", "Steps"), ("Sales against a target", "Two bars side by side", "A bullet chart with the target marked"), ("Seven lines", "Seven crossing lines", "Seven small charts"),
                     ("A whale beside a dog", "One bar and a sliver", "Circles of matching area"), ("A Venn diagram, by name", "Not in my list of types", "Drawn")]),
    ),
)
