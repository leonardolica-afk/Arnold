"""0.94: the map of the notes lives while nothing happens, its names leave a crowd, and its height is the owner's."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.94",
    short="The map of your notes is no longer a still picture. Its dots drift a little, lights wander along the links, and what you drag pulls its neighbours along. "
          "When you zoom out, names leave the crowded places first, until only the groups speak. And the line under the map can be dragged, so it gets as much room as you want.",
    deep="Movement that never stops must cost little, or it takes time away from my thinking. So I split the picture: names, key and the glow behind the groups stand still and are drawn once; only dots, lines and lights are drawn again. "
         "I also measure what a picture costs, and draw a large map less often, so that all of it stays under an eighth of one processor core. When you look at another program, I do not draw at all, and afterwards the map goes on where it stopped.\n"
         "Whether a name is shown depends on the room around its dot, not on the zoom alone: I take the mean way to its three nearest neighbours. A dot with many links keeps its name in a tighter place than one with few, so the last names to go are the landmarks. Between leaving and coming back there is a small margin, so that no name flickers at the border.\n"
         "The places themselves never move. A dot is only seen a few pixels beside its place, and a click still hits what you see.",
    before="Everything on the map moved once and then stood still. Names were left out only where two of them would have touched, so a small map was full of them. The map always took three fifths of the height.",
    why="My owner asked for all three: a boundary to drag, more life, and names that go when they are in the way.",
    cost="While you look at the map, it draws up to 30 pictures a second. That is work the computer did not have before; \"Quiet movement\" in the map's appearance ends it.",
    checked="Fourteen checks were written for it: the drift, the rest when nobody looks, the still layers, the lights, the leaning, the names, and both boundaries. I looked at the map of an invented vault at four zooms and three sizes. "
            "The figures were measured off the screen with invented notes. Nobody has seen it move in the running app yet, and its load beside the big model is not measured.",
    files=("src/arnold/ui/knowledge_graph.py", "src/arnold/ui/knowledge_page.py", "src/arnold/ui/map_look.py", "tests/test_knowledge_map.py"),
    see=("part.knowledge", "part.window"),
    words="map notes knowledge graph animation idle movement zoom names labels boundary height drag groups mapa notas conhecimento animação movimento nomes altura arrastar grupos",
    draw=(
        draw.system("One picture of the living map", "What is drawn again, and what is not.",
                    [("clock", "The beat", "Up to 30 times a second.", "clock"), ("look", "Is anybody looking?", "Hidden, or another program in front?", "eye"), ("still", "What stands still", "Names, key, the glow behind the groups.", "layers", "kept"),
                     ("move", "What moves", "Dots, lines, lights, circling facts.", "wave", "new"), ("cost", "What it cost", "Measured each time.", "chart"), ("map", "The map", "What you see.", "screen")],
                    [("clock", "look"), ("look", "move", "yes"), ("still", "map", "copied"), ("move", "map", "drawn"), ("map", "cost"), ("cost", "clock", "faster or slower", "back")],
                    [("You look at it", [("clock", "Tick", "Time for the next picture."), ("look", "Look", "The map is visible and in front."), ("move", "Move", "Each dot drifts a little further around its place."), ("still", "Reuse", "Names and glow are taken from last time."), ("map", "Show", "The new picture is there."), ("cost", "Measure", "A large map is asked less often.")]),
                     ("You look elsewhere", [("clock", "Tick", "Time for the next picture."), ("look", "Look", "Another program is in front."), ("map", "Rest", "It stands still, and nothing is computed until you are back.")])],
                    [("kept", "Drawn once"), ("new", "Drawn each time")]),
        draw.chart("bar_grouped", "What one picture of the map costs", "The same invented notes, before and after: about 60 % less.", ["45 notes, small", "45 notes, large", "200 notes, small", "200 notes, large"],
                   [("0.93", [5.6, 8.0, 23.8, 30.1]), ("0.94", [2.1, 3.5, 8.9, 11.4])], x="Map", y="Milliseconds", source="Measured off the screen with invented notes, December 2026."),
        draw.graph("Does this dot say its name?", "Asked for every dot whenever you zoom.", [("a", "A dot", "One of your notes.", "start"), ("b", "Open, or under the pointer?", "Or linked to the one you point at.", "decision"), ("c", "Room around it?", "The mean way to its three nearest neighbours.", "decision"),
                                                                                           ("d", "Many links?", "Then less room is enough.", "decision"), ("e", "Its name is shown", "It fades in, in a fifth of a second.", "end"), ("f", "No name", "Far out, its group says its own instead.", "end")],
                   [("a", "b"), ("b", "e", "yes"), ("b", "c", "no"), ("c", "e", "yes"), ("c", "d", "little"), ("d", "e", "yes"), ("d", "f", "no")]),
        draw.versus("The map of your notes", "Before and now.", ["Until 0.93", "Since 0.94"],
                    [("While nothing happens", "Stands still", "Drifts, breathes, sends lights"), ("Zoomed out", "Full of names", "Landmarks, then groups"), ("Its height", "Three fifths", "What you drag it to"), ("Dragging a dot", "It moves alone", "Its neighbours lean after it"), ("Another program in front", "Stands still", "Costs nothing")]),
    ),
)
