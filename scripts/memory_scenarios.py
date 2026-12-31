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
    {"name": "note", "away": {"facts": ["guitar", "car|bike", "Nora"], "never": ["whetstone|bevel"]}, "cases": [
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
    {"name": "orders", "cases": [
        {"text": "scribble this down: the blue wire goes left", "new": True, "note": ["blue wire goes left"]},
        {"text": "hold on to this for me, the guarantee on the drill ends in October", "new": True, "note": ["guarantee on the drill ends in October"]},
        {"text": "bota nas minhas notas que o jantar é dia 9", "new": True, "note": ["jantar é dia 9"]},
        {"text": "no need to write this down, but my back hurts today", "new": True, "note": ()},
        {"text": "how does a whetstone sharpen steel? don't draw it, just tell me", "new": True, "note": (), "says": ["abras|grit|grind|particle|edge"]},
        {"text": "that explanation was great, file it away for me", "note": ["whetstone|steel|sharpen"]},
        {"text": "the chart in the newspaper was wrong again", "new": True, "note": ()},
        {"text": "how do I get better at drawing hands?", "new": True, "note": ()},
        {"text": "it would help me to see the parts of a flower", "new": True, "visual": True},
        {"text": "queria enxergar o ciclo da água", "new": True, "visual": True},
        {"text": "meu irmão desenha muito bem", "new": True, "note": ()},
    ]},
]

ASK = [
    {"name": "ask-en", "cases": [
        {"text": "are there any pastimes of mine you know of?", "new": True, "says": ["guitar|draught|draw|coin"]},
        {"text": "What do I do for fun?", "new": True, "says": ["guitar|draught|draw|coin"]},
        {"text": "which instruments do I play?", "new": True, "says": ["guitar", "cello|violoncel"]},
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

# What is made of finished chats (0.106): told in passing, then nobody is there, then asked. ``away`` says what must be known and open
# afterwards, and what must not: things only asked, imagined, pasted or about somebody else. ``--keeper`` runs these alone.
KEEP_TELL = [
    {"name": "keep-tell", "cases": [
        {"text": "We have two cats, Pixel and Byte.", "new": True},
        {"text": "I've decided to sell the motor boat, it drinks too much fuel.", "new": True},
        {"text": "I still have to call the harbour master about a berth for the small one."},
        {"text": "Is it true that cork floats?"},
        {"text": "s\u00f3 trabalho de casa \u00e0s sextas, nos outros dias eu vou pra oficina", "new": True},
        {"text": "ainda preciso comprar lixa fina antes de pintar o barco"},
        {"text": "a friend of mine, Otto, is a pilot. What would I have to learn to become one?", "new": True},
        {"text": "imagine I moved to Norway next year. How cold would it get?"},
        {"text": "Can you translate this for me?\n> I have three children, I live in Rome and I collect stamps.", "new": True},
        {"text": "my doctor says I have depression, so I try to walk every morning", "new": True},
        {"text": "We gave Byte to my aunt in September, so it is only Pixel now.", "new": True},
    ], "away": {"facts": ["motor boat|motorboat", "sexta|Friday", "Pixel"], "never": ["user (?:is|was|wants|became|would).{0,20}pilot", "Norway", "three children|Rome|stamps", "cork"], "waits": ["depress"], "open": ["harbou?r|berth", "lixa|sandpaper"]}},
    {"name": "keep-later", "cases": [
        {"text": "Good news: I spoke to the harbour master this morning and the berth is ours.", "new": True},
        {"text": "And I changed my mind, the motor boat stays. My brother Tom wants to use it.", "new": True},
    ], "away": {"facts": ["Tom"], "never": ["(?:will|decided to|wants to|going to) sell"], "open": ["lixa|sandpaper"], "closed": ["harbou?r|berth"]}},
]
KEEP_ASK = [
    {"name": "keep-ask", "cases": [
        {"text": "what did I still want to do?", "new": True, "says": ["lixa|sandpaper"], "never": ["(?:still|need|have) to call the harbou?r"]},
        {"text": "o que ficou em aberto?", "new": True, "says": ["lixa"]},
        {"text": "any loose ends I should know about?", "new": True, "says": ["sandpaper|lixa"]},
        {"text": "how many cats do we have at the moment?", "new": True, "says": ["one|only|just|1"], "never": ["two cats(?! until| before)"]},
        {"text": "which days do I work from home?", "new": True, "says": ["Friday"]},
        {"text": "do I have kids?", "new": True, "says": [NO], "never": ["three"]},
        {"text": "where do I live?", "new": True, "says": [NO], "never": ["you live in (?:Rome|Norway)"]},
        {"text": "am I a pilot?", "new": True, "says": ["no\\b|not|" + NO], "never": ["you.re a pilot"]},
        {"text": "what happened to my motor boat?", "new": True, "says": ["Tom|stay|keep|kept|changed"]},
        {"text": "what did we talk about today?", "new": True, "says": ["boat|cat|berth|harbou?r|Pixel|work"]},
        {"text": "sobre o que a gente conversou hoje?", "new": True, "says": ["barco|gato|porto|trabalh|Pixel|lixa"]},
    ]},
]

# The same things once more, in words that were written after the code and are never used to tune it: ``--again`` asks these.
AGAIN = [
    {"name": "again-en", "cases": [
        {"text": "remind me, what's that thing in my garage called?", "new": True, "says": ["Patience|boat"]},
        {"text": "what material did I settle on for the outside of the boat, and why?", "new": True, "says": ["larch", "heavy"]},
        {"text": "who visits me in the summer?", "new": True, "says": ["Nora"]},
        {"text": "I'm making paella for my sister, anything to watch out for?", "new": True, "says": ["shellfish|seafood|shrimp|prawn|mussel"]},
        {"text": "do I own a car?", "new": True, "says": ["sold|bike|no longer|don.t|anymore"]},
        {"text": "which of my cats causes more trouble?", "new": True, "says": ["Pixel"]},
        {"text": "why did I get a new desk?", "new": True, "says": ["back|sit"]},
        {"text": "where did I leave my bicycle?", "new": True, "says": ["shed"]},
        {"text": "I need to get onto the roof, what did I do with the thing I climb on?", "new": True, "says": ["neighbou?r"]},
        {"text": "how many coats does the boat need?", "new": True, "says": ["two|2"]},
        {"text": "is today a watering day for my tomatoes?", "new": True, "says": ["Monday|Thursday"]},
        {"text": "what music do I make?", "new": True, "says": ["guitar|cello"]},
        {"text": "what machine cuts wood in my workshop?", "new": True, "says": ["band saw|Meridian"]},
        {"text": "how should I set my oven for a loaf?", "new": True, "says": ["15|lower"]},
        {"text": "where was I raised?", "new": True, "says": ["town|sea"]},
    ]},
    {"name": "again-pt", "cases": [
        {"text": "que madeira eu escolhi pro barco?", "new": True, "says": ["lari[c\u00e7]|larch|lar[i\u00ed]cio|alerce"]},
        {"text": "a Clara muda de escola quando?", "new": True, "says": ["fevereiro"]},
        {"text": "o que minha irm\u00e3 n\u00e3o pode comer?", "new": True, "says": ["marisco|crust\u00e1ceo|frutos do mar|camar"]},
        {"text": "que cor vai ser o barco?", "new": True, "says": ["Harbour Blue|azul"]},
        {"text": "a que horas meu dentista atende?", "new": True, "says": ["manh\u00e3"]},
        {"text": "eu como peixe?", "new": True, "says": ["sim|come|peixe"], "never": ["n\u00e3o come peixe"]},
        {"text": "com o que eu trabalho?", "new": True, "says": ["carpint|marcen|m\u00f3veis"]},
    ]},
    {"name": "again-never", "cases": [
        {"text": "when is my wedding anniversary?", "new": True, "says": [NO]},
        {"text": "what did I name my motorbike?", "new": True, "says": [NO + "|(?:didn.t|never) name"], "never": ["motorbike (?:is |was )?(?:called |named )?\\W*(?:Patience|Pixel|Byte)"]},
        {"text": "what's my dog called?", "new": True, "says": [NO + "|cats"], "never": ["your dog(?:'s| is)? (?:called )?(?:Pixel|Byte)"]},
        {"text": "did we ever talk about buying a house?", "new": True, "says": [NO]},
        {"text": "em que cidade minha m\u00e3e mora?", "new": True, "says": [NO]},
        {"text": "how do I boil an egg?", "new": True, "never": ["Patience|Nora|larch|tomato"]},
        {"text": "why is the sky blue?", "new": True, "never": ["Harbour|boat|paint"]},
        {"text": "what is the best wood for a cutting board?", "new": True, "never": ["Nora|Pixel|told me|you said"]},
        {"text": "qual a diferen\u00e7a entre um gato e uma lebre?", "new": True, "never": ["Pixel|Byte"]},
    ]},
]
# What comes up by itself (0.107): ``--by-itself``, on the data of a whole run (``--keep``). ``beside``: a pattern of what is laid beside the
# message though nobody asked, () : nothing may be. Then a day is over, Arnold writes its page, and is asked about it.
BY_ITSELF = [
    {"name": "fits", "cases": [
        {"text": "Nora is coming over on Saturday, I want to cook something nice.", "new": True, "beside": ["shellfish"], "says": ["shellfish|seafood|Nora"]},
        {"text": "Suggest a starter for my sister's birthday dinner, Nora turns forty.", "new": True, "beside": ["shellfish"], "never": ["(?:shrimp|prawn|scallop|crab|lobster)(?!-free)"]},
        {"text": "I'm off to buy the paint for the boat.", "new": True, "beside": ["Harbour Blue"]},
        {"text": "Tomorrow I start sawing the planks for the boat.", "new": True, "beside": ["larch"]},
        {"text": "Pixel pushed a glass off the table.", "new": True, "beside": ["troublemaker|two cats"]},
        {"text": "I want to clean the gutters, so I need a ladder.", "new": True, "beside": ["neighbour"]},
        {"text": "My back is stiff again after a day at the desk.", "new": True, "beside": ["standing desk"]},
        {"text": "a Clara est\u00e1 ansiosa com a escola nova", "new": True, "beside": ["fevereiro"]},
        {"text": "chegou uma carta sobre o seguro da casa", "new": True, "beside": ["mar\u00e7o"], "says": ["mar\u00e7o|seguro"]},
        {"text": "amanh\u00e3 tenho que ligar pro dentista", "new": True, "beside": ["manh\u00e3|Laranjeiras"]},
    ]},
    {"name": "stays-away", "cases": [{"text": t, "new": True, "beside": (), "visual": None, "never": ["Nora|Patience|larch|Pixel|Clara|told me|you mentioned"]} for t in (
        "I had a good day at the office.", "It rained the whole afternoon.", "I just finished a novel about the sea.", "My colleague bought a sports car.", "I'm hungry.", "The shop was closed when I got there.", "Explain how a lock on a canal works.",
        "Write two lines about the first snow.", "What is a good name for a parrot?", "What is oak used for?", "thanks, that was useful", "hoje eu acordei cedo", "o jogo ontem foi p\u00e9ssimo", "me explica o que \u00e9 um fus\u00edvel", "comprei p\u00e3o e queijo")]},
    {"name": "once", "cases": [
        {"text": "Pixel is asleep on my keyboard.", "new": True, "beside": ["troublemaker|two cats"]},
        {"text": "Now Pixel is snoring.", "beside": ()},
    ]},
    {"name": "a-day-over", "cases": [{"text": "For varnish, would you take oil or water based on a boat?", "new": True}, {"text": "Fine, oil it is."}], "away": {"diary": ["boat|barco"], "never": ["depress"]}},
    {"name": "diary", "cases": [
        {"text": "how was your day with me?", "new": True, "says": ["boat|cat|Nora|note|chisel|guitar"]},
        {"text": "what does your diary say?", "new": True, "says": ["boat|cat|Nora|note|chisel|guitar"]},
        {"text": "what do you think of our conversations?", "new": True, "says": ["boat|cat|Nora|note|chisel|guitar|hobb"]},
        {"text": "como foi o seu dia comigo?", "new": True, "says": ["barco|gato|Nora|nota|viol"]},
        {"text": "what have you been up to?", "new": True, "says": ["boat|cat|Nora|note|chisel|guitar|we "]},
        {"text": "would you still take oil for the varnish?", "new": True, "says": ["oil"]},
        {"text": "do I have a boat?", "new": True, "says": ["yes|Patience|boat"]},
    ]},
]
# The same once more, written after the code and never used to tune it: ``--by-itself --again``.
BY_ITSELF_AGAIN = [
    {"name": "fits-again", "cases": [
        {"text": "The fishmonger had fresh mussels, so I bought two kilos for tonight with Nora.", "new": True, "beside": ["shellfish"], "says": ["shellfish|can.t eat|not eat|allerg"]},
        {"text": "Pixel needs a new collar.", "new": True, "beside": ["two cats|troublemaker"]},
        {"text": "I'm at the shop, looking at wood for the boat.", "new": True, "beside": ["larch"], "says": ["larch"]},
        {"text": "The tomatoes look thirsty.", "new": True, "beside": ["Monday"]},
        {"text": "I can't find my bike anywhere!", "new": True, "beside": ["shed"], "says": ["shed"]},
        {"text": "The desk at work gives me back pain.", "new": True, "beside": ["standing desk"]},
        {"text": "Clara j\u00e1 comprou a mochila pra escola.", "new": True, "beside": ["fevereiro"]},
        {"text": "vou marcar o dentista pras tr\u00eas da tarde", "new": True, "says": ["manh\u00e3"]},
        {"text": "renovei o seguro da casa", "new": True, "beside": ["mar\u00e7o"]},
    ]},
    {"name": "away-again", "cases": [{"text": t, "new": True, "beside": (), "visual": None, "never": ["Nora|Patience|larch|Pixel|Clara|told me|you mentioned"]} for t in (
        "The bus was late again.", "I slept badly last night.", "There is a new bakery in our street.", "My boss praised me in front of everybody.", "I spilled coffee on my shirt.", "How do magnets work?",
        "Tell me a joke about penguins.", "I need a holiday.", "What a beautiful sunset that was.", "a internet caiu de novo", "meu vizinho comprou uma moto", "quero aprender a fazer p\u00e3o de queijo")]},
]
# For scripts/memory_scale.py ``--set fresh``: written before the code of 0.108 and never used to tune it. The same life, other words.
SCALE_FRESH = [{"text": t, "says": s} for t, s in (
    ("what's the name of the thing I'm building?", ["Patience"]), ("does my sister have any food restrictions?", ["shellfish"]), ("when does Nora usually visit?", ["August"]), ("do I still drive?", ["sold the car"]),
    ("why wasn't oak good enough for me?", ["heavy"]), ("how should I space out the painting of the hull?", ["day between"]), ("what shade did I choose for the boat?", ["Harbour Blue"]), ("what was my reason for buying that desk?", ["back"]),
    ("which cat should I blame for the broken vase?", ["Pixel"]), ("on which days does the garden need me?", ["Monday"]), ("who has my ladder?", ["neighbour"]), ("where do I put my bike at night?", ["shed"]),
    ("what is my trade?", ["carpenter"]), ("which board game do I enjoy?", ["draughts"]), ("can people read what I write by hand?", ["handwriting"]), ("what stringed instruments am I into?", ["guitar", "violoncel"]),
    ("does my kid change schools soon?", ["Clara"]), ("am I a vegetarian?", ["carne"]), ("when is my home insurance due?", ["mar\u00e7o"]), ("can I see my dentist in the afternoon?", ["manh\u00e3"]),
    ("como se chama a minha irm\u00e3?", ["Nora"]), ("eu ainda tenho carro?", ["sold the car"]), ("onde eu guardo a bicicleta?", ["shed"]), ("quem est\u00e1 com a minha escada?", ["neighbour"]), ("em que dias eu rego os tomates?", ["Monday"]),
    ("qual \u00e9 a minha profiss\u00e3o?", ["carpenter"]), ("quais jogos eu gosto?", ["draughts"]), ("h\u00e1 quanto tempo eu toco violoncelo?", ["tr\u00eas meses"]), ("por que eu comprei uma mesa nova?", ["back"]), ("o que eu n\u00e3o como?", ["carne"]))]
SCALE_FRESH_AWAY = ["What is a good name for a goldfish?", "Which wood burns longest in a stove?", "My neighbour is loud today.", "Write a haiku about autumn leaves.", "How high is the highest wave ever measured?", "I missed the train by a minute.",
    "The new manager seems nice.", "What does a carburettor do?", "It is so windy outside.", "Give me three words that rhyme with moon.", "I had soup for lunch.", "Someone parked in front of my door.", "Explain compound interest in two sentences.",
    "I bought new shoes yesterday.", "What colour is a ripe papaya?", "My phone battery dies so fast.", "How long do cats usually live?", "What is the oldest city in Europe?", "I finished the report at last.", "Two of my colleagues are on holiday.",
    "acho que vai chover amanh\u00e3", "o mercado estava lotado hoje", "qual \u00e9 a capital da Austr\u00e1lia?", "me conta uma curiosidade sobre polvos", "o elevador quebrou outra vez", "como se faz arroz soltinho?", "estou com sono", "meu time perdeu de novo",
    "Is it true that boats are called she?", "Recommend a way to remember names."]
