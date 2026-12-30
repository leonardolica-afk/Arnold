"""A built-in gallery for "show me what you can draw" requests (no model, nothing invented).

Asked for examples of charts, diagrams or 3D views, a small model used to pick one type and make
up its data, and often failed (a heatmap without a matrix) while its text promised visuals that
never came. The gallery is a fixed board of varied, valid visuals; data panels are labelled
"Example data", so nothing passes for a fact. The model only describes what is on screen.
"""
from __future__ import annotations

import re

from . import chem, labs, templates

SHOWCASE = re.compile(
    r"\b(?:(?:show|give)\s+me\s+(?:some\s+)?(?:examples?|samples?|a\s+demo|what\s+(?:you\s+)?can)|"
    r"what\s+(?:kinds?\s+of\s+)?(?:visuals?|charts?|graphs?|diagrams?)\s+can\s+you|"
    r"what\s+can\s+(?:you|your\s+visual\s+engine)\s+(?:draw|show|render|visuali[sz]e|do\s+visually)|"
    r"(?:show|demo|demonstrate)\s+(?:me\s+)?(?:your|the)\s+visual(?:s|\s+engine)|"
    r"(?:mostre|me\s+mostre|mostra)\s+(?:alguns\s+|uns\s+)?exemplos|"
    r"o\s+que\s+(?:voc[eê]\s+)?(?:consegue|pode)\s+(?:desenhar|mostrar|visualizar))", re.I)
VISUAL_WORDS = re.compile(r"\b(charts?|graphs?|diagrams?|visual\w*|3d|plots?|maps?|gr[aá]ficos?|diagramas?|"
                          r"visualiza\w*|tree\.?js|three\.?js|engine|motor)\b", re.I)


def wants_gallery(text: str) -> bool:
    """Examples of what the visual engine can draw (not a question about a subject)."""
    return bool(SHOWCASE.search(text or "")) and bool(VISUAL_WORDS.search(text or ""))


def board(pt: bool = False) -> dict:
    src = "Dados de exemplo (não reais)" if pt else "Example data (not real)"
    months = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun"] if pt else ["Jan", "Feb", "Mar", "Apr", "May", "Jun"]
    line = {"version": 2, "kind": "plot", "chart": "line", "illustrative": True, "source": src,
            "title": "Gráfico de linhas" if pt else "Line chart",
            "summary": "Duas séries ao longo de seis meses." if pt else "Two series over six months.",
            "categories": months,
            "series": [{"name": "A", "values": [12, 15, 14, 19, 23, 26]},
                       {"name": "B", "values": [9, 11, 13, 12, 15, 17]}]}
    kinds = [("charts", "Gráficos" if pt else "Charts", "Linhas, barras, pizza, dispersão, mapa de calor…" if pt
              else "Line, bar, pie, scatter, heatmap, sankey and more."),
             ("diagrams", "Diagramas" if pt else "Diagrams", "Fluxos, mapas mentais, hierarquias, ciclos." if pt
              else "Flows, mind maps, hierarchies, cycles."),
             ("geo", "Globo e mapas" if pt else "Globe and maps", "Países, capitais e rotas." if pt
              else "Countries, capitals and routes."),
             ("scenes", "Cenas 3D" if pt else "3D scenes", "Moléculas, átomos, sistema solar, modelos e superfícies 3D."
              if pt else "Molecules, atoms, the solar system, 3D models and surfaces."),
             ("labs", "Laboratórios" if pt else "Live labs",
              f"{len(labs.LABS)} simulações interativas: ondas, gravidade, fluidos, luz, algoritmos." if pt
              else f"{len(labs.LABS)} interactive simulations: waves, gravity, fluids, light, algorithms."),
             ("maths", "Matemática" if pt else "Maths", "Fórmulas, contas passo a passo e animações." if pt
              else "Formulas, working step by step and moving proofs."),
             ("lessons", "Lições" if pt else "Lessons", "Explicações curtas com perguntas para tentar." if pt
              else "Short explanations with questions to try."),
             ("logic", "Lógica" if pt else "Logic", "Circuitos e tabelas-verdade." if pt
              else "Circuits and truth tables."),
             ("sheets", "Planilhas" if pt else "Data sheets", "Tabelas com fórmulas, totais e gráfico." if pt
              else "Tables with formulas, totals and a chart."),
             ("time", "Calendários e linhas do tempo" if pt else "Calendars and timelines",
              "Meses, semanas, eras e agendas." if pt else "Months, weeks, eras and schedules."),
             ("info", "Tabelas e números" if pt else "Tables and figures", "Comparações e números-chave." if pt
              else "Comparisons and key figures.")]
    root = "Motor visual" if pt else "Visual engine"
    mind = {"version": 2, "kind": "graph", "layout": "radial",
            "title": "O que posso desenhar" if pt else "What I can draw",
            "summary": "Os tipos de visual do motor." if pt else "The kinds of visual the engine draws.",
            "nodes": [{"id": "engine", "label": root, "detail": root}] +
                     [{"id": i, "label": label, "detail": detail} for i, label, detail in kinds],
            "edges": [{"source": "engine", "target": i} for i, _, _ in kinds]}
    globe = templates.globe_for(["076", "380", "392"], pt, title="Globo 3D" if pt else "3D globe")
    molecule = chem.molecule("caffeine", pt)
    return {"version": 2, "kind": "board",
            "title": "Exemplos do motor visual" if pt else "Visual engine examples",
            "summary": ("Um gráfico, um mapa mental, um globo e uma molécula 3D." if pt
                        else "A chart, a mind map, a globe and a 3D molecule."),
            "panels": [line, mind, globe, molecule]}


def note(pt: bool = False) -> str:
    return ("A gallery of four example visuals is on screen: a line chart of example data (not real), a mind map "
            "of the kinds of visual you can draw, a 3D globe highlighting Brazil, Italy and Japan, and an "
            "interactive 3D ball-and-stick model of the caffeine molecule. Describe exactly these four briefly and "
            "invite the user to ask about a "
            "real topic; the Library page holds an example of every kind you can draw. Do not promise or describe any other visual, live data or feature.")
