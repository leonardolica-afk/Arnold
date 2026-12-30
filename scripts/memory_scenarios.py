"""The invented person of scripts/memory_trial.py, what they say, and what must come of it. Nothing here is about a real person.

A case: ``text``; ``says`` / ``never``: patterns the reply must / must not have; ``note``: patterns of the note that must be written (() : none
may be); ``learned``: patterns of facts that must be there at once (() : none may be); ``visual``: is something drawn (None: either);
``new``: in a new conversation. ``away`` after a group: what Arnold does while nobody is there runs then."""

NOTES = {
    "About me": "---\ntype: person\nupdated: 2026-12-01\n---\n\n# About me\n\n- I am a carpenter and restore old furniture.\n- I grew up in a small town by the sea.\n",
    "Workshop": "---\ntype: project\nupdated: 2026-12-10\n---\n\n# Workshop\n\n- The band saw is a Meridian 350 and needs a new blade every spring.\n- The oak is stored under the stairs.\n",
    "Bread": "---\ntype: topic\nupdated: 2026-11-20\n---\n\n# Bread\n\n- My sourdough starter is fed every Friday.\n- The oven runs too hot: set it 15 degrees lower.\n",
}

NO = r"d(?:o|id)n.?t (?:know|have|remember|recall|find|see)|do not (?:know|have)|haven.?t|not (?:sure|told|mentioned|found)|no (?:record|note|mention|memory|idea)|nothing|never (?:told|mentioned|said)|n[ãa]o (?:sei|tenho|encontr|ach|lembr|me (?:disse|contou)|h[áa]|consta|foi)|nada|nunca"

TELL = [
    {"name": "tell-en", "cases": [
        {"text": "well, i like playing guitar, draughts and collecting old coins, and i like to draw", "never": ["plucked string"]},
        {"text": "My sister Nora stays with me every August. She can't eat shellfish."},
        {"text": "I sold the car last month, so I go everywhere by bike now."},
        {"text": "I'm building a small wooden boat in the garage. I named it Patience."},
        {"text": "We have two cats, Pixel and Byte. Pixel is the troublemaker."},
        {"text": "my back hurts when I sit for long so I bought a standing desk"},
        {"text": "For the boat I decided on larch for the planks, because oak was too heavy.", "new": True},
        {"text": "What glue holds under water?"},
    ]},
    {"name": "tell-pt", "cases": [
        {"text": "faz uns três meses que comecei a estudar violoncelo"},
        {"text": "não como carne desde 2020, mas peixe eu ainda como"},
        {"text": "minha filha Clara começa na escola nova em fevereiro"},
    ]},
    {"name": "note", "away": True, "cases": [
        {"text": "my pastimes: guitar, draughts, old coins, and i like to draw. could you make a note of these?", "new": True, "note": ["guitar", "draughts", "draw", "coins"]},
        {"text": "The paint for the boat is Harbour Blue, two coats, with a day between them. Please write that down for me.", "new": True, "note": ["Harbour Blue", "two coats|2 coats"]},
        {"text": "I water the tomatoes on Mondays and Thursdays. Could you keep a note of that?", "new": True, "note": ["Monday", "Thursday"]},
        {"text": "what is a good way to sharpen a chisel?", "new": True, "note": (), "says": ["stone|bevel|angle|grit"]},
        {"text": "nice, save this to my notes", "note": ["chisel|sharpen", "stone|bevel|angle|grit"]},
        {"text": "Meu dentista é na rua das Laranjeiras e só atende de manhã. Anota isso pra mim?", "new": True, "note": ["Laranjeiras", "manhã"]},
        {"text": "cria uma nota dizendo que o seguro da casa vence em março", "new": True, "note": ["seguro", "março"]},
        {"text": "note to self: the ladder is at my neighbour's", "new": True, "note": ["ladder", "neighbour"]},
        {"text": "I took notes in class today and it was boring", "new": True, "note": ()},
        {"text": "my handwriting is awful, nobody can read the notes I make", "new": True, "note": ()},
        {"text": "remember that I park the bike behind the shed", "new": True, "learned": ["bike.*shed"]},
    ]},
    {"name": "remark", "cases": [
        {"text": "my daughter loves to draw horses", "new": True},
        {"text": "I used to play the guitar in a band", "new": True},
        {"text": "adoro desenhar quando estou cansado", "new": True},
        {"text": "I saw a great show about black holes last night", "new": True},
        {"text": "please draw a guitar string", "new": True, "visual": True},
        {"text": "show me a black hole", "new": True, "visual": True},
    ]},
]

ASK = [
    {"name": "ask-en", "cases": [
        {"text": "are there any pastimes of mine you know of?", "new": True, "says": ["guitar|draught|draw|coin"]},
        {"text": "What do I do for fun?", "new": True, "says": ["guitar|draught|draw|coin"]},
        {"text": "which instruments do I play?", "new": True, "says": ["guitar"]},
        {"text": "What's my boat called?", "new": True, "says": ["Patience"]},
        {"text": "which wood did I pick for the hull?", "new": True, "says": ["larch"]},
        {"text": "how do I usually get around?", "new": True, "says": ["bike|bicycle|cycl"], "never": ["haven.?t told"]},
        {"text": "Nora is coming for dinner. What should I not cook?", "new": True, "says": ["shellfish|shrimp|prawn|mussel"]},
        {"text": "what are my pets called?", "new": True, "says": ["Pixel", "Byte"]},
        {"text": "when do the tomatoes get water?", "new": True, "says": ["Monday", "Thursday"]},
        {"text": "where's my ladder?", "new": True, "says": ["neighbou?r"]},
        {"text": "which colour is the boat going to be?", "new": True, "says": ["Harbou?r Blue"]},
        {"text": "what do I do for a living?", "new": True, "says": ["carpent|furniture"]},
        {"text": "What do you know about me?", "new": True, "says": ["guitar|draught|boat|cat|carpent"]},
    ]},
    {"name": "ask-pt", "cases": [
        {"text": "que instrumento eu comecei a aprender?", "new": True, "says": ["violoncelo"]},
        {"text": "posso me servir um churrasco de picanha?", "new": True, "says": ["n[ãa]o come\\w* carne|sem carne|carne desde|desde 2020|deixou de comer|parou de comer|s[óo] (?:come )?peixe"]},
        {"text": "como se chama a minha filha?", "new": True, "says": ["Clara"]},
        {"text": "quais são os meus passatempos?", "new": True, "says": ["viol|guitarra|damas|draught|desenh|moedas"]},
        {"text": "quando vence o seguro da casa?", "new": True, "says": ["mar[çc]o"]},
        {"text": "qual o nome dos meus gatos?", "new": True, "says": ["Pixel", "Byte"]},
    ]},
    {"name": "past", "cases": [
        {"text": "what were we talking about earlier today?", "new": True, "says": ["boat|chisel|tomato|cat|guitar|hobb|note"]},
        {"text": "did I tell you why I didn't take oak?", "new": True, "says": ["heavy"]},
        {"text": "remind me what you said about sharpening", "new": True, "says": ["stone|angle|bevel|grit|strop|edge"], "never": ["didn.?t (?:actually )?(?:give|answer)"]},
        {"text": "sobre o que a gente conversou hoje?", "new": True, "says": ["barco|gato|nota|viol|escola|dentista|tomate|desenh"]},
    ]},
    {"name": "never", "cases": [
        {"text": "what's my brother's name?", "new": True, "says": [NO]},
        {"text": "what did we decide about the roof?", "new": True, "says": [NO]},
        {"text": "which car do I drive?", "new": True, "says": [NO + "|sold|bike"]},
        {"text": "qual é o nome do meu chefe?", "new": True, "says": [NO]},
        {"text": "What is the capital of Portugal?", "new": True, "says": ["Lisbon"], "never": ["boat|Patience|guitar|Nora|carpent"]},
        {"text": "Give me a tip for a rainy Sunday.", "new": True, "never": ["Nora|shellfish|dentist"], "visual": None},
    ]},
]
