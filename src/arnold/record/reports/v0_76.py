"""0.76: the models as cards, in four arrangements, with the logos of their makers."""
from .. import draw
from . import Report

REPORT = Report(
    version="0.76",
    short="Models are shown as cards with their maker's logo, in four views: a grid, a carousel, one large card, or a list. The cards glide to their new places when something changes. Fifty search results appear in about a tenth of the time they took.",
    deep="My models and Discover hand their models to one surface, the deck. It works out where every card belongs for the chosen view: columns of at least 236 pixels in the grid, a fan with one in front in the carousel, one large card over a strip of small ones, or lines. "
         "A card has a place it goes to and a place it comes from. When the number of columns changes, a filter is applied or another view is chosen, every card glides from where it stands on the screen to its new place in a third of a second. "
         "A change of width that keeps the columns is followed at once, without a glide.\n"
         "The deck paints the cards itself and only those in sight, about ten of fifty. At rest it asks for no frames. With reduced motion everything stands in its place at once. "
         "One setting holds the view for both pages.\n"
         "The logo is found by the model's name first and by its architecture last. A maker without a logo shows the first letter of the model's name.",
    before="Both pages were one long list. Every model was a small construction of about ten widgets, and all of them were laid out again at each step of a window being resized. Twenty-eight makers had a logo; the other models showed the sign of their category.",
    why="The owner asked for a grid of cards with logos as the normal view, other views to choose from, everything rearranging in real time with animations, and no stutter while the window changes size.",
    cost="A card shows less than a line did: 'More info' is a click on the card instead of a button of its own. A screen reader hears the names of the models as one description, not card by card. "
         "Resizing the whole window still takes about 19 milliseconds a step when drawn without the graphics card; the cards are a fifth of that, the rest belongs to the window.",
    checked="Measured offscreen with fifty search results, the old and the new version one after the other on the same computer. Tests check that cards never overlap at five widths, that a glide starts where the card stood and ends in its place, "
            "that only cards in sight are painted, and that the mouse and the keyboard open the right one. Looked at in all four views, in a normal and in the smallest window. Nobody has seen it move in the real window yet.",
    files=("src/arnold/ui/model_deck.py", "src/arnold/ui/model_library.py", "src/arnold/ui/models_page.py", "src/arnold/ui/brands.py", "tests/test_model_deck.py"),
    see=("version.0.75",),
    words="models page cards grid carousel hero list view logo icon maker discover my models modelos cartões grade carrossel lista logotipo ícone descobrir",
    draw=(
        draw.system("How a card finds its place", "From a list of models to cards that glide.",
                    [("lib", "My models", "What is on this computer.", "database", "what"), ("hub", "Discover", "What a search found.", "globe", "what"), ("filter", "Filters", "Leave out what does not match.", "filter", "what"),
                     ("view", "Chosen view", "Grid, carousel, large, list.", "gear", "where"), ("place", "Places", "One rectangle for each card.", "document", "where"), ("glide", "Glide", "From the old place to the new.", "clock", "show"),
                     ("paint", "Painter", "Draws only what is in sight.", "screen", "show")],
                    [("lib", "filter", "models"), ("hub", "filter", "results"), ("filter", "place", "what is left"), ("view", "place", "arrangement"), ("place", "glide", "new places"), ("glide", "paint", "each frame")],
                    [("You choose another view", [("view", "Choose", "You press one of the four small buttons."), ("place", "Work out", "Every card gets a new place, with simple arithmetic."),
                                                  ("glide", "Move", "The cards set off from where they stand on the screen."), ("paint", "Draw", "Only the cards in sight are drawn, then everything rests.")]),
                     ("You resize the window", [("place", "Work out", "The width decides how many columns there is room for."), ("glide", "Decide", "The same number of columns is followed at once, another number makes the cards glide."),
                                                ("paint", "Draw", "The cards take a few milliseconds a frame.")])],
                    [("what", "Which models"), ("where", "Where"), ("show", "On the screen")]),
        draw.chart("bar_grouped", "Less waiting, a steadier window", "The Discover page with fifty results.", ["Results appear", "Resize step", "Slow resize step"],
                   [("0.75", [276, 21.9, 27.1]), ("0.76", [26, 18.5, 20.8])], unit="ms", source="measured offscreen at 1300 by 820, median and 95th percentile of 80 steps"),
        draw.numbers("The deck in figures", "What it holds and what it takes.", [("Views", 4), ("Makers with a logo", 61), ("Cards drawn", 12, "", "at most, of fifty, in a window of usual size"), ("Glide", 0.34, "s")]),
        draw.versus("The models pages", "Before and after.", ["0.75", "0.76"],
                    [("Arrangement", "One list", "Four, one choice for both"), ("Another width", "Everything laid out again", "Cards glide to new columns"), ("Makers with a logo", "28", "61"),
                     ("Maker unknown", "Sign of the category", "First letter of the name"), ("Many filters", "Squeezed into one line", "Wrap onto the next")]),
    ),
)
