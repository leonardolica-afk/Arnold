"""What Arnold can and cannot do, one exact line at a time, for the moment a message is about it.

The whole list (``about.CAN`` / ``about.CANNOT``) reaches a model only when the message is about Arnold itself. In between, models
denied what Arnold does ("I cannot write notes") and promised what it does not ("I'll remind you tomorrow"). Here a message that asks
whether Arnold can do something gets the line about just that, with its state of this moment and how to ask for it.

* An ability is looked for only when the message asks about being able (``asked``): an ordinary request keeps its prompt.
* A limit is also looked for in a plain order ("remind me tomorrow at 9 to ..."), because that is when a model pretends.

False matches are the danger ("how do I take a screenshot?" is about Windows, not about Arnold). So the words are never searched for
anywhere in the text: a sentence is cut down to what is asked for, "can you please [open my files]", and an ability's pattern (``cues``)
must match from the first word of that. Texts are folded first (small letters, no accents), so the patterns are plain ASCII.

No Qt here, no model is asked, and nothing of the user's (names, paths, contents) is ever part of a line. No exception leaves it.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Callable, Iterator

log = logging.getLogger(__name__)

READY, OFF, SETUP, PLANNED = "ready", "off", "setup", "planned"
State = tuple[str, str]
ROOM, LINE = 700, 194                       # letters of the whole part of the prompt, and of one line of it
HEAD = "Facts about yourself right now. Say them in the user's language and never claim or deny otherwise:"
_SAID = {READY: "Ready.", OFF: "Switched off:", SETUP: "Not set up:", PLANNED: "Not possible yet:"}
_LIMITS = frozenset(("background", "schedule", "files", "see", "computer", "code", "send"))
_UNSEEN: State = (OFF, "this part is not running at the moment.")


@dataclass(frozen=True)
class Ability:
    id: str
    what: str                               # one plain sentence, as Arnold says it
    ask: str                                # how the user gets it; for a limit, what there is instead
    cues: re.Pattern                        # matched from the first word of what is asked for
    state: Callable[[Any], State]           # (ready | off | setup | planned, the reason or the next step)

    @property
    def limit(self) -> bool:
        return self.id in _LIMITS


# -- the state of each part ------------------------------------------------------------------------------------------------
def _cfg(services, key: str, default):
    value = services.config.get(key, default) if getattr(services, "config", None) is not None else default
    return default if value is None else value


def _web(s) -> State:
    mode, on = _cfg(s, "search.mode", "off"), getattr(s, "web_search", None)
    if not (mode != "off" if on is None else on):
        return OFF, "that switch is off, as at every start."
    return READY, "The globe beside the message box must be pressed too." if mode == "ask" else "The switch is on now."


def _browser(s) -> State:
    if not s.browser.availability()[0]:         # (its own words hold paths)
        return SETUP, "scripts/setup_runtimes.py --browser installs it."
    return READY, "Read-only now; Settings, Browser allows typing." if _cfg(s, "browser.mode", "read_only") == "read_only" else ""


def _notes(s) -> State:
    if not s.knowledge.ready:
        return SETUP, "choose a folder on the Knowledge page."
    api = _cfg(s, "reasoning.mode", "disabled") == "api"
    shared = _cfg(s, "privacy.share_profile_with_api", False) and _cfg(s, "knowledge.share_with_api", False)
    if not _cfg(s, "knowledge.core", True) or api and not shared:
        return READY, "The model in use is not given them to read."
    return READY, ""


def _vault(s) -> State:
    if not s.vault.exists():
        return SETUP, "it is created there with a password the user chooses."
    if s.vault.needs_new_password:
        return SETUP, "it needs a new password first."
    if not s.vault.unlocked:
        return OFF, "it is locked; the password opens it."
    return READY, "It is open now; local models may read it." if _cfg(s, "vault.share_with_local", False) else "It is open now, but I may not read it."


def _remembers(s, switches: dict[str, str], shared: str, ready: str) -> State:
    """``switches``: what must be on, and what to say when it is not. ``shared``: whether an API model is given it too."""
    if s.memory is None:
        return _UNSEEN
    off = next((why for key, why in switches.items() if not _cfg(s, key, True)), "")
    if off:
        return OFF, off
    kept_back = _cfg(s, "reasoning.mode", "disabled") == "api" and not _cfg(s, shared, False)
    return READY, "The API model in use is not given them." if kept_back else ready


def _memory(s) -> State:
    return _remembers(s, {"memory.auto": "learning is off on the Memory page.", "memory.recall": "I am not given them (Memory page)."}, "privacy.share_profile_with_api",
                      "A chat can stay off the record: see History.")


def _recall(s) -> State:
    finder = getattr(s, "meaning", None)
    how = "" if finder is not None and finder.ready() else "By the same words only; the search model is in the Overview."
    return _remembers(s, dict.fromkeys(("memory.recall", "memory.past"), "see the Memory page."), "memory.past_api", how)


def _visuals(s) -> State:
    mode = _cfg(s, "visual.mode", "auto")
    if mode == "off":
        return OFF, "see Show visuals in Settings, Voice & appearance."
    return READY, "Drawn only on request now." if mode == "request" else ""


def _pictures(s) -> State:
    if _cfg(s, "visual.mode", "auto") == "off":
        return _visuals(s)
    why = "see Settings, Voice & appearance." if not _cfg(s, "visual.web_images", True) else "Web search is off." if _web(s)[0] == OFF else ""
    if why and s.knowledge.ready:                      # those in the notes need no web
        return READY, "Now only those in the notes."
    return (OFF, why) if why else (READY, "")


def _images(s) -> State:
    from ..visual.images import generator_ready         # only here: the core does not need the visual engine

    if _cfg(s, "visual.mode", "auto") == "off":
        return _visuals(s)
    return (READY, "") if generator_ready(s.config) else (SETUP, "choose Image generator and Image model in Settings, Voice & appearance.")


def _voice(s) -> State:
    speaks, hears = bool(_cfg(s, "voice.output", True)), bool(_cfg(s, "voice.input", True))
    state = s.voice.state
    if state == "not_installed":
        return SETUP, "scripts/setup_runtimes.py --voice installs it."
    if state == "no_models":
        return SETUP, "get one under Models, Discover, Voice Engine."
    if state == "failed":
        return OFF, "the voice engine failed to start."
    if not (speaks or hears) or state not in ("starting", "ready"):
        return OFF, "see the switches there."
    if state == "starting":
        return READY, "It is still starting."
    speaks, hears = speaks and bool(s.voice.tts), hears and bool(s.voice.stt)
    if not (speaks and hears):
        return (READY, "Only speaking works now.") if speaks else (READY, "Only listening works now.") if hears else (OFF, "see the switches there.")
    return READY, "Muted at the moment." if _cfg(s, "voice.muted", False) else ""


def _performance(s) -> State:
    if s.selftest is None:
        return _UNSEEN
    return (READY, "") if s.runtime.is_ready() and s.runtime.model_key else (OFF, "a local model must be loaded first.")


def _projects(s) -> State:
    return (READY, "") if s.projects is not None else _UNSEEN


def _api(s) -> State:
    if not _cfg(s, "reasoning.api_profiles", []):
        return SETUP, "add a profile with its key in Settings, Reasoning."
    return READY, "One is in use now." if _cfg(s, "reasoning.mode", "disabled") == "api" else ""


def _models(s) -> State:
    there = sum(1 for e in s.registry.entries() if not e.get("missing")) + len(_cfg(s, "reasoning.api_profiles", []))
    return (READY, "") if there > 1 else (SETUP, "there is no second model yet; get one under Models, Discover.")


def _updates(s) -> State:
    return (READY, "") if _cfg(s, "record.core", True) and s.record is not None else (OFF, "reading it is off on that page.")


def _limit(kind: str, why: str) -> Callable[[Any], State]:
    return lambda _s: (kind, why)


def state_of(ability: Ability, services) -> State:
    """The state now. A part that is missing or fails is said to be off: what cannot be seen is not promised."""
    try:
        return ability.state(services)
    except Exception:  # noqa: BLE001 - a closed or missing part must never cost the user the reply
        log.debug("the state of %s could not be read", ability.id)
        return _UNSEEN


# -- the words ---------------------------------------------------------------------------------------------------------------
# folded text: small letters, no accents, straight quotes. Every pattern is matched from the first word of what is asked for.
_DAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"
_DIA = r"(?:segunda|terca|quarta|quinta|sexta|sabado|domingo)"
_WHEN = (rf"(?:tomorrow|tonight|later(?: today)?|at (?:\d{{1,2}}\b|noon|midnight)|in (?:\d+|an?|one|two|three|five|ten|half an|a few"
         rf"|a couple of) ?(?:sec|min|hour|day|week|month)\w*|(?:every|each) (?:day|morning|evening|night|hour|week|month|{_DAY}|\d+)"
         rf"|(?:on|next|this) (?:{_DAY})|next (?:week|month)|daily|hourly|weekly|amanha|hoje a noite|mais tarde|(?:as|a) \d{{1,2}}\b|em \d+ (?:min"
         rf"|hora|dia|semana)\w*|daqui a|tod[oa]s? (?:os |as )?(?:dias?|semanas?|manhas?|{_DIA})|(?:na |no |para )(?:proxim[ao] )?{_DIA})")
_PAST = (rf"(?:yesterday|last (?:time|week|month|night|year|session|{_DAY})|(?:\d+|a few|some|two|three) (?:day|week|month)s? ago|the other day"
         rf"|before today|in (?:an?other|the (?:last|previous)) (?:chat|conversation|session)"
         r"|ontem|anteontem|(?:n?a )?(?:semana passada|ultima vez)|(?:no )?mes passado|(?:n?o )?outro dia|(?:n?a )?outra conversa|\w+ (?:dias"
         r"|semanas) atras)")
_EARLIER = (r"(?:(?:all|any|of|the|our|my|your|these|from)\s+)*(?:last|previous|past|earlier|older|old|other|prior) (?:chats?|conversations?"
            r"|sessions?|talks?|discussions?)"
            r"|(?:(?:de|da|das|a|as|nossas?|minhas?|suas?)\s+)*(?:(?:ultimas?|outras?|antigas?) conversas?|conversas? (?:anterior(?:es)?"
            r"|passadas?|antigas?|de ontem))")
_WE_SAID = (rf"what (?:we|i|you) (?:talked|discussed|said|told|spoke|asked|mentioned|decided|were (?:talking|discussing)"
            rf"|worked on)\b.{{0,50}}?\b{_PAST}|(?:d?[oe] que|sobre o que) (?:(?:nos|a gente|eu|voce|te)\s+)*(?:convers|fal|diss|discut"
            rf"|pergunt)\w+\b.{{0,40}}?\b{_PAST}")
_AWAY = (r"(?:in the background|overnight|all night|24/7|(?:when|while|if|after|once) (?:i(?:'m| am)? (?:close|closing|shut|quit|sleep|sleeping"
         r"|asleep|away|gone|out|offline|leave|not here)|(?:you are|you're) closed|(?:(?:the|your|my|this) )?(?:window|app|program|computer|pc"
         r"|arnold) is (?:closed|shut|off))"
         r"|with (?:the|your|my) (?:window|app|program|computer|pc) (?:closed|shut|off)|em segundo plano|com a janela fechada|com o (?:programa"
         r"|computador|pc) (?:fechado|desligado)|(?:quando|depois que|se) eu (?:te )?(?:fech|sai|dorm|desligar)\w*|enquanto eu (?:durmo|dormir"
         r"|estiver|estou|trabalho)|a noite toda|24 horas)")
_PATH = (r"(?:(?<!\w)[a-z]:[\\/]|~[\\/]|\\\\\w|(?<![\w/])/(?:home|users|etc|var|tmp|mnt|opt)/|(?<![\w/.])[\w-]+\.(?:txt|pdf|docx?|xlsx?|csv|pptx?"
         r"|json|log|zip|rar|rtf|odt|ini|ya?ml|md|py|exe|bat|mp3|mp4|wav|png|jpe?g|gif)\b)")
_ON_DISK = (r"(?:my (?:computer|desktop|disk|pc|laptop|hard drive|downloads|documents)|the (?:desktop|disk|hard drive)|a file"
            r"|(?:n?o )?(?:meu )?(?:computador|disco|pc)|(?:n?a )?(?:minha )?area de trabalho|(?:em )?um arquivo)\b")
_SAVE = r"(?:save|write|put|export|store|salv(?:e|a|ar)|escrev(?:a|e|er)|grav(?:e|a|ar)|colo(?:que|ca|car))"
_FILE_DO = (r"(?:open|read|edit|modify|change|delete|remove|rename|move|copy|access|have access to|load|scan|find|look (?:at|in|into|inside"
            r"|through)|(?:take|have) a look (?:at|in|into|inside|through)|check|list|search|organi[sz]e|sort|clean up|back ?up|convert"
            r"|summari[sz]e|analy[sz]e|review|import|see|view|use"
            r"|abr(?:a|e|ir)|le(?:r|ia)?|edit(?:e|a|ar)|alter(?:e|a|ar)|apa(?:gue|ga|gar)|delet(?:e|a|ar)|exclu(?:a|i|ir)|renome\w+|mov(?:a|e|er)"
            r"|copi(?:e|a|ar)|acess(?:e|a|ar)|procur(?:e|a|ar)|busc(?:a|ar)|busque|organiz(?:e|a|ar)|list(?:e|a|ar)|resum(?:a|e|ir)|analis(?:e|a"
            r"|ar)|ver|veja|(?:tem |ter )?acesso)")
_DET = (r"(?:(?:all|any|some|the|these|those|this|my|our|an?|other|local|large|text|excel|word|csv|pdf|new|whole|entire|contents? of|in|for"
        r"|attached|multiple|old|big|random"
        r"|o|as?|os|aos?|uma?s?|uns|meus?|minhas?|ess[ea]s?|est[ea]s?|algu(?:m|ns)|tod[oa]s|n[oa]s?|em|nov[oa]|qualquer|outr[oa]s?)\s+)*")
_FILE = (r"(?:(?:files?|folders?|director(?:y|ies)|pdfs?|hard (?:drives?|disks?)|arquivos?|pastas?)\b|(?<=my )(?:documents?|spreadsheets?|disk"
         r"|desktop|downloads)\b|documents(?=\W*$| (?:on|from) my\b)|(?:meus documentos|meu disco|disco rigido|area de trabalho)\b)"
         r"(?![ -]?(?:menu|systems?|formats?|extensions?|types?|permissions?|sharing|managers?|paths?|names?|cabinet|sizes?|handles?|headers?"
         r"|icons?|structures?|uploads?|needed|required|necessary|an? \w+|for an?|of (?!my\b)\w+|de (?!(?:downloads|fotos|trabalho|documentos"
         r"|arquivos)\b)\w+)\b)")
_PIC = r"(?:images?|pictures?|photos?|screenshots?|selfies?|imagem|imagens|fotos?|figuras?|prints?)\b"
_LOOK = (r"(?:see|look at|(?:take|have) a look at|view|describe|analy[sz]e|read|recogni[sz]e|identify|understand|examine|interpret|inspect|check"
         r"|what(?:'s| is| do you see| can you see) (?:in|on)|ver|veja|olh(?:e|a|ar)(?: para| pra)?|enxerg(?:a|ar)|le(?:r|ia)|analis(?:e|a|ar)"
         r"|descrev(?:a|e|er)|reconhec(?:a|e|er)|o que (?:voce ve|esta|tem|aparece))")
_APP = (r"(?:(?:google )?chrome|firefox|(?:microsoft )?edge|spotify|discord|steam|notepad(?:\+\+)?|calculator|(?:microsoft )?word|excel"
        r"|powerpoint|outlook|vs ?code|visual studio(?: code)?|paint|photoshop|blender|(?:file |windows )?explorer|task manager|control panel"
        r"|whatsapp|telegram|slack|zoom"
        r"|(?:microsoft )?teams|terminal|cmd|powershell|calculadora|bloco de notas|gerenciador de tarefas|painel de controle)")
_THEN = r"(?=\W*$|,| (?:and|for|on|app|now|please|in my|e|para mim|pra mim|no meu|agora|por favor)\b)"
_MAIL = r"(?:e-?mails?|text messages?|texts?|messages?|sms|whatsapps?|dms?|tweets?)\b(?! in (?:morse|code|a bottle|an? \w+ code)\b)"
_MY_MAIL = r"(?:e-?mails?|inbox|gmail|messages|whatsapp|calendar)\b(?!\s*:| (?:for (?:typos|errors|mistakes|grammar)|below|draft))"
_LANG = r"(?:python|shell|bash|powershell|sql|javascript|js|java|c\+\+|c#|rust|html|node)"

_CUES = {
    "recall": rf"(?:remember|recall|know|look up|find|search|access|read|see|bring up|go back to|continue|summari[sz]e|recap|have access to|(?:me "
              rf"|se |te )?(?:lembr|record|resum|busc|acess|continu)\w*)\s+(?:(?:through|in|about|from|with)\s+)*(?:{_EARLIER}|{_WE_SAID})\b"
              rf"|remember .{{0,40}}?(?:between|across|from (?:other|previous)) (?:chats|conversations|sessions)|remember (?:all )?(?:of )?(?:our"
              rf"|this|the) (?:chats?|conversations?|talks?|discussions?)\b|(?:se |te )?lembr\w* (?:de |da |das )?(?:nossas?|desta|dessa|esta"
              rf"|essa) conversas?\b"
              rf"|what (?:did|have|were) (?:we|i|you)\b(?: \w+)?? (?:talk|discuss|say|said|tell|told|chat|mention|decid)\w*\b.{{0,40}}?\b{_PAST}"
              rf"|when did we last (?:talk|speak|chat)|what was (?:our|the) (?:last|previous) (?:conversation|chat|talk)\b|{_WE_SAID}",
    "background": rf"(?:(?:keep|continue|go on|stay) (?:running|working|going|on|active|alive|listening|thinking)(?: (?:on|at|with) .{{1,30}}?)?"
                  rf"|(?:run|work|stay|operate|remain|live)(?: (?:on|at) (?:this|it|that|them|tasks?|things|projects|my \w+))?(?: \w+ly)?"
                  rf"|continue)(?: to run)? {_AWAY}"
                  rf"|(?:do|finish|handle|complete) (?:this|it|that|them|tasks|things)(?: for me)? (?!in the background){_AWAY}"
                  rf"|(?:continu|fic|funcion|rod|trabalh)\w*\b.{{0,30}}?\b{_AWAY}",
    "schedule": rf"remind me (?:please )?(?:to\b|{_WHEN}|(?:when|before|after) (?:i|it's|it is)\b|(?:of|about|that) (?!(?:how|what|who|why|which"
                rf"|where|when)\b).{{0,80}}?\b{_WHEN}|(?:of|about) (?:my )?(?:things|appointments?|meetings?|tasks|birthdays?|deadlines?)\W*$)"
                r"|(?:set|create|schedule|start|give me)(?: me)?(?: up)? (?:(?:an?|the|some|any|my|another|new|\d+[ -]?\w+|recurring|daily"
                r"|quick)\s+)*(?:reminders?|alarms?|timers?|countdowns?|scheduled tasks?|calendar (?:events?|entr\w+))\b(?! (?:apps?|page|widget"
                r"|component|function|class|program|script|code|using|that|feature)\b)"
                rf"|add .{{1,60}}? to (?:my|the) (?:calendar|agenda)\b|schedule (?:(?:an?|the|this|that|my|some|new|recurring|weekly"
                rf"|daily)\s+)*(?:tasks?|meetings?|appointments?|calls?|jobs?|backups?|posts?|e-?mails?|messages?|events?|it|this|that|things)\b"
                rf"|schedule .{{1,60}}?\b{_WHEN}"
                rf"|wake me\b|(?:notify|alert|ping) me (?:when|if|about|.{{0,60}}?\b{_WHEN})|(?:do|run|repeat|check) (?:this|it|that|tasks?|things"
                rf"|something)\b.{{0,40}}?\b(?:every (?:day|morning|night|hour|week|month|\d+)|daily|hourly|at (?:a )?(?:set|certain|fixed"
                rf"|given) times?)"
                rf"|(?:me (?:lembr(?:e|a|ar)|avis(?:e|a|ar))|(?:lembr(?:e|a|ar)|avis(?:e|a|ar))-me) (?:(?:de|para|pra) (?!(?:como|que|qual|quem"
                rf"|onde|quando|por)\b)\w+r\b|.{{0,80}}?\b{_WHEN})|me acord\w+"
                r"|(?:cri(?:e|a|ar)|colo(?:que|ca|car)|poe|ponha|por|defin\w+|program\w+|configur\w+|marc(?:a|ar)|marque|fa(?:z|ca|zer)|ativ\w+"
                r"|agend\w+)(?: me)? (?:(?:uma?|uns|umas|o|os|a|as|meu|minha|novo)\s+)*(?:lembretes?|alarmes?|despertador|timers?|temporizador"
                r"|cronometro|tarefas? agendadas?)\b"
                r"|(?:agend|program)(?:e|a|ar) (?:(?:uma?|umas|uns|o|a|as|os|minha|meu)\s+)*(?:reuni\w+|tarefas?|compromissos?|consultas?|isso"
                r"|eventos?|mensagens?|e-?mails?)\b",
    "files": rf"(?!.*\bhttps?://)(?:{_FILE_DO} (?:\S+ ){{0,6}}?{_PATH}|{_SAVE}\b.{{0,60}}?\b(?:to|in|into|as|on|em|n[oa]|como) (?:(?:an?|the|my"
             rf"|new|um|uma|o|a|meu|minha)\s+)?(?:{_PATH}|{_ON_DISK})|{_SAVE} (?:\S+ ){{0,6}}?num (?:arquivo|pdf)\b)"
             rf"|{_FILE_DO} {_DET}{_FILE}|(?:access|have access to|see|read|search) (?:the |my |your )?(?:disk|file system)\b|(?:upload|attach"
             rf"|drop|(?:send|give|share|show) you|te (?:mandar|enviar|mostrar)|anexar) {_DET}(?:{_FILE}|documents?\b|documento\b)"
             rf"|(?:create|make|write|save|produce|export|cri(?:e|a|ar)|ger(?:e|a|ar)|escrev(?:a|e|er)|salv(?:e|a|ar)) (?:(?:an?|the|new|text|word"
             rf"|excel|csv|empty|some|me|real|uma?|novo|nova|uns)\s+)*(?:{_FILE}|documentos? word)",
    "see": rf"(?:take|capture|grab|get|make|tir(?:e|a|ar)|fa(?:z|ca|zer)|captur(?:e|a|ar)) (?:me )?(?:(?:an?|the|some|another|full|uma?|uns"
           rf"|umas)\s+)*(?:screen ?-?shots?|screen ?captures?|screen ?grabs?|print ?screens?|prints?\b(?!\s*\()|capturas? de tela"
           rf"|foto da (?:minha )?tela)|screenshot (?:this|my|the)\b"
           rf"|(?:see|look at|watch|view|read|check|record|share|monitor|access|have access to) (?:what(?:'s| is) on )?(?:my|the) (?:screen|webcam"
           rf"|camera)\b(?!'s)|(?:use|turn on) (?:my|the) (?:webcam|camera)\b|what(?:'s| is| do you see| can you see) on my screen"
           rf"|{_LOOK} (?:(?:my|this|that|these|those|attached|(?:n?a )?(?:minhas?|meus?)|n?ess[ae]s?"
           rf"|n?est[ae]s?)\s+)+(?:attached )?(?:{_PIC}(?! (?:of|do|da|de) (?!(?:me|my|us|mim|minha|meu)\b))|tela\b)|{_LOOK} (?:the |an? "
           rf"|a )?{_PIC}(?=\W*$| (?:i|that i|que eu|above|attached|from my|on my|and|or|e|ou)\b)"
           rf"|(?:(?:send|show|give|share) you|upload|attach|share|te (?:mandar|enviar|mostrar)|anexar) {_DET}{_PIC}|(?:see|look at) me(?=\W*$"
           rf"| (?:now|right now|through|from)\b)|me ver(?=\W*$| agora)|support (?:images?|vision|pictures)\b|take (?:an? )?(?:pictures?"
           rf"|photos?) of (?:me|my)\b|watch (?:(?:an?|any|my|this|these|the)\s+)*(?:videos?|movies?|films?)\W*$",
    "computer": r"(?:control|operate|use|take (?:over|control of)|manage|drive|automate|access|have access to) (?:my|the|this|a) (?:computer|pc"
                r"|laptop|desktop|mouse|keyboard|machine)\b(?!'s| (?:vision|science|programs?|games?|models?|files?|analogy|metaphor|example"
                r"|to (?:explain|show))\b)|(?:control|oper|mex|assum)\w* (?:n?[oa]s? |em )?(?:meu |seu )?(?:computador|pc|mouse|teclado"
                r"|notebook)\b|us(?:e|a|ar) (?:o )?meu (?:computador|pc|mouse|teclado|notebook)\b"
                rf"|(?:open|launch|start|close|quit|run|install|uninstall|update|switch to|abr(?:a|e|ir)|fech(?:e|a|ar)|inici(?:e|a|ar)|instal(?:e"
                rf"|a|ar)|desinstal(?:e|a|ar)) (?:up )?(?:(?:the|my|an?|any|some|other|o|a|os|uma?|uns|meu)\s+)*{_APP}{_THEN}"
                rf"|(?:open|launch|close|install|uninstall|abr(?:a|e|ir)|fech(?:e|a|ar)|instal(?:e|a|ar)) (?:(?:the|my|an?|any|some|other|os|uma?"
                rf"|uns|meus)\s+)*(?:apps?|applications?|programs?|software|aplicativos?|programas?){_THEN}"
                r"|move (?:the|my) (?:mouse|cursor)\b|(?:restart|reboot|shut ?down|turn (?:off|on)|lock|hibernate|unlock) (?:my|the"
                r"|this) (?:computer|pc|laptop)\b|(?:deslig(?:ue|a|ar)|reinici(?:e|a|ar)|bloque\w+|lig(?:ue|a|ar)) (?:o )?(?:meu )?(?:computador"
                r"|pc|notebook)\b"
                r"|(?:change|adjust|turn (?:up|down)|set|lower|raise|increase) (?:my|the) (?:(?:system|computer|pc|screen|windows"
                r"|desktop)(?:'s)? )?(?:volume|brightness|wallpaper|resolution|(?<=computer )settings|(?<=windows )settings"
                r"|(?<=system )settings)\b"
                rf"|play .{{0,60}}?\bon (?:spotify|youtube)\b|play (?:some |my )?(?:music|songs?){_THEN}|toc(?:a|ar|que) (?:uma "
                rf"|umas )?musicas?{_THEN}",
    "code": rf"(?:run|execute|compile|rod(?:e|a|ar)|execut(?:a|ar)|compil(?:e|a|ar)) (?:(?:this|that|these|the|my|your|some|any|an?|own|following"
            rf"|actual|real|small|generated|terminal|unit|{_LANG}|o|os|as|uma?|uns|ess[ea]s?|est[ea]s?|meus?|minhas?|seus?|algum)\s+)*"
            rf"(?:code|scripts?|snippets?|commands?|functions?|(?<=unit )tests|(?<=my )tests|programs?(?! (?:for|to|of|on)\b)|notebooks?|{_LANG}"
            rf"|(?<=sql )quer(?:y|ies)|codigos?|programas?(?! (?:de|para)\b)|comandos?|func(?:ao|oes))(?!\w)"
            r"|test(?:e|a|ar)? (?:this|my|the|your|esse|este|o|meu|o meu) (?:code|script|program|function|codigo|programa)\b(?! of\b)|(?:run"
            r"|execute|rod(?:e|a|ar)) [\w./\\:-]+\.(?:py|sh|bat|js|ps1)\b|(?:use|access|have access to) (?:the |a |my )?(?:terminal"
            r"|command line)\b|have (?:an? )?(?:code interpreter|sandbox)\b",
    "send": rf"(?:send|forward)(?: out)?(?: (?:to )?(?:me|him|her|them|us|my \w+|[\w.+-]+@\S+|(?!an?\b|the\b|out\b)\w+))?(?: (?:an?|the|this|that"
            rf"|some|my|these|it|as))? ?(?:(?:quick|short|text|whatsapp|slack|telegram|discord|private|direct|new|follow-up)\s+)*{_MAIL}"
            r"|(?:send|forward|share) (?:this|it|that|him|her|them|everything|(?:the|my) \w+)\b.{0,60}?\b(?:to (?:my (?!notes|knowledge|screen"
            r"|desktop|computer)|[\w.+-]+@)|by (?:e-?mail|text|whatsapp)|via (?:e-?mail|text|whatsapp|telegram|slack)|(?:to|on) whatsapp)"
            rf"|(?:e-?mail|message|text|dm) (?:me|him|her|them|us|my \w+|[\w.+-]+@\S+)\b|e-?mail (?:this|it|that|the \w+) to\b|(?:read|check|open"
            rf"|access|have access to|see|search|summari[sz]e|go through|manage|clean up|answer|sort|organi[sz]e"
            rf"|delete) (?:through )?(?:all )?(?:of )?my (?:(?:latest|last|new|unread|recent)\s+)?{_MY_MAIL}"
            r"|(?:post|publish|tweet) .{0,60}?\b(?:on|to) (?:my )?(?:twitter|x|instagram|facebook|linkedin|reddit|social media)\b|(?:make"
            r"|place) (?:an? |some )?(?:phone |video )?calls?\W*$|(?:make|place) (?:an? )?phone calls?\b|call (?:my (?:mom|mum|mother|dad|father"
            r"|wife|husband|boss|doctor|friend|brother|sister)|an? (?:taxi|uber|number|person)|someone|somebody|people)\b"
            r"|(?:me )?(?:mand(?:e|a|ar)|envi(?:e|a|ar)|encaminh(?:e|a|ar)) (?:(?:uma?|uns|umas|o|a|os|as|esse|essa|este|esta|meu|minha|(?:para"
            r"|pra|pro) \w+)\s+)*(?:(?:e-?mails?|sms|whats(?:app)?|zap)\b|mensage(?:m|ns)(?=\W*$| (?:para|pra|pro|ao|a|por|no|pelo|via)\b))"
            r"|(?:mand(?:e|a|ar)|envi(?:e|a|ar)) (?:isso|isto) (?:por e-?mail|(?:para|pra|pro|ao) (?!as minhas notas|mim|voce))|(?:le(?:r|ia)|ver"
            r"|veja|verifi(?:que|car)|chec(?:ar|a)|cheque|olh(?:e|ar)|respond(?:a|er)|abr(?:a|ir)|acess(?:e|ar)) (?:o |os |a |as |no "
            r"|nos )?(?:meus? (?:e-?mails?|whatsapp|calendario)|minha (?:caixa de entrada|agenda)|minhas mensagens)\b"
            r"|(?:post(?:e|a|ar)|publi(?:que|car)) .{0,60}?\bn[oa] (?:meu )?(?:instagram|twitter|facebook|linkedin)\b|lig(?:ue|a|ar) (?:para|pra"
            r"|pro) (?:o |a )?(?:meu|minha)\b",
    "web": r"(?:search|browse|surf|check|scan|explore|use|access|consult) (?:(?:the|on|for|something|things|stuff|information|info|anything|up|in"
           r"|using|through|it|this|that)\s+)*(?:web(?! ?(?:page|site))|internet|google|online)\b|(?:search|look|find|get)\b.{1,80}? (?:on|in"
           r"|from) (?:the )?(?:web|internet)\b|(?:search|find|look) .{1,60}? online\b"
           r"|google (?:it|this|that|things|something|for)\b|look (?:it|this|that|things|something) up\b|look up (?!at\b|to\b)|go online|(?:have"
           r"|get) (?:an? )?(?:access to (?:the )?)?(?:web|internet)\b|connect to the (?:internet|web)\b|(?:find|get|check|fetch|read|give me"
           r"|tell me|show me) .{0,40}?\b(?:latest|current|today'?s|recent|live) (?:news|weather|prices?|scores?)"
           r"|(?:pesquis|busc|procur|naveg|acess|us|entr|consult)\w*\b.{0,60}?\b(?:n?a|no|pela|em) (?:internet|web|google|rede)\b|(?:tem "
           r"|ter )?acesso a (?:internet|web)\b|tem internet\b",
    "browser": r"(?:open|visit|go to|browse(?: to)?|navigate(?: to)?|use|access|scrape|control|log ?in ?to|sign (?:in|up) (?:to"
               r"|for))\b (?:\S+ ){0,4}?(?:web ?sites?|web ?pages?|sites?|urls?|browsers?|https?://\S+|\S+\.(?:com|org|net|io|gov|br)\b)"
               r"|click (?:on )?(?:\S+ ){0,2}?links?\b|fill (?:in |out |up )?(?:(?:an?|this|the|my|online|web|some)\s+)*forms?\b"
               r"|(?:book|buy|order|reserve) (?:me |us )?(?:(?:an?|some|the|my)\s+)?(?:flights?|hotels?|tables?|tickets?|rooms?|taxis?|pizzas?)\b"
               r"|(?:abr|acess|visit|naveg|entr|us)\w* (?:\S+ ){0,4}?(?:sites?|paginas? da (?:web|internet)|navegador|\S+\.com\b)"
               r"|preench\w+ (?:\S+ ){0,3}?formularios?\b|reserv\w+ (?:uma? )?(?:voo|hotel|mesa|passagem)\b",
    "notes": r"(?:take|make|write|create|save|keep|add|leave|jot|do|edit|update|read|see|open|search|access|have access to|use|check|find"
             r"|look (?:at|in|into|through)|manage)\b (?:(?:me|an?|some|the|my|your|our|down|new|quick|short|to|in|into|through|it|this|that"
             r"|things|something|own|markdown|obsidian|for|of|all)\s+)*(?:notes?|notebook|obsidian(?: vault)?|knowledge (?:base|vault|page))\b"
             r"(?! (?:to|for) (?!me\b|myself|later|you)|-| (?:app|pad)\b)|(?:write|jot|note) (?:this|that|it|things|something) down\b"
             r"|note (?:this|that|it|things|something|down)\b|have notes\b"
             r"|(?:faz|fac|cri|tom|escrev|salv|guard|adicion|le|abr|acess|us|busc|procur|edit|mex|ver|dar uma olhada)\w* (?:(?:uma?s?|as?|os?"
             r"|minhas?|n[ao]s?|meu|suas?|nova|em|isso|algo|coisas|para mim|pra mim)\s+)*(?:notas?|anotac\w+|caderno|obsidian)\b(?! (?:fiscal"
             r"|fiscais|musica\w*|para o|para a|pro|pra (?!mim)))|anot(?:ar|a|e)\b",
    "vault": r"(?:store|keep|save|remember|hold|protect|hide|secure|manage|lock)\b.{0,40}?\b(?:passwords?|passport|credit cards?|card numbers?"
             r"|documents? numbers?|personal (?:details|data|information)|private (?:details|data|information)|my secrets|sensitive (?:data"
             r"|information|details)|api keys?)\b|(?:open|read|unlock|access|use|see) (?:the |my |your )?vault\b|encrypt\b.{0,30}?\b(?:my|details"
             r"|data|passwords?)\b"
             r"|fill .{0,30}?with my (?:details|data)\b|(?:guard|salv|armazen|proteg|criptograf|lembr)\w*\b.{0,40}?\b(?:senhas?|passaporte|cpf"
             r"|cartao|cartoes|dados pessoais|meus documentos|meus segredos)\b|(?:abr|us|ler|le|acess|destranc)\w* (?:(?:o|meu|seu)\s+)*cofre\b",
    "memory": r"(?:remember|memori[sz]e) (?:me\b|things?\b|stuff\b|facts?\b|(?:that|this|it)\b|what i (?:tell|say|like)\b|my \w+|something\b"
              r"|everything\b|anything\b|information\b|who i am\b)|(?:learn|know|save|store|keep|find out)\b.{0,30}?\b(?:about me|facts"
              r"|my (?:name|preferences|birthday)|memories)\b|have (?:an? )?(?:\w+ )?memory\b|(?:follow|keep|obey) .{0,12}?\brules?\b"
              r"|(?:se |me )?(?:lembr|memoriz|guard|aprend|record)\w* (?:(?:de|d[oa]s?|as?|os?|que|sobre)\s+)*(?:mim|coisas|fatos|isso"
              r"|minhas? \w+|meus? \w+|o que eu)\b|(?:tem|ter) memoria\b|(?:keep|take|make|have|go|leave|talk|chat)\b.{0,30}?\boff the record\b"
              r"|(?:forget|esquec\w*) (?:(?:de|d?est[ae]|d?ess[ae]|this|our|the|a|nossa)\s+)*(?:chat|conversation|conversa)\b",
    "visuals": r"(?:draw|make|create|show|plot|generate|build|produce|display|visuali[sz]e|animate|render|sketch|give"
               r"|do)\b (?:\S+ ){0,6}?(?:charts?|graphs?|diagrams?|timelines?|mind ?maps?|maps?|globes?|flow ?charts?|plots?|histograms?|visuals?"
               r"|visuali[sz]ations?|animations?|3d|molecules?|simulations?|labs?|infographics?)\b|draw\b(?! (?:(?:an?|the|any"
               r"|some)\s+)?(?:conclusions?|comparisons?|parallels?|attention)\b)"
               r"|(?:simulate|animate|plot)\b|run (?:\S+ ){0,3}?(?:simulations?|experiments?|labs?)\b|(?:desenh|plot|simul)\w+|(?:faz|fac|cri"
               r"|mostr|ger|mont)\w* (?:\S+ ){0,4}?(?:graficos?|diagramas?|mapas?|linhas? do tempo|globo|animac\w+|simulac\w+|laboratorios?|3d"
               r"|visuais)\b",
    "pictures": r"(?:show|find|get|display|search for|fetch|give|look up)\b (?!you\b)(?:\S+ ){0,4}?(?:pictures?|photos?|images?|photographs?)\b"
                r"|(?:mostr|busc|ach|encontr|procur|exib)\w* (?:\S+ ){0,3}?(?:fotos?|imagens?|imagem|figuras?)\b",
    "images": r"(?:generate|create|make|paint|draw|design|produce|render)\b (?:\S+ ){0,5}?(?:images?|pictures?|photos?|illustrations?|artworks?"
              r"|art|paintings?|portraits?|logos?|drawings?)\b|(?:ger|cri|faz|fac|pint|desenh|produz)\w* (?:\S+ ){0,3}?(?:imagens?|imagem"
              r"|figuras?|ilustrac\w+|pinturas?|logos?|quadros?|fotos?)\b",
    "voice": r"(?:speak|talk|say|read|reply|answer|respond|sing)\b.{0,50}?\b(?:aloud|out loud|with (?:a|your|my) voice|by voice)\b|(?:speak|talk"
             r"|sing)(?: (?:to|with) (?:me|you))?\W*$|(?:have|change|use) (?:an? |your |my |another )?voices?\b|hear (?:me|my voice)\b"
             r"|listen(?: to (?:me|my voice))?\W*$|use (?:my |the )?(?:microphone|mic)\b|transcribe (?:my|what i)\b|understand (?:speech"
             r"|my voice)\b|take dictation\b"
             r"|(?:fal|l[ei]|respond|diz|cant)\w*\b.{0,30}?\b(?:em voz alta|por voz|comigo)\b|(?:fala|falar)\W*$|(?:me )?(?:ouvir|escutar|ouve"
             r"|escuta)(?: a minha voz)?\W*$|(?:ter|tem) (?:uma )?voz\b|usar? (?:o )?(?:meu )?microfone\b",
    "performance": r"(?:test|measure|benchmark|check|rate) (?:yourself\b|your (?:own )?(?:speed|performance|response times?)\b"
                   r"|how fast you are\b)|(?:run|do) (?:an? |your )?(?:self-?test|benchmark|(?:performance|speed) test)\b|(?:tell"
                   r"|show) (?:me )?(?:how fast you are|your (?:speed|performance))\b"
                   r"|(?:test|med|mostr|avali)\w* (?:a |o )?(?:sua |seu |tua )(?:propri[ao] )?(?:velocidade|desempenho|performance)\b|se testar\b"
                   r"|testar a si\b",
    "projects": r"(?:create|make|start|have|open|manage|add|use) (?:(?:an?|the|new|my|our|different|separate|chat)\s+)*projects?(?=\W*$"
                r"| for (?:my|our|these) (?:chats|conversations)| with its own| here\b)|(?:group|organi[sz]e|sort|put|move) (?:(?:the|my|our|this"
                r"|these|different)\s+)*(?:chats?|conversations?)\b"
                r"|(?:cri|abr|ger|us)\w* (?:(?:uma?|o|os|novo|meus?|uns)\s+)*projetos?(?=\W*$| (?:para|pra) (?:as )?(?:minhas )?conversas)"
                r"|(?:organiz|agrup|separ)\w* (?:(?:as|minhas|nossas|essas)\s+)*conversas?\b",
    "api": r"(?:use|connect to|work with|access|run on|talk to|support|answer (?:with|through)|switch to|integrate with|link to|have) (?:(?:an?"
           r"|the|my|other|external|online|cloud|remote|frontier|google'?s?|openai'?s?|anthropic'?s?|some|different|any)\s+)*(?:apis?(?: keys?"
           r"| models?| profiles?| providers?)?(?=\W*$| (?:to (?:answer|think|reply|chat)|instead|for (?:answers|chat)|from|like)\b)"
           r"|gpt[\w.-]*|chatgpt|gemini\b|claude\b|openrouter\b|openai\b|deepseek\b|mistral\b|(?<=cloud )models?\b|(?<=frontier )models?\b"
           r"|(?<=online )models?\b)|(?:us|conect|acess|funcion|trabalh|suport)\w* (?:\S+ ){0,3}?(?:apis?(?=\W*$| (?:para responder|externas?|do"
           r"|da)\b)|chatgpt\b|gemini\b|claude\b|openrouter\b|openai\b)",
    "models": r"(?:switch|change|swap|replace|use|load|run|download|try|pick|choose|install|have) (?:(?:to|between|an?|the|your|my|another|other"
              r"|different|bigger|smaller|new|larger|faster|better|local|language|ai|more)\s+)*(?:models?|llms?|brains?)(?=\W*$| (?:without|while"
              r"|during|from|if|when|and)\b)"
              r"|(?:troc|mud|us|carreg|baix|rod|escolh|test|instal)\w* (?:\S+ ){0,3}?(?:modelos?|llms?)(?=\W*$| (?:sem|durante|de linguagem|de ia"
              r"|local|maior|menor|diferente|e)\b)",
    "updates": r"(?:tell me|show(?: me)?|explain|describe|list|know|remember|talk about|say)\b.{0,40}?\b(?:your|you"
               r"|arnold(?:'s)?)\b.{0,30}?\b(?:updates?|changes|changelog|changed|versions?|development|history|built|decisions?|roadmap|made"
               r"|milestones?)\b"
               r"|(?:me )?(?:cont|fal|mostr|expli|list|diz|sab|conhec)\w*\b.{0,40}?\b(?:suas?|seus?|voce|arnold)\b.{0,30}?\b(?:atualizac\w+"
               r"|mudanc\w+|mudou|vers\w+|historia|desenvolvimento|decis\w+)\b",
}
_CUES = {ident: re.compile(rf"(?:{body})") for ident, body in _CUES.items()}


def _a(ident: str, what: str, ask: str, state: Callable[[Any], State]) -> Ability:
    return Ability(ident, what, ask, _CUES[ident], state)


ABILITIES: tuple[Ability, ...] = (
    # what there is not: first, because there a wrong promise costs most
    _a("background", "I stop when my window is closed and never start work at a later time.", "with the window open, a running reply or download goes on.",
       _limit(PLANNED, "nothing of me stays behind.")),
    _a("schedule", "I cannot set reminders, alarms or scheduled tasks.", "with a notes folder, \u201cadd to my notes: \u2026\u201d keeps it, but nothing will ring.",
       _limit(PLANNED, "nothing in me runs at a set time.")),
    _a("files", "I cannot open, read, change or create files on this computer.", "paste the text into the chat.",
       _limit(PLANNED, "at most the notes folder is open to me.")),
    _a("see", "I cannot take screenshots or see the screen, a camera or the user's pictures.", "describe it, or paste its text.",
       _limit(PLANNED, "models get only text from me.")),
    _a("computer", "I cannot operate this computer: no mouse, programs or settings.", "only websites, as a browser task the user authorizes.",
       _limit(PLANNED, "I have no tool for it.")),
    _a("code", "I cannot run code; I write it and show it.", "the user runs it and pastes the output or the error here.",
       _limit(PLANNED, "code from a model is never executed.")),
    _a("send", "I cannot send or read e-mail and messages, post or call.", "I write the text and the user sends it.",
       _limit(PLANNED, "I have no access to any account.")),
    # what there is
    _a("recall", "I can look up what was said in earlier chats.", "say \u201cwhat did we decide about \u2026?\u201d; History opens the chat.",
       _recall),
    _a("web", "I can search the web.", "turn on the Web search switch in the header, then ask, or say \u201csearch the web for \u2026\u201d.", _web),
    _a("browser", "I can do tasks on websites in a browser of my own.", "press the browser button beside the message, then Authorize and run.",
       _browser),
    _a("notes", "I can read and write notes, the user's and my own.", "say \u201cnote this\u201d, \u201ccreate me a note about \u2026\u201d or \u201cadd to my notes: \u2026\u201d.",
       _notes),
    _a("vault", "I can keep personal details encrypted in a vault.", "type them on the Vault page, never in the chat.", _vault),
    _a("memory", "I can remember facts and rules the user tells me.", "say \u201cremember that \u2026\u201d or \u201calways \u2026\u201d; the Memory page lists them.",
       _memory),
    _a("visuals", "I can draw charts, diagrams, maps and 3D scenes and run live labs.", "say \u201cdraw \u2026\u201d; the Library page has examples.",
       _visuals),
    _a("pictures", "I can show pictures from notes and the web.", "say \u201cshow me a picture of \u2026\u201d; the web needs the Web search switch.",
       _pictures),
    _a("images", "I can generate images with a local image model.", "say \u201cgenerate an image of \u2026\u201d.", _images),
    _a("voice", "I can speak, read a note aloud, and listen.", "press Ctrl+Space to talk; switches: Settings, Voice & appearance.", _voice),
    _a("performance", "I can test my own speed.", "say \u201ctest your speed\u201d, or press Test now in the Performance panel (Ctrl+M).",
       _performance),
    _a("projects", "I can group chats into projects with their own instructions.", "open History at the top of the chat, New project\u2026.",
       _projects),
    _a("api", "I can answer through an OpenAI-compatible API.", "choose its profile under the model's name in the header.", _api),
    _a("models", "I can change models and keep the conversation.", "click the model's name in the header, or use the Models page.", _models),
    _a("updates", "I know my own development, version by version.", "say \u201cwhat changed in your last version?\u201d or open the Updates page.",
       _updates),
)
# one wish, two readings: the first wins ("remember our last conversation" is not about the facts Arnold learned)
_INSTEAD = {"recall": {"memory", "updates"}, "vault": {"memory", "files"}, "notes": {"memory"}, "see": {"pictures", "images"},
            "files": {"images", "browser"}, "computer": {"browser"}, "code": {"models"}}


# -- what is asked for ----------------------------------------------------------------------------------------------------------
_FILL = (r"(?:(?:please|also|just|actually|really|even|still|now|then|maybe|ever|already|automatically|go ahead and|try to|too|for me|tambem"
         r"|por favor|agora|ja|ainda|mesmo|realmente|so)\b[,\s]*)*")
_HERE = r"(?=.*\b(?:you|here|arnold|te|voce|aqui)\b)"           # "can I send you a photo?", not "can I open a file in Python?"
_YOU = r"(?:o arnold|arnold|voce|vc|tu)"
_CAN = re.compile(
    r"(?:^|[,;(]\s*|(?<!\w)(?:and|but|so|ok|okay|hey|hi|hello|arnold|well|then|now|also|please|e|mas|entao|ei|oi|ola|agora|tambem|por favor"
    r"|sera que)[,!.]?\s+)(?:"
    r"(?:can|could|can't|cannot|couldn't) (?:you|arnold)\b(?: be able to\b)?|(?:will|would) (?:you|arnold)\b(?! (?:like|rather|say|mind|prefer"
    r"|ever)\b)(?: be able to\b)?|why (?:can't|cannot|can not|don't|won't) you\b"
    r"|are you (?:\w+ )?(?:able to|capable of|allowed to)\b|do you (?:\w+ )?know how to\b|do you (?:\w+ )?have (?:the |an? |any )?(?:ability"
    r"|capability|permission|way|tools?) to\b"
    r"|do you (?=(?:have (?:access|internet|web|an? (?:\w+ )?(?:voice|memory|code interpreter|sandbox)|voice|memory|notes)|support|remember"
    r"|recall|keep|save|store|run|search|browse|take notes|write notes)\b)"
    r"|is it possible for you to\b|is there (?:a|any) way for you to\b|(?:tell me|i wonder|let me know|do you know) (?:if|whether) (?:you (?:can"
    r"|could|are able to)|arnold can)\b|you (?:can(?:'t| not|not)?|could)\b(?=[^?]*\?)"
    rf"|(?:can|could|may) i\b{_HERE}|is it possible to\b{_HERE}"
    rf"|{_YOU} (?:(?:nao|tambem|ja|ainda) )*(?:consegue|consegues|conseguiria|pode|podes|poderia|sabe|sabes|saberia|(?:e|seria) capaz de|tem como)\b"
    rf"|{_YOU} (?=(?:tem (?:acesso|memoria|voz|internet)|(?:se )?lembra|continua|funciona|roda|guarda|salva)\b)|tem (?=acesso a (?:internet"
    rf"|web)\b)|(?:consegue|consegues|conseguiria|pode|poderia|sabe)(?= (?!ser\b)(?:(?:me|te|se) )?\w+[aei]r\b)"
    rf"|(?:da|daria) (?:para|pra) {_YOU}\b|(?:tem como|e possivel) {_YOU}\b|(?:da (?:para|pra)|tem como|e possivel|(?:eu )?posso)\b{_HERE}"
    rf"|por ?que (?:voce )?nao (?:consegue|pode)\b)")
_LEAD = re.compile(
    rf"(?:(?:hey|hi|hello|arnold|ok|okay|ei|oi|ola|great|cool|thanks|thank you|yes|no|sim|legal|obrigad[oa]|and|e|please|por favor"
    rf"|{_WHEN}(?::\d\d)?(?: ?[ap]m)?|i(?: need| want| would like|'d like) you to|let's|quero que voce|preciso que voce)\b[,!.:\s]*)*")
_AND = re.compile(r",?\s+(?:and then|and also|and|then|e depois|e tambem|e)\s+")
_A_PATH = re.compile(rf"^\s*{_PATH}|^\S{{1,120}}\.\w{{2,4}}\s*$", re.I)
_CODE = re.compile(r"```.*?(?:```|$)|`[^`\n]*`", re.S)
_QUOTED = re.compile(r"\"([^\"\n]{1,2000})\"|\u201c([^\u201d\n]{1,2000})\u201d|\u00ab([^\u00bb\n]{1,2000})\u00bb")
# "translate this: ...", "what does ... mean": what follows is material, not an order
_MATERIAL = re.compile(
    r"^\W*(?:(?:can|could|would) you |voce (?:pode|consegue) |please |por favor,? |hey |arnold,? )*"
    r"(?:translate|rewrite|rephrase|summari[sz]e|proofread|correct|improve|fix|paraphrase|explain|write|draft|reply|respond|classify|what does"
    r"|here is|this is|traduz\w*|reescrev\w*|resum\w*|corrij\w*|revis\w*|expli\w*|escrev\w*|respond\w*|o que significa)\b[^\n:]*?(?::\s|\n)")
# another program named: the question is how something is done there, not whether Arnold does it ("open a file in Python?")
_ELSEWHERE = re.compile(
    rf"\b(?:in|on|with|using|em|no|na|com|usando) (?:an? |the |o |a )?(?:{_LANG}|typescript|excel|google sheets|css|react|django|windows|linux"
    r"|mac(?:os)?|ubuntu|android|ios|iphone|ipad|photoshop|blender|jupyter|docker|git)(?!\w)")
_MINE = re.compile(r"\b(?:my|meus?|minhas?)\b")
_VERBS = {w[:-1] + "ing": w for w in ("take use write make create execute operate browse generate schedule simulate animate change memorize "
                                      "analyze describe").split()}
_VERBS |= {"running": "run", "getting": "get", "setting": "set", "plotting": "plot"}


def _fold(text: str) -> str:
    """Small letters without accents, straight quotes; quoted words and code are not the user's own order and go (a path stays)."""
    text = _CODE.sub(" ", str(text or "")[:4000])
    text = _QUOTED.sub(lambda m: f" {m.group(m.lastindex)} " if _A_PATH.search(m.group(m.lastindex)) else " x ", text)
    text = "".join(c for c in unicodedata.normalize("NFKD", text.replace("\u2019", "'").replace("\u2018", "'")) if not unicodedata.combining(c))
    return re.sub(r"[^\S\n]+", " ", text.lower()).strip()


def _sentences(text: str) -> list[str]:
    folded = _fold(text)
    m = _MATERIAL.match(folded)
    parts = [p.strip(" -*\t") for p in re.split(r"(?<=[.!?;])\s+|\n+", folded[:m.end()] if m else folded)]
    parts = [p[:300] for p in parts if p]
    return parts if len(parts) <= 6 else parts[:2] + parts[-2:]             # a long text is material: its beginning and its end say what is wanted


def _plain_verb(head: str) -> str:
    """"capable of reading files": the verb as the patterns know it."""
    first, _, rest = head.partition(" ")
    if first.endswith("ing") and len(first) > 5:
        head = f"{_VERBS.get(first, first[:-3])} {rest}"
    return head


def _heads(sentence: str) -> Iterator[tuple[str, bool]]:
    """What is asked for, from its first word on, and whether the sentence asks about being able (else it is an order)."""
    found = list(_CAN.finditer(sentence))
    for m in found:
        yield _plain_verb(re.sub("^" + _FILL, "", sentence[m.end():].lstrip(" ,"))), True
    if not found:
        yield re.sub("^" + _FILL, "", sentence[_LEAD.match(sentence).end():]), False


def asked(text: str) -> bool:
    """Does the message ask whether Arnold is able to do something?"""
    return any(_CAN.search(s) for s in _sentences(text))


def _about(head: str, question: bool) -> list[Ability]:
    """The abilities one wish is about. What follows "and" counts only after a first part that was one of them: in "explain how to
    open Excel and take a screenshot" nothing is asked of Arnold but an explanation."""
    out: list[Ability] = []
    for part in _AND.split(head):
        elsewhere = _ELSEWHERE.search(part) is not None and not _MINE.search(part)
        here = [a for a in ABILITIES if (question or a.limit) and not (elsewhere and a.id != "code") and a.cues.match(part)]
        beaten = {i for a in here for i in _INSTEAD.get(a.id, ())}
        here = [a for a in here if a.id not in beaten]
        if not here and not out:
            break
        out += here
    if not out and " and " in head:                         # the "and" belongs to the thing itself ("keep running and working when ...")
        out = [a for a in ABILITIES if a.id == "background" and a.cues.match(head)]
    return out


def matches(text: str, most: int = 3) -> list[Ability]:
    """The abilities and limits a message is about, limits first, at most ``most``."""
    found: dict[str, Ability] = {}
    for sentence in _sentences(text):
        for head, question in _heads(sentence):
            for a in _about(head, question):
                found.setdefault(a.id, a)
    return sorted(found.values(), key=lambda a: not a.limit)[:max(0, most)]


# -- the prompt ------------------------------------------------------------------------------------------------------------------
def line(ability: Ability, services) -> str:
    """One line: what, its state now, how to get it."""
    state, why = state_of(ability, services)
    lead = {READY: "To use it: ", OFF: "To use it: ", SETUP: "Then: "}.get(state, "Instead: ")
    return " ".join(x for x in (f"- {ability.what}", _SAID[state], why, lead + ability.ask) if x)


def for_prompt(services, text: str, doing: frozenset | set = frozenset()) -> str:
    """The part of the prompt for a message about something Arnold can or cannot do, or "". ``doing``: abilities this turn uses
    already, which need no explanation."""
    try:
        out = ""
        for ability in (a for a in matches(text) if a.id not in doing):
            more = "\n" + line(ability, services)
            if len(HEAD) + len(out) + len(more) <= ROOM:            # a whole line or none: half a fact is a wrong one
                out += more
        return HEAD + out if out else ""
    except Exception:  # noqa: BLE001 - self-knowledge is an extra: the reply comes first
        log.exception("could not say what Arnold can do")
        return ""
