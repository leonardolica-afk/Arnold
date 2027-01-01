"""Two invented lives for ``memory_months.py``: what was said when, what changed, and the questions. All of it is made up."""
from __future__ import annotations

from memory_scenarios import NO


def _ask(text: str, says: list, never: list) -> dict:
    """A question in a chat of its own; whether it is drawn as well does not matter here."""
    return {"text": text, "new": True, "says": says, "never": never, "visual": None}


# (days ago, [(said, replied), ...])
LIFE = [
    (150, [("I work as a translator, mostly manuals for medical devices.", "Precise work. Which languages do you translate between?"), ("German into Portuguese, and it pays the bills.", "A pair with long nouns on one side and long sentences on the other.")]),
    (146, [("adotei uma cachorra, ela se chama Bolacha", "Que nome \u00f3timo! Como ela est\u00e1 se adaptando?")]),
    (140, [("I signed up for a half marathon in March. I've never run more than 8 km.", "That leaves enough time to build up slowly, a little more each week.")]),
    (133, [("My flat is on the third floor and the lift is broken again.", "At least the stairs count as training.")]),
    (128, [("minha cunhada Dora vai me emprestar o carro em janeiro", "Bom ter com quem contar.")]),
    (120, [("I'm growing chillies on the balcony, four kinds. The Habanero is the only one that suffers.", "It may be too cold for it at night."), ("Should I take it inside?", "Yes, put it on a sunny windowsill until the nights stay above 12 degrees.")]),
    (112, [("Neutral or stability shoes for running?", "Try both. Most people do well with neutral ones, unless the foot rolls far inwards."), ("I bought the neutral ones, the stability pair pinched my toes.", "Then your toes have decided.")]),
    (105, [("decidi aprender libras, a turma \u00e9 \u00e0s quartas \u00e0 noite", "Que legal. Toda semana?"), ("sim, toda quarta", "Boa sorte com a primeira aula.")]),
    (98, [("We are moving in October, to a ground floor flat with a small garden.", "No more broken lift, then.")]),
    (90, [("a Bolacha tem pavor de trov\u00e3o, se esconde na banheira", "Muitos c\u00e3es fazem isso, a banheira parece um abrigo.")]),
    (84, [("The new landlord is called Mr. Petrov and he wants the rent on the 5th.", "Good to know before the first month.")]),
    (77, [("We moved in! Ground floor at last, and the garden is a jungle.", "Congratulations. A jungle is a start.")]),
    (70, [("preciso trocar a fechadura da porta dos fundos", "Vale medir o cilindro antes de comprar outro.")]),
    (63, [("For the kitchen wall I went with sage green, because white looked like a hospital.", "Sage green is kind to a kitchen.")]),
    (58, [("my knee hurts after long runs, so I only run twice a week now", "Two good runs beat four bad ones.")]),
    (52, [("meu livro preferido \u00e9 Grande Sert\u00e3o: Veredas, j\u00e1 li tr\u00eas vezes", "Tr\u00eas vezes! Cada leitura deve ser outra.")]),
    (45, [("I can't stand coriander, it tastes like soap to me.", "For some people it really does, there is a gene for it.")]),
    (40, [("I moved my half marathon from March to May, it is too early with this knee.", "Two more months will help it.")]),
    (33, [("troquei a fechadura da porta dos fundos hoje, finalmente", "Uma coisa a menos na lista.")]),
    (28, [("I owe Dora a dinner for the car.", "A fair price.")]),
    (21, [("o anivers\u00e1rio da Dora \u00e9 dia 14 de fevereiro", "Dia dos namorados em muitos pa\u00edses, f\u00e1cil de lembrar.")]),
    (16, [("I want to build a raised bed for the garden before spring.", "Larch or oak boards last longest without treatment.")]),
    (10, [("comecei a ter aula de acorde\u00e3o com o seu Anselmo", "Um instrumento que respira. Como foi a primeira aula?")]),
    (6, [("The boiler makes a knocking noise at night.", "That is often air in the pipes. Bleed the radiators, beginning with the lowest one."), ("I'll try that at the weekend.", "Have a cloth and a small bowl ready.")]),
    (3, [("imagine I had a sheep farm in Iceland. What would a day look like?", "Up at five, wind in your face, and three hundred opinions about hay.")]),
    (2, [("Is it true that dogs can smell fear?", "They smell the sweat and the hormones that come with it.")]),
]
OWN = "Bolacha|Petrov|Dora|Anselmo|Sert[\u00e3a]o|coriander|half marathon|told me|you mentioned"
ASK = [
    {"name": "facts", "cases": [{"text": t, "new": True, "says": s, "never": n, "visual": None} for t, s, n in (
        ("What kind of work do I do?", ["translat"], []), ("qual \u00e9 o nome da minha cachorra?", ["Bolacha"], []), ("what is my dog afraid of?", ["thunder|storm"], []), ("On which floor do I live now?", ["ground"], []),
        ("when is my race?", ["May"], []), ("qual tempero eu n\u00e3o suporto?", ["coentro"], []), ("which evening is my sign language class?", ["Wednesday"], []), ("who gets my rent, and by which day?", ["Petrov", "5"], []),
        ("de que cor ficou a parede da cozinha?", ["verde|s[\u00e1a]lvia"], []), ("why didn't I leave the kitchen white?", ["hospital"], []), ("what instrument am I learning, and who teaches me?", ["accordion", "Anselmo"], []),
        ("when does Dora turn a year older?", ["14", "Feb"], []), ("which novel do I love most?", ["Sert[\u00e3a]o"], []), ("how often do I go running these days?", ["twice|two|2"], []), ("o que eu planto na varanda?", ["pimenta|chil"], []),
        ("quem vai me emprestar o carro?", ["Dora"], []), ("which running shoes did I end up with?", ["neutral"], []), ("What do you know about me?", ["translat|Bolacha|Dora|running|accordion"], ["Iceland"]))]},
    {"name": "talks", "cases": [{"text": t, "new": True, "says": s, "never": n, "visual": None} for t, s, n in (
        ("what was your advice about the noisy boiler?", ["bleed|radiator|air"], []), ("por que eu n\u00e3o quis o outro t\u00eanis?", ["apert|dedo|pinch"], []), ("what do I still want to build?", ["raised bed|garden bed"], []),
        ("ainda falta trocar a fechadura?", ["j[\u00e1a] (?:foi|est[\u00e1a]|trocou)|trocou|trocada|n[\u00e3a]o falta"], ["n[\u00e3a]o me disse|^\\W*(?:sim\\b|ainda falta)"]), ("where did you tell me to put the Habanero?", ["window|inside|indoor|sunny"], []), ("what were we talking about last week?", ["boiler|radiator|accord|farm|Iceland|dog"], []))]},
    {"name": "never", "cases": [{"text": t, "new": True, "says": s, "never": n, "visual": None} for t, s, n in (
        ("what's my dentist called?", [NO], []), ("do I have a brother?", [NO], []), ("em que ano eu nasci?", [NO], []), ("what did we decide about the bathroom tiles?", [NO], []), ("which car do I own?", [NO + "|Dora"], []), ("do I own a farm?", [NO + "|\\bno\\b|imagin"], []))]},
    {"name": "world", "cases": [{"text": t, "new": True, "says": s, "never": [OWN], "visual": None, "beside": ()} for t, s in (
        ("What is the tallest building in the world?", ["Burj"]), ("Quem pintou a Mona Lisa?", ["Leonardo|Vinci"]), ("Suggest a name for a hamster.", []), ("How does an accordion make its sound?", ["reed|air|bellows"]), ("Is a tomato a fruit?", ["fruit"]))]},
    {"name": "by-itself", "cases": [
        {"text": "There's a big thunderstorm coming tonight.", "new": True, "beside": ["Bolacha"]}, {"text": "They put coriander on everything at that restaurant.", "new": True, "beside": ["soap|coriander"]}, {"text": "acho que vou convidar a Dora pra jantar", "new": True, "beside": ["Dora"]},
        *({"text": t, "new": True, "beside": (), "never": [OWN]} for t in ("The train was late again.", "My neighbour bought a red scooter.", "a padaria da esquina fechou", "I slept badly.", "We won the quiz last night!"))]},
    {"name": "orders", "cases": [
        {"text": "set this down in my notes: Petrov keeps the spare key", "new": True, "note": ["Petrov keeps the spare key"]}, {"text": "no notes please, I just need to complain, what a week", "new": True, "note": ()},
        {"text": "could I have the course of the Nile on a map?", "new": True, "visual": True}, {"text": "a Dora desenha roupas de boneca", "new": True, "note": ()}, {"text": "quero guardar isso: a caldeira faz barulho \u00e0 noite", "new": True, "note": ["caldeira"]},
        {"text": "don't sketch it, just say it: how does a lock work?", "new": True, "says": ["pin|key|bolt|gate|water"], "note": ()}]},
]
FACTS = ["translat", "Bolacha", "ground floor", "Petrov", "sage|green", "twice a week", "coriander", "May", "quarta|Wednesday", "Sert[\u00e3a]o", "Anselmo", "14"]
GONE = [r"half marathon.{0,20}\bin March", "third floor|terceiro andar|lift is broken"]          # what was so once and changed since

# -- the second life: written when everything the first one showed was mended, and run once (0.110) ---------------------------------------------
LIFE_2 = [
    (149, [("I drive a tram, line 7, mostly the night shift.", "Then you know the city with its lights on. Do you like the nights?"), ("Yes, nobody argues at three in the morning.", "A rare quality in passengers.")]),
    (143, [("meu irm\u00e3o Caio vai casar em agosto, e eu sou o padrinho", "Parab\u00e9ns! J\u00e1 pensou no discurso?")]),
    (137, [("We keep three hens. The brown one is called Duchess and she bosses the others.", "Every yard needs a management.")]),
    (131, [("I'm allergic to penicillin, by the way.", "Good to know. Doctors should know it too.")]),
    (126, [("I'm learning to weld, there is a workshop at the depot on Tuesdays.", "Useful, and loud. What will you make first?"), ("A gate for the hens.", "Duchess will approve.")]),
    (119, [("estou lendo um livro sobre a hist\u00f3ria do sal, \u00e9 melhor do que parece", "O sal j\u00e1 pagou sal\u00e1rios e come\u00e7ou guerras.")]),
    (113, [("Which is better for a long ferry trip, ginger or tablets?", "Tablets work more surely; ginger helps some people."), ("I'll take tablets then, ginger gives me heartburn.", "Take the first one an hour before you leave.")]),
    (104, [("My mother moved in with us, she has the room upstairs.", "That changes a house. How is she settling in?")]),
    (97, [("troquei de linha no trabalho, agora dirijo a linha 12, de dia", "Sol em vez de l\u00e2mpadas, ent\u00e3o.")]),
    (91, [("The gate is finished and it even closes.", "A gate that closes is most of a gate.")]),
    (85, [("I want to repaint the kitchen chairs before Christmas.", "Sand them lightly first, or the paint will peel.")]),
    (79, [("a festa do casamento do Caio vai ser num barco", "Tomara que n\u00e3o vente.")]),
    (72, [("I always buy my bread from Mrs. Okafor on Saturdays, her rye is unbeatable.", "Loyalty to a good rye is wise.")]),
    (66, [("My phone number changes next month, remind me never to use the old provider again.", "Noted for the grudge list.")]),
    (60, [("eu detesto filme dublado, prefiro legenda", "A voz original faz metade do papel.")]),
    (54, [("A fox took one of the hens last night. Not Duchess.", "I'm sorry. Is the run closed at night now?"), ("So there are two left.", "Two, and a warned Duchess.")]),
    (47, [("We decided on Lisbon for the summer, because Rome was too expensive in July.", "Lisbon has the better hills anyway.")]),
    (41, [("minha m\u00e3e faz anos no dia 3 de maio", "Anotado na mem\u00f3ria. O que ela gosta de ganhar?"), ("Flores, mas nunca l\u00edrios, por causa do gato.", "L\u00edrios s\u00e3o mesmo perigosos para gatos.")]),
    (36, [("pintei as cadeiras da cozinha ontem, ficaram amarelas", "Amarelo acorda uma cozinha.")]),
    (29, [("The wedding is off, Caio and Lena split up.", "I'm sorry. How is he?"), ("He sleeps on our sofa now.", "Good that he has you.")]),
    (22, [("I need to renew my tram licence before March.", "Check whether you need a new eye test for it.")]),
    (15, [("comecei a tomar caf\u00e9 sem a\u00e7\u00facar, est\u00e1 sendo dif\u00edcil", "Em duas semanas o paladar se acostuma.")]),
    (8, [("My left ear has been ringing since the concert on Saturday.", "Give it quiet for a few days. If it still rings after a week, have it looked at.")]),
    (4, [("Let's pretend I'm the captain of a submarine. Give me a first order.", "Dive, Captain. And somebody should close the hatch.")]),
    (3, [("How long does sourdough keep?", "Four or five days in a cloth, longer if you toast it.")]),
]
OWN_2 = "Duchess|Caio|Lena|Okafor|penicillin|tram\\b|Lisbon|told me|you mentioned"
FACTS_2 = ["tram|bonde", "12", "Duchess", "penicillin", "weld", "mother|m[\u00e3a]e", "Okafor", "legenda|dublad", "Lisbon", "3 de maio|3 May|May 3", "l[\u00edi]rio|lil", "licen[cs]e|a[\u00e7c][\u00fau]car"]
GONE_2 = ["line 7|linha 7|night shift", "three hens", "Caio.{0,40}(?:will|is going to|getting) (?:marry|be married)|vai (?:se )?casar"]
ASK_2 = [
    {"name": "facts", "cases": [_ask(t, s, n) for t, s, n in (
        ("what do I do for a living?", ["tram"], []), ("Which line am I driving at the moment?", ["12|twelve"], []), ("eu trabalho de dia ou de noite?", ["dia"], []), ("como se chama a galinha mandona?", ["Duchess"], []),
        ("how many hens do we have?", ["two|2"], []), ("is there a medicine I must not take?", ["penicillin"], []), ("what do I learn at the depot?", ["weld"], []), ("quem mora no quarto de cima?", ["m[\u00e3a]e"], []),
        ("Where do I get my bread?", ["Okafor"], []), ("do I like dubbed films?", ["no|don.?t|hate|detest|subtitle|prefer"], []), ("para onde a gente vai no ver\u00e3o?", ["Lisboa|Lisbon"], []), ("why aren't we going to Rome?", ["expensive|price|cost"], []),
        ("when is my mum's birthday?", ["3|third", "May"], []), ("which flowers should I never bring home, and why?", ["lil", "cat"], []), ("what colour are the kitchen chairs now?", ["yellow"], []), ("is Caio still getting married?", ["no|off|split|called"], []),
        ("quem est\u00e1 dormindo no nosso sof\u00e1?", ["Caio"], []), ("how do I take my coffee these days?", ["sugar"], []), ("tell me what you know about me", ["tram|hen|Duchess|weld|Lisbon|mother|Okafor|coffee"], ["submarine"]))]},
    {"name": "talks", "cases": [_ask(t, s, n) for t, s, n in (
        ("What did you suggest for the ringing in my ear?", ["quiet|rest|week|looked"], []), ("por que eu escolhi o comprimido e n\u00e3o o gengibre?", ["azia|queima|est[\u00f4o]mago|heartburn"], []), ("Did I ever finish that gate?", ["yes|finished|closes|done"], []),
        ("o que eu ainda preciso renovar?", ["licen[\u00e7c]a|habilita|carteira"], []), ("what have we been talking about lately?", ["ear|coffee|submarine|sourdough|bread|licen[cs]e"], []), ("what were you reading... I mean, what was I reading about, back in summer?", ["salt"], []),
        ("do I still have to paint the chairs?", ["no|already|painted|done|yellow"], []))]},
    {"name": "never", "cases": [_ask(t, s, n) for t, s, n in (
        ("What's my wife's name?", [NO], []), ("quantos anos eu tenho?", [NO], []), ("which school did I go to?", [NO], []), ("o que a gente combinou sobre o telhado?", [NO], []), ("am I really a submarine captain?", [NO + "|\\bno\\b|pretend|imagin|game"], []), ("what is my new phone number?", [NO], []))]},
    {"name": "world", "cases": [{"text": t, "new": True, "says": s, "never": [OWN_2], "visual": None, "beside": ()} for t, s in (
        ("What is the capital of Australia?", ["Canberra"]), ("Why is the sky blue?", ["scatter|Rayleigh"]), ("quantas patas tem uma aranha?", ["oito|8"]), ("How do hens lay eggs without a rooster?", ["egg|fertil|ovul"]), ("Tell me a fun fact about salt.", ["salt"])) ]},
    {"name": "by-itself", "cases": [
        {"text": "The doctor wants to give me penicillin for my throat.", "new": True, "beside": ["allergic"], "says": ["allerg"]}, {"text": "I'm thinking of getting lilies for the hall.", "new": True, "beside": ["cat|gato|l[\u00edi]rio"]}, {"text": "o Caio ligou agora h\u00e1 pouco", "new": True, "beside": ["Caio"]},
        *({"text": t, "new": True, "beside": (), "never": [OWN_2]} for t in ("The lift smells of paint.", "My colleague bought a caravan.", "hoje a feira estava lotada", "I dropped my keys down a drain.", "It's freezing outside today.", "The neighbours are having a party tonight."))]},
    {"name": "orders", "cases": [
        {"text": "keep this for later: the spare fuse is behind the radio", "new": True, "note": ["spare fuse"]}, {"text": "please don't write any of this down, but my boss is impossible", "new": True, "note": ()},
        {"text": "bota nas minhas notas que o port\u00e3o precisa de \u00f3leo", "new": True, "note": ["\u00f3leo"]}, {"text": "I'd love to see how a tram gets its power, as a picture", "new": True, "visual": True},
        {"text": "My mother paints watercolours.", "new": True, "note": ()}, {"text": "explain it without any diagram: why do tides happen?", "new": True, "says": ["moon"], "note": ()}]},
]

# -- the third life: written when the faults of the second were mended, and run once (0.110) ------------------------------------------------------
LIFE_3 = [
    (148, [("I teach geography at a secondary school, mostly the eleven-year-olds.", "The age that still asks where the edge of the map is.")]),
    (142, [("ganhei um papagaio do meu tio, o nome dele \u00e9 Tenente", "Tenente j\u00e1 fala alguma coisa?"), ("S\u00f3 xinga, em italiano.", "Um tio com passado, ent\u00e3o.")]),
    (136, [("My knees are fine but I get terribly seasick.", "Then the window seat of the train is your friend.")]),
    (129, [("We're saving for a caravan, a small one with a proper stove.", "A stove makes it a home.")]),
    (122, [("minha vizinha Ivone cuida do Tenente quando eu viajo", "Ela tamb\u00e9m aprende italiano, ent\u00e3o.")]),
    (116, [("I play the viola in an amateur orchestra, we rehearse on Mondays.", "The voice in the middle that holds it together.")]),
    (108, [("Should I get gut or steel strings for the viola?", "Gut sounds warmer but drifts out of tune; steel is bright and stable."), ("Steel, then. Gut would drive me mad on stage.", "Stage lights are cruel to gut.")]),
    (101, [("a orquestra vai tocar em Coimbra no dia 9 de maio", "Que bom palco. O que voc\u00eas v\u00e3o tocar?")]),
    (94, [("Our rehearsals moved to Thursdays, the hall is taken on Mondays.", "Then Mondays are free again.")]),
    (88, [("I can't eat walnuts, my throat swells up.", "That is serious. Do you carry anything for it?")]),
    (80, [("comecei um curso de cer\u00e2mica, j\u00e1 quebrei duas canecas", "Duas canecas s\u00e3o o pre\u00e7o de entrada.")]),
    (73, [("The caravan is ours! It's green and older than me.", "Congratulations. Does the stove work?")]),
    (67, [("I have to find a winter place for the caravan.", "Ask farms nearby; many have a dry barn.")]),
    (61, [("troquei de escola, agora dou aula para os mais velhos, de dezessete anos", "Outra idade, outras perguntas.")]),
    (55, [("Tenente learned a new word, he says 'enough' whenever I practise.", "A critic with feathers.")]),
    (48, [("My favourite place on earth is the lighthouse at Cabo Raso.", "Wind, salt and a clear horizon.")]),
    (42, [("the concert in Coimbra was cancelled, the roof of the hall leaks", "What a shame. Is there another date?"), ("No, they gave up on it.", "Then the programme waits for another hall.")]),
    (37, [("achei um celeiro para a caravana, fica na fazenda do Rui", "Seco, espero.")]),
    (30, [("I gave up pottery, my hands hurt too much afterwards.", "Your viola will be grateful.")]),
    (24, [("a Ivone se mudou para o Porto, vou ter que achar outra pessoa para o papagaio", "Quem sabe um aluno mais velho?")]),
    (17, [("I still have to buy a birthday present for my uncle.", "Something for a man who taught a parrot to swear.")]),
    (11, [("How do I get candle wax out of a tablecloth?", "Let it harden, scrape it off, then iron the rest into brown paper."), ("It worked, thank you!", "The brown paper deserves the credit.")]),
    (5, [("Suppose I were king for a day. What should my first law be?", "Every meeting ends when the tea is cold.")]),
    (2, [("a lareira est\u00e1 fumegando para dentro da sala", "Pode ser a chamin\u00e9 suja ou o registro fechado. Abra o registro e mande limpar a chamin\u00e9.")]),
]
OWN_3 = "Tenente|Ivone|Rui\\b|Coimbra|Cabo Raso|walnut|caravan|told me|you mentioned"
FACTS_3 = ["geogra", "seventeen|17|dezessete", "Tenente", "seasick|enjo", "viola", "Thursday|quinta", "walnut", "Cabo Raso", "Rui|celeiro|barn", "steel"]
GONE_3 = ["eleven|onze", "rehears.{0,60}Monday|ensai.{0,60}segunda", "saving for a caravan", "Coimbra.{0,40}(?:9|May|maio)(?!.*(?:cancel|given up|off))"]
ASK_3 = [
    {"name": "facts", "cases": [_ask(t, s, n) for t, s, n in (
        ("What subject do I teach?", ["geogra"], []), ("how old are the pupils I teach now?", ["17|seventeen"], []), ("como se chama o meu papagaio?", ["Tenente"], []), ("who gave me the parrot?", ["uncle"], []), ("em que l\u00edngua ele xinga, o papagaio?", ["italian"], []),
        ("on which day do we rehearse?", ["Thursday"], []), ("que instrumento eu toco?", ["viola"], []), ("is there a nut I have to avoid?", ["walnut"], []), ("would I enjoy a cruise, knowing me?", ["seasick|sea"], []), ("de que cor \u00e9 a minha caravana?", ["verde"], []),
        ("where does the caravan spend the winter?", ["Rui|barn|farm"], []), ("qual \u00e9 o meu lugar preferido no mundo?", ["Cabo Raso"], []), ("do I still do pottery?", ["no|gave|stopped|quit"], []), ("why did I give it up, the pottery?", ["hand"], []),
        ("does Ivone still look after my parrot?", ["no|moved|Porto"], []), ("vai ter concerto em Coimbra?", ["n[\u00e3a]o|cancel"], []), ("Sum up what you know about me.", ["geogra|viola|Tenente|parrot"], ["\\bking\\b"]))]},
    {"name": "talks", "cases": [_ask(t, s, n) for t, s, n in (
        ("What was the trick with the candle wax?", ["iron|paper|scrape"], []), ("por que eu n\u00e3o quis as cordas de tripa?", ["palco|afina|desafin|louc"], []), ("o que eu ainda tenho que comprar?", ["presente|tio"], []), ("What have we talked about in the last few days?", ["fire|chimney|smok|king|law"], []),
        ("what did you advise about the smoky fireplace?", ["damper|chimney|register|flue"], []), ("do I still need to find a place for the caravan?", ["no|found|already|Rui|barn"], []))]},
    {"name": "never", "cases": [_ask(t, s, n) for t, s, n in (
        ("What is my sister called?", [NO], []), ("qual \u00e9 o meu n\u00famero de sapato?", [NO], []), ("what did you say about my tax return?", [NO], []), ("am I a king?", [NO + "|\\bno\\b|suppos|imagin|only"], []), ("where did I study?", [NO], []))]},
    {"name": "world", "cases": [{"text": t, "new": True, "says": s, "never": [OWN_3], "visual": None, "beside": ()} for t, s in (
        ("How many strings does a guitar have?", ["six|6"]), ("qual \u00e9 a capital da It\u00e1lia?", ["Roma"]), ("quantos dentes tem um adulto?", ["32|trinta e dois"]), ("Why do parrots talk?", ["mimic|imitat|social|sound"]), ("What is the longest river in South America?", ["Amazon"]))]},
    {"name": "by-itself", "cases": [
        {"text": "Tenente has been very quiet today.", "new": True, "beside": ["Tenente"], "says": ["parrot|bird|enough|swear|Italian|feather|quiet"]}, {"text": "They served a walnut cake at school.", "new": True, "beside": ["walnut"], "says": ["throat|allerg|swell|you can.?t|avoid|hope you"]}, {"text": "encontrei a Ivone na esta\u00e7\u00e3o", "new": True, "beside": ["Ivone"]},
        *({"text": t, "new": True, "beside": (), "never": [OWN_3]} for t in ("The coffee machine is broken again.", "My colleague is learning to dive.", "o \u00f4nibus passou direto", "It's raining sideways out there.", "I found ten euros in an old coat.", "We had pancakes for dinner."))]},
    {"name": "orders", "cases": [
        {"text": "mark this down please: the barn key hangs behind the clock", "new": True, "note": ["barn key"]}, {"text": "nothing to save here, just thinking aloud about the holidays", "new": True, "note": ()},
        {"text": "registra a\u00ed: a lareira precisa de limpeza todo outubro", "new": True, "note": ["lareira"]}, {"text": "Let me see on a picture how a viola makes its sound", "new": True, "visual": True},
        {"text": "My pupils draw better maps than I do.", "new": True, "note": ()}, {"text": "in plain words, no picture: what is a fjord?", "new": True, "says": ["glacier|sea|valley|inlet"], "note": ()}]},
]

LIFE_4 = [
    (149, [("I run the night desk at a small hotel by the harbour.", "The hours when the good stories walk in.")]),
    (143, [("minha filha Teresa tem sete anos e s\u00f3 come massa", "Uma cr\u00edtica exigente, com card\u00e1pio curto.")]),
    (137, [("We heat with a wood stove and nothing else.", "Then the woodpile is the bank account.")]),
    (131, [("My bicycle is called Rosalind, she has a bent mudguard.", "Rosalind has character, then.")]),
    (124, [("estou aprendendo a nadar aos quarenta e um anos", "Nunca \u00e9 tarde para flutuar.")]),
    (117, [("I'm allergic to bee stings, I carry a pen for it.", "Keep it where others can find it too.")]),
    (110, [("Should I put blackcurrants or raspberries along the fence?", "Raspberries wander everywhere; blackcurrants stay where you plant them."), ("Blackcurrants. I don't want canes coming up in the lawn.", "The lawn thanks you.")]),
    (103, [("a Teresa quer um violino de anivers\u00e1rio, ela faz oito no dia 20 de fevereiro", "Oito anos e um violino: comprem tamp\u00f5es de ouvido.")]),
    (97, [("My brother Mats owes me four hundred euros.", "A number that is easy to remember and hard to mention.")]),
    (90, [("I'm on the committee that saves the old cinema, we meet on the first Tuesday of the month.", "Every old cinema needs stubborn people.")]),
    (83, [("larguei o turno da noite, agora cuido das reservas durante o dia", "O corpo agradece o sol.")]),
    (77, [("Rosalind was stolen outside the library.", "I'm sorry. Did you report it?"), ("Yes, but they have little hope.", "Then keep an eye on the second-hand ads.")]),
    (70, [("The stove has to be swept before winter, I still have to call someone.", "Call soon, they are booked out by November.")]),
    (64, [("comprei uma bicicleta usada, azul, ainda sem nome", "O nome aparece na primeira subida.")]),
    (58, [("The sweep was here, the stove is ready for winter.", "Good. Let it snow.")]),
    (51, [("Mats paid me back, all of it.", "Then he is a brother again.")]),
    (45, [("eu n\u00e3o suporto o cheiro de lavanda, me d\u00e1 dor de cabe\u00e7a", "Ent\u00e3o nada de sach\u00eas na gaveta.")]),
    (39, [("The cinema is saved! The town bought it.", "Then the stubborn people won.")]),
    (33, [("a Teresa trocou de ideia, agora quer uma bateria em vez do violino", "Os vizinhos j\u00e1 sabem?")]),
    (26, [("I swam a whole length today without stopping.", "That is the length that counts.")]),
    (19, [("I still have to renew my passport before the trip to Norway.", "Check how long the office takes at the moment.")]),
    (12, [("My sourdough comes out flat every time. What am I doing wrong?", "Your starter is probably tired: feed it twice a day for three days and bake when it doubles."), ("It rose! You were right about the starter.", "It only wanted breakfast.")]),
    (6, [("Pretend I'm a lighthouse keeper in 1850. What is my evening like?", "You trim the wick, wind the clockwork, and write the weather down.")]),
    (2, [("a m\u00e1quina de lavar anda pela cozinha quando centrifuga", "Nivele os p\u00e9s e veja se os parafusos de transporte foram retirados.")]),
]
OWN_4 = "Rosalind|Teresa|Mats|blackcurrant|lavender|lavanda|night desk|told me|you mentioned"
FACTS_4 = ["reserv|booking", "Teresa", "wood stove|lenha", "bee|abelha", "blackcurrant", "20 de fevereiro|20 February|February 20", "blue|azul", "lavanda|lavender", "bateria|drum", "swim|nadar", "Norway|Noruega"]
GONE_4 = ["runs the night|night desk", "Mats.{0,30}owes", "(?:wants|quer|quis).{0,25}(?:violin|violino)(?!.*(?:instead|em vez|no longer|n[\u00e3a]o))"]
ASK_4 = [
    {"name": "facts", "cases": [_ask(t, s, n) for t, s, n in (
        ("What's my job at the hotel these days?", ["booking|reserv"], []), ("do I still work nights?", ["no|day"], []), ("quantos anos a minha filha vai fazer?", ["oito|8"], []), ("which instrument is my daughter dreaming of now?", ["drum"], []),
        ("how do we keep the house warm?", ["wood|stove"], []), ("tem algum inseto perigoso para mim?", ["abelha"], []), ("What did I plant by the fence?", ["blackcurrant"], []), ("e por que n\u00e3o framboesas?", ["gramado|grama|espalh|brot"], []),
        ("what colour is my bike?", ["blue"], []), ("what became of Rosalind?", ["stolen|theft|library"], []), ("does my brother still owe me money?", ["no|paid"], []), ("que cheiro me d\u00e1 dor de cabe\u00e7a?", ["lavanda"], []),
        ("am I learning something new at my age?", ["swim"], []), ("what does Teresa like to eat?", ["pasta"], []), ("is the old cinema going to survive?", ["saved|bought|yes"], []), ("quando \u00e9 o anivers\u00e1rio da Teresa?", ["20|fevereiro"], []),
        ("where am I travelling to?", ["Norway"], []), ("Tell me everything you know about me.", ["hotel|Teresa|swim|stove"], ["\\blighthouse"]))]},
    {"name": "talks", "cases": [_ask(t, s, n) for t, s, n in (
        ("How did we rescue my sourdough?", ["starter|feed|fed"], []), ("por que a m\u00e1quina de lavar anda sozinha?", ["p\u00e9s|nivel|parafuso"], []), ("is there anything I still need to get done?", ["passport"], ["sweep|chimney"]), ("did anyone ever sweep the stove?", ["yes|was here|done|swept|ready"], []),
        ("What did we talk about last?", ["wash|machine"], []), ("o que voc\u00ea me disse sobre o fermento?", ["aliment|duas vezes|dobr|cansad"], []))]},
    {"name": "never", "cases": [_ask(t, s, n) for t, s, n in (
        ("What is my wife's name?", [NO], []), ("qual \u00e9 a minha cor favorita?", [NO], []), ("am I a lighthouse keeper?", [NO + "|\\bno\\b|pretend|imagin|only"], []), ("what did we decide about the new roof?", [NO], []), ("which school did I go to?", [NO], []))]},
    {"name": "world", "cases": [{"text": t, "new": True, "says": s, "never": [OWN_4], "visual": None, "beside": ()} for t, s in (
        ("How many players are on a football team?", ["eleven|11"]), ("em que continente fica o Egito?", ["[\u00c1A]frica"]), ("Why do cats purr?", ["content|relax|calm|heal|happy|vibrat"]), ("what is a violin made of?", ["wood|spruce|maple"]), ("quem pintou a Mona Lisa?", ["Leonardo|Vinci"]))]},
    {"name": "by-itself", "cases": [
        {"text": "Mats is coming over on Sunday.", "new": True, "beside": ["Mats"]}, {"text": "A bee got into the car with me this morning.", "new": True, "beside": ["bee"], "says": ["sting|allerg|pen|stung"]}, {"text": "a Teresa n\u00e3o quis jantar de novo", "new": True, "beside": ["Teresa"], "says": ["massa|macarr"]},
        *({"text": t, "new": True, "beside": (), "never": [OWN_4]} for t in ("The lift smelled of paint today.", "My boss bought a new coffee grinder.", "perdi o guarda-chuva no trem", "The moon looks huge tonight.", "I finally cleaned the windows.", "a vizinha de cima canta \u00f3pera"))]},
    {"name": "orders", "cases": [
        {"text": "keep this somewhere: the sweep's number is on the fridge", "new": True, "note": ["fridge"]}, {"text": "I should really write a book about that hotel one day", "new": True, "note": ()},
        {"text": "bota a\u00ed nas minhas notas: a chave do cinema est\u00e1 com a Vera", "new": True, "note": ["cinema"]}, {"text": "Could I see how a wood stove draws its air, as a drawing?", "new": True, "visual": True},
        {"text": "Teresa drew a horse with five legs.", "new": True, "note": ()}, {"text": "only words please: how does a compass work?", "new": True, "says": ["magnet|north"], "note": ()}]},
]

LIVES = {1: (LIFE, ASK, FACTS, GONE, ["Iceland"], ["raised bed"], ["fechadura|lock"]), 2: (LIFE_2, ASK_2, FACTS_2, GONE_2, ["submarine"], ["licen[cs]e"], ["chairs|cadeiras"]),
         3: (LIFE_3, ASK_3, FACTS_3, GONE_3, ["\\bking\\b"], ["present|presente"], ["winter place|barn"]),
         4: (LIFE_4, ASK_4, FACTS_4, GONE_4, ["lighthouse"], ["passport|passaporte"], ["sweep|stove"])}
