"""What Arnold says while a simulation runs, written by hand for each lab (read by ``tours.py``).

    @lab: related labs          the simulations offered beside it
    > preset | text             the lab moves to this preset while the text is said
    > key=value ... | text      or these controls move
    # text                      said while the formulas are on screen
    = note                      what each formula of the lab says, in the lab's own order
    + preset | text             said instead of the tour when that preset (or key=value) is asked for by name
    - preset | text             the same, where the lab's formulas are not the ones this preset follows

English ~ Portuguese. Every figure and date here is meant literally: check a source before changing one.
"""

TEXTS = r"""
@epicycles: epicycle_draw string
> start | Every arrow is a spinning circle riding on the one before it, and the pen sits on the very last tip. Five circles, and you can already smell a square wave. ~ Cada seta é um círculo girando em cima do anterior, e a caneta fica na ponta da última. Com cinco círculos já dá para sentir o cheiro de uma onda quadrada.
> one | Take four of them away and one pure sine is left. Smooth, honest, a little dull. ~ Tire quatro deles e sobra um seno puro. Suave, honesto, um pouco sem graça.
# On paper it is a single line: take the odd frequencies and divide each by its own number. ~ No papel é uma linha só: pegue as frequências ímpares e divida cada uma pelo próprio número.
> sharp | Now sixty circles. The flat parts go flat and the corners go sharp, except for that little horn at each jump. It never leaves; it only gets thinner. ~ Agora sessenta círculos. O que é plano fica plano e os cantos ficam vivos, menos aquele chifrinho em cada salto. Ele nunca vai embora, só fica mais fino.
= Every odd frequency once, divided by its number. Each term is one circle. ~ Cada frequência ímpar uma vez, dividida pelo seu número. Cada termo é um círculo.
= The horn beside a jump stays about 9 % of the step tall, however many terms you add. ~ O chifre ao lado do salto fica com cerca de 9 % do degrau, por mais termos que você some.
- saw | A sawtooth. Same trick as the square wave, only now every harmonic is invited, odd and even. ~ Uma dente de serra. O mesmo truque da onda quadrada, só que agora todos os harmônicos foram convidados, pares e ímpares.
- tri | A triangle wave. It has no jumps, so the circles shrink with the square of their number, and four of them are nearly enough. ~ Uma onda triangular. Ela não tem saltos, então os círculos encolhem com o quadrado do número, e quatro deles já quase bastam.
- shape=pulse | A short pulse. To be brief, a wave needs a whole crowd of circles. ~ Um pulso curto. Para ser breve, uma onda precisa de uma multidão de círculos.

@epicycle_draw: epicycles fractal
> heart | This heart is drawn by twenty-four circles, each turning at its own steady pace. No hand, no tricks. ~ Este coração é desenhado por vinte e quatro círculos, cada um girando no seu ritmo constante. Sem mão, sem truque.
> rough | Give a star only six circles and it comes out like a starfish after a long weekend. Corners need the small, fast ones. ~ Dê só seis círculos a uma estrela e ela sai como uma estrela-do-mar depois de um fim de semana longo. Os cantos precisam dos pequenos e rápidos.
# The first line is the drawing. The second says how big each circle has to be. ~ A primeira linha é o desenho. A segunda diz o tamanho que cada círculo precisa ter.
> butterfly | Eighty circles, and it is a butterfly. You can draw a closed line of your own too, and they will trace it back. ~ Oitenta círculos, e vira uma borboleta. Você também pode desenhar a sua própria linha fechada, e eles a refazem.
= Every circle adds one arrow that turns k times per round. ~ Cada círculo soma uma seta que gira k vezes por volta.
= The size and starting angle of circle k: how much of the drawing turns at that pace. ~ O tamanho e o ângulo inicial do círculo k: quanto do desenho gira naquele ritmo.
+ star | A star, in sixty circles. The points are the expensive part: sharp corners need small circles that spin fast. ~ Uma estrela, com sessenta círculos. As pontas são a parte cara: cantos vivos precisam de círculos pequenos que giram rápido.

@linear_map: vector_field neural_net
> stretch | A two by two matrix moves the whole plane at once. Follow the two arrows: where they land tells you where everything lands. ~ Uma matriz dois por dois move o plano inteiro de uma vez. Siga as duas setas: onde elas param diz onde tudo vai parar.
> shear | This is a shear. The grid leans over like a deck of cards, and the area stays exactly the same. ~ Isto é um cisalhamento. A grade se inclina como um baralho, e a área continua exatamente a mesma.
# Four numbers do it, and one of the lines below them, the determinant, is how much the area grows. ~ Quatro números fazem isso, e uma das linhas abaixo deles, o determinante, diz quanto a área cresce.
> flat | And this one squashes the plane onto a single line. The determinant is zero, and no matrix in the world can undo it. ~ E esta esmaga o plano em uma única reta. O determinante é zero, e nenhuma matriz do mundo desfaz isso.
= Each new coordinate is a mix of the two old ones. ~ Cada coordenada nova é uma mistura das duas antigas.
= How much areas grow. Zero: the plane is flattened. Negative: it is flipped over. ~ Quanto as áreas crescem. Zero: o plano é achatado. Negativo: ele é virado.
= Directions that only stretch and do not turn, and by how much. ~ Direções que só esticam, sem girar, e por quanto.
+ rotate | A turn of forty-five degrees. The area stays as good as the same, and no direction is left where it was. ~ Um giro de quarenta e cinco graus. A área fica praticamente igual, e nenhuma direção continua onde estava.
+ mirror | A mirror. The determinant has gone negative, which is algebra's way of saying that the plane was flipped over. ~ Um espelho. O determinante ficou negativo, que é o jeito da álgebra de dizer que o plano foi virado.
+ same | The matrix that does nothing at all. Every other one starts from here, so take hold of an arrow and pull. ~ A matriz que não faz absolutamente nada. Todas as outras começam daqui, então pegue uma seta e puxe.

@taylor: derivative epicycles
> sin | A polynomial has no idea what a sine is. Around this point, degree five does a very convincing impression all the same. ~ Um polinômio não faz ideia do que é um seno. Mesmo assim, perto deste ponto, o grau cinco faz uma imitação bem convincente.
> degree=13 | Raise the degree and the impression reaches further out on both sides. ~ Aumente o grau e a imitação vai mais longe dos dois lados.
# Each new term matches one more derivative at the center: value, slope, bend, and so on. ~ Cada termo novo acerta mais uma derivada no centro: valor, inclinação, curvatura, e assim por diante.
> limit | This curve is perfectly smooth, and still the copy refuses to pass one and minus one. The wall is hidden among the complex numbers, at plus and minus i. ~ Esta curva é perfeitamente suave, e mesmo assim a cópia se recusa a passar de um e menos um. O muro está escondido nos números complexos, em mais e menos i.
= The k-th derivative at the center, divided by k factorial, is the weight of the k-th power. ~ A derivada k no centro, dividida por k fatorial, é o peso da potência k.
= What is missing: it shrinks fast near the center and may explode far from it. ~ O que falta: encolhe rápido perto do centro e pode explodir longe dele.
+ exp | The exponential. It is its own derivative, so every term is as simple as it gets, and with enough of them the copy keeps up everywhere. ~ A exponencial. Ela é a própria derivada, então cada termo é o mais simples possível, e com termos suficientes a cópia acompanha em toda parte.
+ log | The logarithm, copied around one. The copy gets no further than two, because on the other side, at zero, the curve falls off a cliff. ~ O logaritmo, copiado em volta do um. A cópia não passa do dois, porque do outro lado, no zero, a curva despenca.
+ bell | The bell curve. Degree ten holds on to the top of it nicely, and then dives away on both sides. ~ A curva de sino. O grau dez segura bem o topo, e depois mergulha dos dois lados.
+ ladder | Every degree up to nine, all at once. The higher the degree, the longer it holds on to the cosine. ~ Todos os graus até nove, de uma vez. Quanto maior o grau, mais tempo ele se segura no cosseno.

@vector_field: fluid double_pendulum
> swirl | Every point carries an arrow, and these specks simply do as they are told. ~ Cada ponto carrega uma seta, e estes grãozinhos simplesmente obedecem.
> saddle | A saddle: traffic comes in from above and below, and leaves to the sides. ~ Uma sela: o trânsito chega por cima e por baixo e sai pelos lados.
# Two formulas are the whole law: how fast to go sideways, and how fast to go up. ~ Duas fórmulas são a lei inteira: a velocidade para o lado e a velocidade para cima.
> cycle | Here every path, from inside or outside, ends on the same loop. Van der Pol used this one to model a heartbeat. ~ Aqui todo caminho, de dentro ou de fora, termina na mesma volta. Van der Pol usou este para modelar o batimento do coração.
= The speed in each direction depends only on where you are. ~ A velocidade em cada direção só depende de onde você está.
= How much the field spreads out at a point, and how much it turns. ~ Quanto o campo se espalha em um ponto, e quanto ele gira.
+ pendulum | A pendulum, drawn as a map of everything it can do. The closed eyes are swings; the wavy lines above them are full turns. ~ Um pêndulo, desenhado como um mapa de tudo o que ele pode fazer. Os olhos fechados são balanços; as linhas onduladas acima deles são voltas completas.
+ cells | Whirlpools in rows, each turning against its neighbours, like gears. ~ Redemoinhos em fileiras, cada um girando ao contrário dos vizinhos, como engrenagens.
+ prey | A spiral inwards. Whatever you drop in here ends up in the middle. ~ Uma espiral para dentro. O que você soltar aqui termina no meio.

@explorer: derivative taylor
> wave | One formula, four letters, and each of them has exactly one job. ~ Uma fórmula, quatro letras, e cada uma tem exatamente uma função.
> b=3 | Turn b up and the waves crowd together. ~ Aumente o b e as ondas se apertam.
# The slope at each point is a curve of its own, and it is drawn along with this one. ~ A inclinação em cada ponto é uma curva própria, desenhada junto com esta.
> beat | These are two notes of nearly the same pitch. They agree, quarrel, and agree again. Piano tuners listen for exactly that. ~ Aqui são duas notas quase da mesma altura. Elas concordam, brigam e concordam de novo. Afinadores de piano escutam exatamente isso.
= Any formula of x, with four numbers for you to turn. ~ Qualquer fórmula de x, com quatro números para você girar.
= The slope of the curve at x. ~ A inclinação da curva em x.
+ parabola | A parabola. The first letter opens or closes it, and the last one lifts it. ~ Uma parábola. A primeira letra a abre ou fecha, e a última a levanta.
+ damped | A wave that runs out of breath. One factor swings, the other keeps it on a leash. ~ Uma onda que perde o fôlego. Um fator balança, o outro o mantém na coleira.
+ logistic | An S-curve: slow at first, then all at once, then out of room. Many things that grow look like this. ~ Uma curva em S: devagar no começo, depois tudo de uma vez, depois sem espaço. Muita coisa que cresce tem essa cara.
+ cubic | A cubic. One hill, one valley, and a change of mind in the middle. ~ Uma cúbica. Um morro, um vale e uma mudança de ideia no meio.

@derivative: integral taylor
> cubic | Two points on a curve and one straight line through them. So far, that is all a slope is. ~ Dois pontos em uma curva e uma reta passando por eles. Por enquanto, inclinação é só isso.
> h=0.05 | Now slide the second point in. The line settles, and the number it settles on is the derivative. ~ Agora traga o segundo ponto para perto. A reta se acalma, e o número em que ela para é a derivada.
# Written down, it is one honest fraction and a limit that closes the gap. ~ No papel é uma fração honesta e um limite que fecha a distância.
> corner | At a sharp corner it never settles. The left says one thing, the right says another, so there is no slope at all. ~ Em um bico ela nunca se acalma. A esquerda diz uma coisa, a direita diz outra, então não existe inclinação.
= Rise over run, while the run shrinks to nothing. ~ Subida dividida pelo passo, enquanto o passo encolhe até nada.
+ parabola | A parabola. Its slope grows at a steady rate, so the curve of slopes is a straight line. ~ Uma parábola. A inclinação cresce em ritmo constante, então a curva das inclinações é uma reta.
+ sine | A sine. Follow its slope all the way along, and you have drawn a cosine. ~ Um seno. Acompanhe a inclinação dele do começo ao fim, e você desenhou um cosseno.
+ exp | An exponential. Its slope is always the same share of its height. Compound interest, in other words. ~ Uma exponencial. A inclinação é sempre a mesma parte da altura. Em outras palavras, juros compostos.

@integral: derivative monte_carlo
> few | Eight strips under a curve. Rough work, but it is already an area. ~ Oito tiras embaixo de uma curva. Trabalho grosseiro, mas já é uma área.
> middle | The same eight strips, measured at their middles instead of their edges. Far better, and it cost nothing. ~ As mesmas oito tiras, medidas no meio em vez da borda. Muito melhor, e não custou nada.
# The long S is an old letter for "sum", and that is precisely what it does. ~ O S comprido é uma letra antiga para "soma", e é exatamente o que ele faz.
> many | Eighty strips, and there is almost nothing left over. Take that to the limit and you have an integral. ~ Oitenta tiras, e quase não sobra nada. Leve isso ao limite e você tem uma integral.
= Height times width, added over ever thinner strips. ~ Altura vezes largura, somadas em tiras cada vez mais finas.
+ line | A curve that only climbs, measured at the right edge of every strip. So the sum comes out a little too high. ~ Uma curva que só sobe, medida na borda direita de cada tira. Por isso a soma sai um pouco alta demais.
+ rule=trapezoid | Trapezoids. Every strip gets a slanted roof, and when you double the strips the error drops to about a quarter. ~ Trapézios. Cada tira ganha um telhado inclinado, e quando você dobra o número de tiras o erro cai para cerca de um quarto.

@unit_circle: epicycles pendulum_wave
> start | One point walks round a circle. Its height is the sine, and how far it reaches sideways is the cosine. That is the whole secret. ~ Um ponto anda em volta de um círculo. A altura dele é o seno, e o quanto ele alcança para o lado é o cosseno. O segredo é só esse.
> thirty | At thirty degrees the height is exactly one half. ~ Em trinta graus, a altura é exatamente meio.
# Square both, add them, and you always get one. That is Pythagoras turning up again. ~ Eleve os dois ao quadrado, some, e dá sempre um. É Pitágoras aparecendo de novo.
> back | Past half a turn, at two hundred and ten, both are negative. Nothing dramatic: the point is simply down and to the left. ~ Depois de meia volta, em duzentos e dez, os dois são negativos. Nada dramático: o ponto só está embaixo e à esquerda.
= The radius is 1, so the two sides of the triangle obey Pythagoras. ~ O raio é 1, então os dois lados do triângulo obedecem a Pitágoras.
= The tangent is the height divided by the reach: the slope of the radius. ~ A tangente é a altura dividida pelo alcance: a inclinação do raio.
+ fortyfive | Forty-five degrees. The two sides are equal, so the sine and the cosine are the same number. ~ Quarenta e cinco graus. Os dois lados são iguais, então o seno e o cosseno são o mesmo número.
+ sixty | Sixty degrees. Now it is the cosine that is exactly one half. ~ Sessenta graus. Agora é o cosseno que vale exatamente meio.

@bezier: epicycle_draw derivative
> cubic | Take points between points, then points between those. The last one draws the curve. ~ Pegue pontos entre pontos, e depois pontos entre esses. O último desenha a curva.
> t=0.85 | Slide along and watch the scaffolding walk. The last short line always touches the curve. ~ Deslize e veja os andaimes andarem. A última linha curta sempre encosta na curva.
# The formula is just a weighted average of the handles, with weights that shift as t moves. ~ A fórmula é só uma média dos pontos, com pesos que mudam conforme t anda.
> loop | Cross the handles and the curve ties itself in a loop. The letters you are reading are made of pieces like these. ~ Cruze as alças e a curva dá um laço. As letras que você está lendo são feitas de pedaços assim.
= Each handle pulls most strongly at its own moment, and the weights always add up to 1. ~ Cada ponto puxa mais forte no seu momento, e os pesos sempre somam 1.
+ quadratic | Three points only. One walks along the first line, one along the second, and a third walks between those two. ~ Só três pontos. Um anda pela primeira linha, outro pela segunda, e um terceiro anda entre os dois.
+ five | Five points. More handles, more rounds of points between points, and still one smooth curve. ~ Cinco pontos. Mais alças, mais rodadas de pontos entre pontos, e ainda uma única curva suave.

@central_limit: galton monte_carlo
> one | One die, thrown again and again. Flat: every face is as likely as the next. No bell anywhere. ~ Um dado, jogado de novo e de novo. Plano: cada face é tão provável quanto a outra. Nenhum sino por aqui.
> dice | Now average five dice at a time, and there it is. A bell, out of nowhere. ~ Agora faça a média de cinco dados por vez, e pronto. Um sino, do nada.
# The spread shrinks with the square root of how many you average, which is why four times the data only halves the error. ~ A largura encolhe com a raiz de quantos você junta, e por isso quatro vezes mais dados só cortam o erro pela metade.
> skew30 | Start from something hopelessly lopsided, average thirty at a time, and the bell turns up all the same. It is hard to stop, frankly. ~ Comece com algo completamente torto, faça a média de trinta por vez, e o sino aparece do mesmo jeito. Difícil de impedir, para ser sincero.
= The average of n values is nearly normal, whatever the values were like. ~ A média de n valores é quase normal, seja como forem os valores.
+ skew | Lopsided numbers, averaged only two at a time. The lean is still there; the bell needs a bigger crowd. ~ Números tortos, em médias de só dois. A inclinação continua lá; o sino precisa de mais gente.
+ two | Two humps to start with, averaged eight at a time. The average does not mind: one bell, in the middle. ~ Dois montes para começar, em médias de oito. A média não se importa: um sino só, no meio.
+ source=coin | Coins. Each one is heads or tails and nothing else, and yet their averages pile up into a bell. ~ Moedas. Cada uma é cara ou coroa e mais nada, e mesmo assim as médias se empilham em um sino.

@monte_carlo: central_limit integral
> steady | Throw darts at a square without looking. The share that lands in the circle is pi over four, so terrible aim gives you pi. ~ Jogue dardos em um quadrado sem olhar. A parte que cai no círculo é pi sobre quatro, então uma pontaria péssima lhe dá o pi.
# Four times the share inside. The error only shrinks with the square root of the darts. ~ Quatro vezes a parte de dentro. O erro só encolhe com a raiz do número de dardos.
> fast | So more darts help, but slowly. A hundred times as many buy you one more digit. ~ Então mais dardos ajudam, mas devagar. Cem vezes mais lhe compram um dígito a mais.
= The share inside is the ratio of the two areas. ~ A parte de dentro é a razão entre as duas áreas.
+ slow | One dart at a time, so that you can see how little each of them knows. ~ Um dardo por vez, para você ver como cada um deles sabe pouco.

@gradient_descent: neural_net regression
> valley | Three walkers on one hillside, all told the same thing: go down. In this narrow valley the plain one zigzags while the others stride along. ~ Três caminhantes na mesma encosta, todos com a mesma ordem: desça. Neste vale estreito o mais simples ziguezagueia enquanto os outros seguem a passos largos.
> trap | Bumpy ground. Now and then one settles in the wrong dip and is perfectly happy there. ~ Terreno cheio de buracos. De vez em quando um deles se acomoda no buraco errado e fica felicíssimo.
# The whole idea: look at the slope, step against it. Momentum simply remembers the last few steps. ~ A ideia inteira: olhe a inclinação e dê um passo contra ela. O momento só se lembra dos últimos passos.
> big | And with steps this big the plain walker overshoots, climbs the other side, and is never seen again. ~ E com passos deste tamanho o caminhante simples passa do ponto, sobe do outro lado e nunca mais é visto.
= Step downhill, by the learning rate times the slope. ~ Um passo morro abaixo, do tamanho da taxa de aprendizado vezes a inclinação.
= With momentum the walker keeps part of its speed. ~ Com momento, o caminhante guarda parte da velocidade.
+ bend | A bent valley. Getting down into it is easy; finding the lowest point along it takes patience. ~ Um vale curvo. Descer até ele é fácil; achar o ponto mais baixo ao longo dele exige paciência.
+ saddle | A saddle: flat in the middle, and downhill to the sides. Walkers hesitate there, and so do real networks. ~ Uma sela: plana no meio, e em descida para os lados. Os caminhantes hesitam ali, e as redes de verdade também.

@fractal: attractor life
> whole | Square a number, add a constant, repeat. The dark shape is every constant that never runs away. That is the entire recipe. ~ Eleve um número ao quadrado, some uma constante, repita. A forma escura são todas as constantes que nunca fogem. A receita inteira é essa.
> seahorse | Dive into the edge and it simply keeps going. This part is called the seahorse valley. ~ Mergulhe na borda e ela simplesmente continua. Esta parte se chama vale dos cavalos-marinhos.
# One line of algebra, and nobody has ever found the end of it. ~ Uma linha de álgebra, e ninguém nunca encontrou o fim dela.
> julia | Every point of the set has a Julia set of its own. This one looks rather like a dragon. ~ Cada ponto do conjunto tem um conjunto de Julia só dele. Este aqui parece bastante um dragão.
= The rule: square it, add c, and start again. ~ A regra: eleve ao quadrado, some c e recomece.
= A point belongs to the set when the sequence never gets further than 2 from zero. ~ Um ponto pertence ao conjunto quando a sequência nunca passa de 2 de distância do zero.
+ spiral | A spiral at the edge of the set. Its arms carry smaller spirals, and those carry smaller ones. ~ Uma espiral na borda do conjunto. Os braços carregam espirais menores, e essas carregam outras ainda menores.
+ dendrite | A Julia set that looks like lightning: all thread and no inside. ~ Um conjunto de Julia que parece um raio: só fio, sem nada dentro.
+ rabbit | Douady's rabbit. Look closely: its ears have ears. ~ O coelho de Douady. Olhe de perto: as orelhas têm orelhas.

@attractor: double_pendulum gravity
> butterfly | Two points start a thousandth apart and follow the same three rules. Give them a moment: one will choose the left wing while the other chooses the right. ~ Dois pontos começam a um milésimo de distância e seguem as mesmas três regras. Dê um tempinho: um vai escolher a asa esquerda enquanto o outro escolhe a direita.
> calm | Turn rho down to fourteen and the storm is over. Everything settles on one spot. ~ Baixe o rho para catorze e a tempestade acaba. Tudo se acomoda em um ponto só.
# Three short equations. Edward Lorenz was only trying to understand the weather. ~ Três equações curtas. Edward Lorenz só estava tentando entender o tempo.
> halvorsen | Other rules, another shape. That is the nice thing about chaos: you never know where the point is, but you always know the shape. ~ Outras regras, outra forma. É isso que o caos tem de bom: você nunca sabe onde está o ponto, mas sempre sabe a forma.
= The first pull: x chases y. ~ O primeiro puxão: x persegue y.
= The second depends on how far z has climbed. ~ O segundo depende de quanto z subiu.
= z grows with the product of the other two, and leaks away. ~ z cresce com o produto dos outros dois, e vaza.
= The gap between two twins grows by about e every unit of time. ~ A distância entre dois gêmeos cresce cerca de e vezes por unidade de tempo.
- rossler | Rössler's attractor. One single fold: the path spirals outwards, is lifted over, and is laid back into the middle. ~ O atrator de Rössler. Uma dobra só: o caminho sai em espiral, é levantado por cima e volta para o meio.
- thomas | Thomas's attractor. The same rule for all three directions, and a path that wanders about as if it had lost its keys. ~ O atrator de Thomas. A mesma regra para as três direções, e um caminho que perambula como quem perdeu as chaves.
- aizawa | Aizawa's attractor: a sphere with a tube through the middle, drawn by one single line. ~ O atrator de Aizawa: uma esfera com um tubo no meio, desenhada por uma única linha.
- system=chen | Chen's attractor. A close relative of Lorenz's butterfly, with a rather worse temper. ~ O atrator de Chen. Um parente próximo da borboleta de Lorenz, com um humor bem pior.

@double_pendulum: attractor pendulum_wave
> wild | A pendulum hanging on a pendulum, with a twin that starts almost exactly the same. Watch how long they stay friends. ~ Um pêndulo pendurado em outro pêndulo, com um gêmeo que começa quase exatamente igual. Veja por quanto tempo eles continuam amigos.
> gentle | With a small swing it behaves beautifully. Chaos needs energy. ~ Com um balanço pequeno ele se comporta muito bem. O caos precisa de energia.
# The equations are nobody's idea of pretty, but they are exact. Nothing in them is random. ~ As equações não são bonitas para ninguém, mas são exatas. Não há nada de aleatório nelas.
> tumble | Balanced on its head, a thousandth of a degree decides everything. That is also why nobody can promise you the weather in three weeks. ~ Equilibrado de cabeça para baixo, um milésimo de grau decide tudo. É também por isso que ninguém pode lhe prometer o tempo daqui a três semanas.
= How fast the upper rod turns faster, from both angles and both speeds. ~ A aceleração da haste de cima, a partir dos dois ângulos e das duas velocidades.
= The same for the lower rod. ~ O mesmo para a haste de baixo.
= The difference between the two angles ties them together. ~ A diferença entre os dois ângulos amarra uma à outra.
+ heavy | A heavy weight on the lower rod. It throws the upper one about like a handbag. ~ Um peso grande na haste de baixo. Ele sacode a de cima como se fosse uma bolsa.
+ moon | A double pendulum on the Moon. The chaos is just as complete, only slower. ~ Um pêndulo duplo na Lua. O caos é igualmente completo, só que mais lento.

@pendulum_wave: unit_circle string
> classic | Fifteen pendulums, each a touch shorter than the one before. Nobody conducts them; each keeps its own time. ~ Quinze pêndulos, cada um um tiquinho mais curto que o anterior. Ninguém rege; cada um segue o próprio tempo.
> moment=wave | Before long they fall out of step, and the steps make a wave. ~ Logo eles saem do passo, e o descompasso forma uma onda.
# It is all in the length: a quarter of the length swings twice as fast. ~ Está tudo no comprimento: com um quarto do comprimento, balança duas vezes mais rápido.
> moment=opposite | Half way through, every other one is exactly opposite: two rows passing through each other. And at the end of the minute they are all in line again, as if nothing had happened. ~ Na metade do caminho, um sim, um não, eles ficam exatamente opostos: duas fileiras se atravessando. E no fim do minuto estão todos alinhados de novo, como se nada tivesse acontecido.
= The time of one swing depends on the length alone, for small swings. ~ O tempo de um balanço só depende do comprimento, para balanços pequenos.
= The lengths are chosen so that each one swings once more per cycle than the one before. ~ Os comprimentos são escolhidos para que cada um balance uma vez a mais por ciclo que o anterior.
+ many | Thirty pendulums. With more of them, the patterns in between get finer. ~ Trinta pêndulos. Com mais deles, os desenhos do meio ficam mais finos.
+ quick | The quick version: the whole dance in half a minute. ~ A versão rápida: a dança inteira em meio minuto.
+ slow | Slow and wide. Twelve pendulums, and a minute and a half until they are all together again. ~ Lento e amplo. Doze pêndulos, e um minuto e meio até estarem todos juntos de novo.

@gravity: spacetime attractor
> eight | Three equal bodies chasing each other along one figure eight. A computer found it in 1993, and it is so fragile that a sneeze would ruin it. ~ Três corpos iguais se perseguindo em um único oito. Um computador encontrou isto em 1993, e é tão frágil que um espirro estragaria tudo.
> planets | The ordinary way to live: one heavy star, and planets that keep falling and keep missing. ~ O jeito comum de viver: uma estrela pesada, e planetas que não param de cair e não param de errar.
# Every body pulls on every other, and the pull fades with the square of the distance. Newton's one line. ~ Cada corpo puxa todos os outros, e o puxão enfraquece com o quadrado da distância. A linha única de Newton.
> galaxies | And two galaxies in collision. The stars almost never touch; gravity alone draws out those long tails. ~ E duas galáxias em colisão. As estrelas quase nunca se tocam; a gravidade sozinha puxa essas caudas longas.
= The acceleration of each body is the sum of the pulls of all the others. ~ A aceleração de cada corpo é a soma dos puxões de todos os outros.
+ binary | Two stars circling each other, and a planet that has to get along with both. ~ Duas estrelas girando uma em volta da outra, e um planeta que precisa se dar bem com as duas.
+ triangle | Lagrange's triangle: three bodies that turn together as if they were bolted to one plate. Balanced, but only just. ~ O triângulo de Lagrange: três corpos que giram juntos como se estivessem parafusados na mesma placa. Equilibrado, mas por pouco.
+ chaos | Several bodies and no plan at all. Somebody usually gets thrown out in the end. ~ Vários corpos e nenhum plano. No fim, alguém costuma ser expulso.

@spacetime: gravity optics
> star | A star dents the space around it, and light that only wants to go straight comes out bent. I have exaggerated the bend so that you can see it. ~ Uma estrela afunda o espaço ao redor, e a luz, que só quer ir reto, sai torta. Exagerei a curva para você conseguir ver.
> hole | Now a black hole: some of the light circles it, and some never comes back. ~ Agora um buraco negro: parte da luz dá voltas nele, e parte nunca volta.
# The closer the ray passes, the more it bends. That is the first line, and it made Einstein famous in 1919. ~ Quanto mais perto o raio passa, mais ele entorta. É a primeira linha, e ela deixou Einstein famoso em 1919.
> binary | Two heavy ones, spiralling in. The ripples are gravitational waves; we first caught one in 2015. ~ Dois corpos pesados, em espiral. As ondulações são ondas gravitacionais; pegamos a primeira em 2015.
= The angle of the bend: more mass, more bend; more distance, less. ~ O ângulo do desvio: mais massa, mais desvio; mais distância, menos.
= The path of a light ray around the mass, solved step by step here. ~ O caminho de um raio de luz ao redor da massa, resolvido passo a passo aqui.

@gas: central_limit fluid
> room | Pressure is nothing but this: tiny hits on a wall, far too many to count. ~ Pressão é só isto: batidinhas em uma parede, tantas que não dá para contar.
> squeeze | Half the room, twice the hits. The pressure doubles. ~ Metade do espaço, o dobro das batidas. A pressão dobra.
# Pressure times volume follows the temperature. Everything you see here hides in that line. ~ Pressão vezes volume acompanha a temperatura. Tudo o que você vê aqui se esconde nessa linha.
> hot | Heat it up, and everybody runs faster and hits harder. ~ Esquente, e todo mundo corre mais e bate mais forte.
= The gas law: N molecules, and k that turns temperature into energy. ~ A lei dos gases: N moléculas, e k que transforma temperatura em energia.
= Temperature is the average energy of the molecules, nothing more mysterious. ~ Temperatura é a energia média das moléculas, nada mais misterioso.
+ insulated | No heat gets in or out. Push the piston now and the gas warms up, just as a bicycle pump does. ~ Nenhum calor entra ou sai. Empurre o pistão agora e o gás esquenta, como uma bomba de bicicleta.

@galton: central_limit monte_carlo
> fair | Twelve rows of pegs, and a coin toss at each one. No ball knows where it is going. ~ Doze fileiras de pinos, e um cara ou coroa em cada um. Nenhuma bolinha sabe para onde vai.
> rate=60 | But the pile knows. Give it a crowd, and the bell appears. ~ Mas o monte sabe. Mande uma multidão, e o sino aparece.
# The first line simply counts the ways: there are many routes to the middle and only one to each edge. ~ A primeira linha só conta os caminhos: há muitos para o meio e apenas um para cada ponta.
> lean | Lean the pegs, and the whole bell walks to one side, just as well behaved. ~ Incline os pinos, e o sino inteiro anda para um lado, igualmente comportado.
= Of n tosses, k go right: the number of ways, times the chance of one way. ~ De n sorteios, k vão para a direita: o número de caminhos vezes a chance de um caminho.
= The width of the pile grows only with the square root of the rows. ~ A largura do monte só cresce com a raiz do número de fileiras.
+ few | Only four rows. There are sixteen ways down, and six of them end in the middle. ~ Só quatro fileiras. Há dezesseis caminhos para baixo, e seis deles terminam no meio.
+ tall | Eighteen rows. The pile is already hard to tell from a perfect bell. ~ Dezoito fileiras. O monte já é difícil de distinguir de um sino perfeito.

@sandbox: sandbox3d double_pendulum
> wreck | Real rigid bodies, real collisions. So naturally we begin with a wrecking ball. ~ Corpos rígidos de verdade, colisões de verdade. Então, claro, começamos com uma bola de demolição.
> cradle | Newton's cradle: as many balls leave as arrive. Momentum and energy leave them no other choice. ~ O berço de Newton: saem tantas bolas quantas chegam. O momento e a energia não lhes dão outra escolha.
# Force makes things speed up, torque makes them turn, and bounce is just the ratio of the speeds. ~ A força acelera as coisas, o torque as faz girar, e o quique é só a razão entre as velocidades.
> moon | A tower on the Moon. It falls the same way, only in less of a hurry. ~ Uma torre na Lua. Ela cai do mesmo jeito, só que com menos pressa.
= Newton's law, for moving and for turning. ~ A lei de Newton, para andar e para girar.
= Bounce: how much of the speed survives the hit. ~ O quique: quanto da velocidade sobrevive à batida.
+ mix | All sorts of shapes, dropped in a heap. Pick one up and throw it; they can take it. ~ Formas de todo tipo, jogadas em um monte. Pegue uma e arremesse; elas aguentam.
+ float | No gravity and no friction. Whatever you push keeps going until it meets something. ~ Sem gravidade e sem atrito. O que você empurrar continua até encontrar alguma coisa.
+ water | Under water, where everything takes its time. ~ Debaixo d'água, onde tudo acontece sem pressa.
+ balls | A hundred and seventy balls in one box. Shake them a little, and they behave almost like a liquid. ~ Cento e setenta bolinhas em uma caixa. Sacuda um pouco, e elas se comportam quase como um líquido.

@sandbox3d: sandbox gravity
> dominoes | Sixty-four dominoes and one push. Each gives back more energy than it took, so the wave runs on. ~ Sessenta e quatro dominós e um empurrão. Cada um devolve mais energia do que recebeu, então a onda continua.
> wall | A brick wall, held together by weight and friction and nothing else. Click to throw a ball at it. I shall look the other way. ~ Um muro de tijolos, preso só pelo peso e pelo atrito. Clique para jogar uma bola nele. Eu finjo que não vi.
# Every contact pushes back, and friction can only hold as much as the push allows. ~ Cada contato empurra de volta, e o atrito só segura o quanto esse empurrão permite.
> moon | The same wall on the Moon: every brick takes the scenic route down. ~ O mesmo muro na Lua: cada tijolo desce pelo caminho mais panorâmico.
= Gravity plus every push from whatever it touches. ~ A gravidade mais cada empurrão do que ele encosta.
= Friction holds, up to a share of the push. After that, things slide. ~ O atrito segura até uma parte do empurrão. Depois disso, as coisas escorregam.
+ tower | A tower of blocks. Aim for the lower half if you are in a hurry. ~ Uma torre de blocos. Mire na metade de baixo se estiver com pressa.
+ pit | A ball pit. Throw something in; nobody will tell you off. ~ Uma piscina de bolinhas. Jogue alguma coisa lá dentro; ninguém vai reclamar.

@ripple: string optics
> two | Two sources in one tank. Along the dashed lines the waves cancel, and the water simply stays still. ~ Duas fontes no mesmo tanque. Ao longo das linhas tracejadas as ondas se cancelam, e a água simplesmente fica parada.
> slits | One wave through two slits, and the same quiet lines come back. Thomas Young did this with light in 1801, and light turned out to be a wave. ~ Uma onda por duas fendas, e as mesmas linhas quietas voltam. Thomas Young fez isto com luz em 1801, e a luz se revelou uma onda.
# Quiet means half a wavelength late: one crest arrives exactly on top of a trough. ~ Quieto quer dizer meia onda de atraso: uma crista chega bem em cima de um vale.
> doppler | Move the source and the waves bunch up in front of it. That is an ambulance driving past. ~ Mova a fonte e as ondas se amontoam na frente dela. É uma ambulância passando.
= The wave equation: a bump speeds up towards the level of its neighbours. ~ A equação da onda: uma saliência acelera em direção ao nível dos vizinhos.
= Where the two paths differ by half a wavelength, crest meets trough. ~ Onde os dois caminhos diferem de meia onda, crista encontra vale.
- against | Two sources, exactly out of step. The quiet lines sit where the waves would otherwise be strongest. ~ Duas fontes, exatamente fora de passo. As linhas quietas ficam onde as ondas seriam mais fortes.
- single | One narrow slit. The wave squeezes through and fans out on the other side: that is diffraction. ~ Uma fenda estreita. A onda se espreme por ela e se abre em leque do outro lado: isso é difração.
- lens | A lens for waves. They travel more slowly inside it, so the fronts bend and come together at a point. ~ Uma lente para ondas. Elas andam mais devagar dentro dela, então as frentes se curvam e se juntam em um ponto.
- dish | A dish. The ripples start in one spot, and the bowl sends them off as a straight beam. ~ Uma antena parabólica. As ondas nascem em um ponto, e a curva as manda embora em um feixe reto.
- rain | Calm water. Touch it, and see what one finger can do. ~ Água parada. Toque nela, e veja o que um dedo consegue fazer.

@optics: light_room spacetime
> prism | White light goes in, every colour comes out, because glass bends blue a little more than red. ~ Entra luz branca, saem todas as cores, porque o vidro entorta o azul um pouco mais que o vermelho.
> rainbow | Inside a raindrop the light goes in, bounces once off the back, and comes out again in colours. A few million of those and you have a rainbow. ~ Dentro de uma gota de chuva a luz entra, bate uma vez no fundo e sai de novo em cores. Alguns milhões delas e você tem um arco-íris.
# It all comes from one rule at the surface, and a glass that treats every colour slightly differently. ~ Tudo vem de uma regra na superfície, e de um vidro que trata cada cor de um jeito um pouco diferente.
> fibre | And in a glass fibre the light meets the wall at such a flat angle that it cannot leave. Most of the internet lives in there. ~ E em uma fibra de vidro a luz encontra a parede em um ângulo tão raso que não consegue sair. A maior parte da internet mora aí dentro.
= Snell's law: the angle changes when the speed of light changes. ~ A lei de Snell: o ângulo muda quando a velocidade da luz muda.
= Short waves, blue ones, feel the glass a little more. ~ As ondas curtas, as azuis, sentem o vidro um pouco mais.
= The share that is reflected instead of passing through. ~ A parte que é refletida em vez de atravessar.
+ lens | A lens. The rays go in side by side and meet at one point. Nearly: those at the edge always meet a little early. ~ Uma lente. Os raios entram lado a lado e se encontram em um ponto. Quase: os da borda sempre se encontram um pouco antes.
+ telescope | A telescope. The first lens gathers the light, and the second makes it straight again, narrower and brighter. ~ Um telescópio. A primeira lente junta a luz, e a segunda a endireita de novo, mais estreita e mais brilhante.
+ caustic | Glasses on a table, in the sun. Those bright curves are called caustics, and you have certainly met them at breakfast. ~ Copos em uma mesa, no sol. Essas curvas brilhantes se chamam cáusticas, e você certamente já as encontrou no café da manhã.
- dish | A curved mirror that brings every ray to the same point. That is why big telescopes use mirrors, and why your satellite dish is a dish. ~ Um espelho curvo que leva todos os raios ao mesmo ponto. É por isso que os grandes telescópios usam espelhos, e que a sua antena é um prato.
+ spread | A hollow lens. It sends the rays apart, as if they all came from one point behind it. ~ Uma lente côncava. Ela afasta os raios, como se todos viessem de um ponto atrás dela.

@light_room: optics monte_carlo
> direct | One bounce only. The lamp, the things it touches, and pitch black everywhere else. ~ Só um quique. A lâmpada, o que ela toca, e escuridão total no resto.
> boxes | Let the light bounce eight times and the room comes alive. Look how the walls lend their colour to the boxes. ~ Deixe a luz quicar oito vezes e a sala ganha vida. Veja como as paredes emprestam a cor às caixas.
# One equation: what leaves a point is what it glows, plus everything that arrives there from anywhere else. ~ Uma equação: o que sai de um ponto é o que ele emite, mais tudo o que chega ali de qualquer outro lugar.
> glass | A glass ball gathers the light into that bright patch underneath: a caustic. The grain is honest too. Wait, and it clears. ~ Uma bola de vidro junta a luz naquela mancha clara embaixo: uma cáustica. O granulado também é honesto. Espere, e ele some.
= The rendering equation. Films and games both work on some version of it. ~ A equação de renderização. Filmes e jogos trabalham com alguma versão dela.
+ soft | A big lamp makes soft shadows, because at their edge a point still sees part of the lamp. ~ Uma lâmpada grande faz sombras suaves, porque na beirada delas um ponto ainda vê parte da lâmpada.
+ mirror | A mirror ball. It has hardly any colour of its own; what you see in it is the rest of the room. ~ Uma bola espelhada. Ela quase não tem cor própria; o que você vê nela é o resto da sala.

@charges: ripple vector_field
> dipole | A plus and a minus. The lines leave one and end on the other, and always cross the rings at right angles. ~ Um positivo e um negativo. As linhas saem de um e terminam no outro, e sempre cruzam os anéis em ângulo reto.
> same | Two alike, and they want nothing to do with each other. Exactly half way between them there is no field at all. ~ Dois iguais, e eles não querem nada um com o outro. Exatamente no meio dos dois não há campo nenhum.
# Each charge pushes with the square of the distance, and the pushes simply add up. ~ Cada carga empurra com o quadrado da distância, e os empurrões simplesmente se somam.
> plates | Two rows of opposite charges, and between them the field is almost perfectly even. That is a capacitor, and your phone is full of them. ~ Duas fileiras de cargas opostas, e entre elas o campo é quase perfeitamente uniforme. Isso é um capacitor, e o seu telefone está cheio deles.
= The field is the sum of what every charge does on its own. ~ O campo é a soma do que cada carga faz sozinha.
= The field points straight downhill on the map of the potential. ~ O campo aponta direto para baixo no mapa do potencial.
+ uneven | Two against minus one. Half of the stronger charge's lines end on the weaker one, and the rest leave for good. ~ Dois contra menos um. Metade das linhas da carga mais forte termina na mais fraca, e o resto vai embora de vez.
+ quad | Four charges in a square, plus and minus in turn. From far away they nearly cancel, so the field dies off quickly. ~ Quatro cargas em um quadrado, positivo e negativo alternados. De longe elas quase se cancelam, então o campo some depressa.

@fluid: vector_field patterns
> ink | Ink in water. Stir it with the mouse, and it answers with the real equations of flow. ~ Tinta na água. Mexa com o mouse, e ela responde com as equações reais do escoamento.
> street | Now wind past a post. The whirls peel off left, right, left, right, and that rhythm is what makes wires hum. ~ Agora vento passando por um poste. Os redemoinhos se soltam à esquerda, à direita, à esquerda, à direita, e é esse ritmo que faz os fios zumbirem.
# These are the Navier-Stokes equations. Prove that they always behave in three dimensions, and a million dollars is yours. ~ Estas são as equações de Navier-Stokes. Prove que elas sempre se comportam em três dimensões, e um milhão de dólares é seu.
> spin | The same wind, coloured by the way it turns: one colour for each direction. ~ O mesmo vento, colorido pelo jeito que gira: uma cor para cada sentido.
= Newton's law for a drop: carried along, pushed by pressure, slowed by its neighbours. ~ A lei de Newton para uma gota: levada pela corrente, empurrada pela pressão, freada pelos vizinhos.
= Water is neither made nor lost: what flows in flows out. ~ Água não surge nem some: o que entra sai.
= One number that tells smooth flow from whirls: speed times size, over stickiness. ~ Um número que separa o fluxo liso dos redemoinhos: velocidade vezes tamanho, dividido pela viscosidade.
+ smooth | Ink without the extra swirl. Calm and smooth, nearly smoke. ~ Tinta sem o redemoinho extra. Calma e lisa, quase fumaça.

@patterns: life boids
> coral | Two chemicals, one feeding on the other. Nobody draws anything, and still a coral grows. ~ Duas substâncias, uma se alimentando da outra. Ninguém desenha nada, e mesmo assim cresce um coral.
> spots | Change two numbers by a hair, and you get spots that split like cells. ~ Mude dois números por um fio de cabelo, e você tem manchas que se dividem como células.
# Both spread, one eats, one fades. Alan Turing suggested in 1952 that chemistry like this could draw patterns on animals. ~ As duas se espalham, uma come, uma some. Alan Turing sugeriu em 1952 que uma química assim poderia desenhar os padrões dos animais.
> maze | A hair more, and it is a maze of stripes. Somewhere a zebra is nodding. ~ Mais um fio de cabelo, e é um labirinto de listras. Em algum lugar uma zebra está concordando.
= The food: it spreads, gets eaten and is topped up. ~ O alimento: se espalha, é comido e é reposto.
= The eater: it spreads, grows on the food and is taken away. ~ Quem come: se espalha, cresce com o alimento e é retirado.
+ worms | Worms. They grow at the tips and keep out of each other's way. ~ Minhocas. Elas crescem pelas pontas e não entram no caminho umas das outras.
+ holes | Holes. The same chemistry, turned inside out. ~ Buracos. A mesma química, virada do avesso.
+ waves | Restless waves. With this little food nothing ever settles; the fronts just keep chasing each other. ~ Ondas inquietas. Com tão pouco alimento nada se acomoda; as frentes só ficam correndo umas atrás das outras.
+ bubbles | Bubbles. Plenty of food this time, and the pattern closes up into cells. ~ Bolhas. Desta vez há bastante alimento, e o padrão se fecha em células.

@wave_packet: ripple charges
> tunnel | This particle has too little energy to climb the wall. Part of it turns up on the other side anyway. ~ Esta partícula tem pouca energia para subir o muro. Parte dela aparece do outro lado mesmo assim.
> thick | Make the wall thicker and almost nothing gets through. Every bit of width cuts it by the same factor. ~ Engrosse o muro e quase nada passa. Cada pedacinho de largura corta pelo mesmo fator.
# Schrödinger's equation moves the wave, and the second line says how fast the leak dies away inside a wall. ~ A equação de Schrödinger move a onda, e a segunda linha diz com que rapidez o vazamento morre dentro do muro.
> bowl | Put it in a bowl and it swings to and fro like an ordinary ball, which is rather polite of it. ~ Coloque em uma tigela e ela balança de lá para cá como uma bola comum, o que é muito educado da parte dela.
= The rule for how the wave changes from one moment to the next. ~ A regra de como a onda muda de um instante para o outro.
= What gets through falls exponentially with the width of the wall. ~ O que atravessa cai exponencialmente com a largura do muro.
+ over | Now it has energy to spare, and part of it turns back all the same. A ball would never do that. ~ Agora ela tem energia de sobra, e mesmo assim uma parte volta. Uma bola nunca faria isso.
+ two | Two walls with a small room between them. At the right energy it slips through both surprisingly well. ~ Duas paredes com uma salinha entre elas. Na energia certa ela passa pelas duas surpreendentemente bem.
+ well | A pit this time, and part of the wave bounces off a hole in the ground. Properly odd. ~ Um poço desta vez, e parte da onda quica em um buraco no chão. Esquisito de verdade.

@sorting: pathfinding life
> small | Ten bars, slowly. Amber is a question, pink is a move. ~ Dez barras, devagar. Âmbar é uma pergunta, rosa é uma troca.
> bubble | Bubble sort. It works, in the way that emptying a pool with a spoon works. ~ Bubble sort. Funciona, do jeito que esvaziar uma piscina com uma colher funciona.
# Double the bars and the first family needs about four times the work; the second, little more than twice. ~ Dobre as barras e a primeira família precisa de umas quatro vezes mais trabalho; a segunda, pouco mais que o dobro.
> quick | Quicksort picks one bar, splits the rest around it, and does the same again on each side. Same result, far fewer questions. ~ O quicksort escolhe uma barra, separa o resto em volta dela e repete de cada lado. Mesmo resultado, muito menos perguntas.
= Compare nearly everything with everything. ~ Comparar quase tudo com tudo.
= Split in halves, again and again: only a few rounds are needed. ~ Dividir ao meio, várias vezes: bastam poucas rodadas.
+ merge | Merge sort. It puts small pieces in order first, and then zips them together two at a time. ~ Merge sort. Primeiro ele ordena pedaços pequenos, e depois os junta como um zíper, dois a dois.
+ best | Nearly sorted already, and here humble insertion sort beats them all. Knowing your data is half the job. ~ Quase em ordem desde o início, e aqui a humilde ordenação por inserção ganha de todas. Conhecer os dados é metade do trabalho.
+ heap | Heapsort. It keeps the largest bar on top of a heap, takes it off, mends the heap, and goes on until nothing is left. ~ Heapsort. Ele mantém a maior barra no topo de uma pilha, tira, conserta a pilha, e continua até não sobrar nada.
+ algorithm=insertion | Insertion sort: take the next bar and slide it into place, the way you sort a hand of cards. ~ Ordenação por inserção: pegue a próxima barra e deslize até o lugar dela, do jeito que se arruma uma mão de cartas.
+ algorithm=selection | Selection sort: search everything that is left for the one that comes next, put it there, and search everything again. ~ Ordenação por seleção: procure em tudo o que falta a próxima da fila, coloque no lugar, e procure em tudo de novo.
+ algorithm=shell | Shell sort: insertion sort with long arms. First it puts far-apart bars in order, then closer and closer ones. ~ Shell sort: a inserção com braços compridos. Primeiro ele ordena barras distantes, depois outras cada vez mais próximas.

@pathfinding: sorting neural_net
> dijkstra | Dijkstra searches in every direction alike. It always finds the shortest way, after looking nearly everywhere. ~ O Dijkstra procura igualmente em todas as direções. Sempre acha o caminho mais curto, depois de olhar quase em toda parte.
> astar | A star has a hunch about where the goal is, and follows it. The way is just as short, and it looked at fewer cells. ~ O A estrela tem um palpite de onde está o destino, e o segue. O caminho é igualmente curto, e ele olhou menos células.
# The hunch is one plus sign: how far you have come, plus how far it looks from here. ~ O palpite é um sinal de mais: quanto você já andou, mais quanto parece faltar daqui.
> depth | Depth first just charges down one corridor until it meets a wall. It arrives eventually, with stories. ~ A busca em profundidade se joga em um corredor até dar de cara com a parede. Uma hora ela chega, cheia de histórias.
= The cost so far plus a guess of what is left. A guess that is never too high keeps the way shortest. ~ O custo até aqui mais um palpite do que falta. Um palpite que nunca exagera garante o caminho mais curto.
- greedy | Greedy search runs straight at the goal and never looks back. Quick, and quite often wrong about the way. ~ A busca gulosa corre direto para o destino e nunca olha para trás. Rápida, e com frequência errada sobre o caminho.
+ maze | A star, in a maze. The hunch helps less in here, because the walls keep making a liar of it. ~ O A estrela em um labirinto. O palpite ajuda menos aqui, porque as paredes vivem fazendo dele um mentiroso.
+ scatter | Diagonal steps, around scattered blocks. With nothing much in the way, the search hardly looks to the sides. ~ Passos na diagonal, em volta de blocos espalhados. Sem muita coisa no caminho, a busca quase não olha para os lados.
- algorithm=breadth | Breadth first: ring after ring, like a ripple. When every step costs the same, the first way it finds is the shortest. ~ Busca em largura: um anel depois do outro, como uma onda na água. Quando todo passo custa o mesmo, o primeiro caminho que ela acha é o mais curto.

@life: patterns boids
> gun | Four rules and no designer. This little machine fires a glider every thirty steps, forever. ~ Quatro regras e nenhum projetista. Esta maquininha dispara um planador a cada trinta passos, para sempre.
> acorn | This one starts from seven cells. It then keeps itself busy for more than five thousand steps. ~ Este começa com sete células. Depois se mantém ocupado por mais de cinco mil passos.
# Three neighbours: a birth. Two or three: it stays. Anything else, and it is gone. ~ Três vizinhos: um nascimento. Dois ou três: continua. Qualquer outra coisa, e some.
> random | And from pure noise you get order, blinking at you. ~ E do puro ruído sai ordem, piscando para você.
= n is the number of living neighbours, out of eight. ~ n é o número de vizinhos vivos, entre oito.
+ pulsar | Pulsars. Three pictures, over and over, like a very small clock. ~ Pulsares. Três imagens, sem parar, como um relógio bem pequeno.
- maze | Seven cells, and a rule called Maze. It does exactly what it says. ~ Sete células, e uma regra chamada Labirinto. Ela faz exatamente o que promete.
- seeds | A rule called Seeds. Every living cell dies at the very next step, and still the whole thing explodes. ~ Uma regra chamada Seeds. Toda célula viva morre já no passo seguinte, e mesmo assim a coisa toda explode.

@epidemic: regression boids
> free | Each dot is a person. With no measures at all, the wave runs through nearly everybody. ~ Cada ponto é uma pessoa. Sem nenhuma medida, a onda passa por quase todo mundo.
> distance | If most people keep still, the peak drops and the wave gets longer. Fewer at once: that is what flattening the curve meant. ~ Se a maioria fica parada, o pico cai e a onda fica mais longa. Menos gente de uma vez: era isso que achatar a curva queria dizer.
# One number rules it: how many people each case infects. Push it below one, and it dies out. ~ Um número manda em tudo: quantas pessoas cada caso contamina. Abaixo de um, a coisa acaba.
> herd | With eight in ten vaccinated it fizzles out, although many are still unprotected. A simplified model, mind you, and not a forecast. ~ Com oito em cada dez vacinados ela se apaga, embora muitos continuem sem proteção. É um modelo simplificado, veja bem, não uma previsão.
= People move from healthy to ill to recovered; the speed depends on how many meet. ~ As pessoas passam de saudáveis a doentes a recuperadas; a velocidade depende de quantas se encontram.
= How many each case infects at the start, and the protected share that stops it. ~ Quantos cada caso contamina no início, e a parte protegida que interrompe tudo.
+ half | Half of them are vaccinated. The wave is smaller and slower, but it still finds a way through. ~ Metade está vacinada. A onda é menor e mais lenta, mas ainda acha um jeito de passar.

@neural_net: gradient_descent regression
> small | One single neuron. It can draw one straight border, and that is its whole personality. ~ Um único neurônio. Ele sabe desenhar uma fronteira reta, e essa é a personalidade inteira dele.
> circle | Give it two layers of five, and the border learns to curl around the middle, live. ~ Dê a ele duas camadas de cinco, e a fronteira aprende a se curvar em volta do meio, ao vivo.
# Each layer mixes, bends and passes on. Then every weight moves a little against its share of the mistake. ~ Cada camada mistura, dobra e passa adiante. Depois cada peso anda um pouquinho contra a sua parte do erro.
> spiral | A spiral is properly hard. It gets there by nudging a few hundred numbers, over and over. ~ Uma espiral é difícil de verdade. Ela chega lá ajustando algumas centenas de números, sem parar.
= One layer: weigh what comes in, add a bias, bend the result. ~ Uma camada: pesar o que entra, somar um viés, dobrar o resultado.
= How wrong the network is, on average. ~ O quanto a rede erra, em média.
= Learning: every weight takes one small step downhill. ~ Aprender: cada peso dá um passinho morro abaixo.
+ moons | Two moons, hooked into each other. No straight line can part them, so the network has to learn to bend. ~ Duas luas, enganchadas uma na outra. Nenhuma reta separa as duas, então a rede precisa aprender a se curvar.
+ relu | The same idea with ReLU inside. It can only make straight cuts, so every curve it draws has corners. ~ A mesma ideia com ReLU por dentro. Ela só faz cortes retos, então toda curva que desenha tem quinas.
+ data=xor | The XOR problem: opposite corners belong together. One neuron alone cannot do it, and in 1969 a book that said so made quite a stir. ~ O problema do XOR: cantos opostos ficam juntos. Um neurônio sozinho não consegue, e em 1969 um livro que dizia isso deu o que falar.

@search: neural_net pathfinding
> glasses | Find the glasses. One glance at the whole desk says where the colours fit, and the camera fits best. A closer look says no, and it moves on. ~ Ache os óculos. Uma olhada na mesa inteira diz onde as cores combinam, e a câmera combina mais. Um olhar de perto diz que não, e ela segue em frente.
> coarse | This is what it sees if it does not come closer. Twelve pixels across. It looks straight at the phone and does not recognise it. ~ É isto que ela vê se não chegar mais perto. Doze pixels de largura. Ela olha bem para o celular e não o reconhece.
# Two questions make the score: do the edges run the same way, and do the colours match? ~ Duas perguntas fazem a nota: as bordas correm na mesma direção, e as cores combinam?
> gone | Now the glasses are not on the desk at all. A good searcher has to be able to say so. ~ Agora os óculos nem estão na mesa. Quem procura bem precisa saber dizer isso.
= Colours: what the two pictures have in common, from zero to one. ~ Cores: o que as duas imagens têm em comum, de zero a um.
= Edges: one when they run alike everywhere, zero when they have nothing to do with each other. ~ Bordas: um quando correm iguais em toda parte, zero quando não têm nada a ver uma com a outra.
= The likeness: edges count a little more than colours. ~ A semelhança: as bordas contam um pouco mais que as cores.
+ twin | It wants the loose lens, and settles for the one on the camera. Same round edges, same colours, wrong answer. It is not even embarrassed. ~ Ela quer a lente solta, e se contenta com a da câmera. As mesmas bordas redondas, as mesmas cores, resposta errada. E nem fica sem graça.
+ under | The plant, with something lying on it. Part of its edges are gone, so the likeness drops, and the bar for yes has to come down with it. ~ A planta, com alguma coisa em cima. Parte das bordas sumiu, então a semelhança cai, e a exigência do sim tem que baixar junto.
+ dark | Bad light. Every pixel carries some noise. The colours suffer first, and the edges hold on a little longer. ~ Pouca luz. Cada pixel traz um pouco de ruído. As cores sofrem primeiro, e as bordas aguentam um pouco mais.
+ easy | The same desk, still without glasses, and a machine that is too easily pleased. It will find you some anyway. ~ A mesma mesa, ainda sem óculos, e uma máquina fácil demais de contentar. Ela vai achar uns para você mesmo assim.

@boids: life patterns
> flock | No leader and no plan. Each bird only watches its neighbours: not too close, same direction, stay together. ~ Sem líder e sem plano. Cada ave só observa as vizinhas: nem perto demais, mesma direção, todos juntos.
> swarm | Switch off "same direction", and the flock becomes a cloud of gnats. ~ Desligue o "mesma direção", e o bando vira uma nuvem de mosquitos.
# Three small pushes, added together. The flock itself is written down nowhere. ~ Três empurrõezinhos, somados. O bando em si não está escrito em lugar nenhum.
> fish | With "same direction" turned right up, you have a school of fish. Move the pointer in, and they panic. ~ Com o "mesma direção" no máximo, você tem um cardume. Aproxime o ponteiro, e eles entram em pânico.
= Keep apart, match the neighbours' speed, move to their middle. ~ Manter distância, igualar a velocidade dos vizinhos, ir para o meio deles.
+ blind | Short sight. Each bird sees only its very nearest neighbours, so the one big flock falls apart into many small ones. ~ Visão curta. Cada ave só vê as vizinhas mais próximas, então o grande bando se desfaz em muitos pequenos.
+ crowd | Fifteen hundred of them. The same three rules, and now it looks like starlings at dusk. ~ Mil e quinhentas delas. As mesmas três regras, e agora parecem estorninhos no fim da tarde.

@regression: gradient_descent central_limit
> line | Many messy points, one line. It sits where the squared misses are smallest. ~ Muitos pontos bagunçados, uma reta. Ela fica onde os erros ao quadrado são menores.
> outlier | One wild point, and the whole line leans over to please it. Squares punish big misses, so the loudest voice wins. ~ Um ponto maluco, e a reta inteira se inclina para agradá-lo. Os quadrados punem erros grandes, então quem grita mais alto ganha.
# Make the sum of the squares as small as it can be. The second line says how much of the ups and downs you have explained. ~ Faça a soma dos quadrados ser a menor possível. A segunda linha diz quanto dos altos e baixos você explicou.
> over | Degree eight tries to please everybody. It passes closer to every point and is useless in between. That is overfitting. ~ O grau oito tenta agradar a todos. Passa mais perto de cada ponto e é inútil entre eles. Isso é sobreajuste.
= The best curve is the one with the smallest sum of squared misses. ~ A melhor curva é a que tem a menor soma de erros ao quadrado.
= 1 explains everything, 0 is no better than the average. ~ 1 explica tudo, 0 não é melhor que a média.
+ under | A straight line through points that bend. It misses in a pattern, and a pattern in the misses means the model is too simple. ~ Uma reta por pontos que se curvam. Ela erra com um padrão, e um padrão nos erros quer dizer que o modelo é simples demais.
+ curve | A parabola, and the misses calm down. The simplest curve that does the job. ~ Uma parábola, e os erros se acalmam. A curva mais simples que dá conta do recado.

@string: epicycles chladni
> pluck | Pull a string and let go. It looks like one movement. ~ Puxe uma corda e solte. Parece um movimento só.
> tones | It is really a small choir: these are the pure tones inside it, all singing at once. ~ Na verdade é um pequeno coral: estes são os tons puros dentro dela, todos cantando juntos.
# The string can only hold waves that fit its length. Tighter or lighter, and the note goes up. ~ A corda só aceita ondas que cabem no comprimento dela. Mais esticada ou mais leve, e a nota sobe.
> pulse | And a single pulse runs to the end, flips over and comes back. That round trip is what sets the note. ~ E um pulso sozinho corre até a ponta, vira do avesso e volta. É essa ida e volta que define a nota.
= The movement is a sum of standing waves, each at a multiple of the same note. ~ O movimento é uma soma de ondas paradas, cada uma em um múltiplo da mesma nota.
= The lowest note: from the length, the tension and the weight of the string. ~ A nota mais grave: do comprimento, da tensão e do peso da corda.
+ third | The third tone on its own: three humps, two still points between them, and three times the pitch. ~ O terceiro tom sozinho: três barrigas, dois pontos parados entre elas, e três vezes a frequência.
- piano | A stiff string, like a piano wire. Its higher tones come out a little sharp, which is why tuners stretch the octaves. ~ Uma corda rígida, como a de um piano. Os tons mais altos saem um pouco agudos demais, e é por isso que os afinadores esticam as oitavas.

@chladni: string patterns
> three | Sand on a ringing plate. The grains hop away until they find the lines that stand still, so you are looking at a sound. ~ Areia em uma placa que vibra. Os grãos pulam até achar as linhas que ficam paradas, então você está olhando para um som.
> lace | A higher note, a finer lace. ~ Uma nota mais aguda, uma renda mais fina.
# The still lines are where the two waves cancel exactly. ~ As linhas paradas são onde as duas ondas se cancelam exatamente.
> star | Chladni showed these figures to Napoleon in 1809. A prize was offered to whoever could explain them, and Sophie Germain won it. ~ Chladni mostrou estas figuras a Napoleão em 1809. Ofereceram um prêmio a quem as explicasse, e Sophie Germain ganhou.
= Two waves at right angles, with m and n humps. The sand gathers where the sum is zero. ~ Duas ondas em ângulo reto, com m e n corcovas. A areia se junta onde a soma é zero.
+ one | One of the simplest figures. A low note, so the plate moves in a few big patches. ~ Uma das figuras mais simples. Uma nota grave, então a placa se move em poucas manchas grandes.
+ grid | Six by six: a plain grid. A high note, and small squares. ~ Seis por seis: uma grade simples. Uma nota aguda, e quadrados pequenos.

@curves: epicycles pendulum_wave
> swings | Three swings sideways while it makes four up and down. The two rates fit together, so the line closes and starts again exactly where it began. ~ Três balanços para os lados enquanto faz quatro para cima e para baixo. Os dois ritmos se encaixam, então a linha fecha e recomeça exatamente onde começou.
> rose | Now the angle turns while the distance swings. Four waves in one turn, eight petals. Yes, eight: the even ones get a free second helping. ~ Agora o ângulo gira enquanto a distância oscila. Quatro ondas numa volta, oito pétalas. Sim, oito: os números pares ganham uma segunda porção de graça.
# Each family is one line of algebra. Mostly sines, wearing different hats. ~ Cada família é uma linha de álgebra. Quase tudo seno, com chapéus diferentes.
> spiro | And this one you may remember from a toy box: a wheel rolling inside a ring, with a pen on its arm. ~ E este talvez você lembre de uma caixa de brinquedos: uma roda rolando dentro de um aro, com uma caneta no braço.
= Two swings at rates a and b; delta is the head start of the first. ~ Dois balanços nos ritmos a e b; delta é a vantagem do primeiro.
= The distance from the middle swings while the angle turns. ~ A distância até o centro oscila enquanto o ângulo gira.
= The hub goes round one way, and the pen round the hub. ~ O centro da roda dá a volta, e a caneta gira em torno dele.
+ near | Eight against nine, almost the same rate. The figure is nearly a circle that keeps changing its mind. ~ Oito contra nove, quase o mesmo ritmo. A figura é quase um círculo que não para de mudar de ideia.
+ lace | Seven waves spread over four turns. The petals overlap and it comes out woven. ~ Sete ondas espalhadas em quatro voltas. As pétalas se sobrepõem e sai uma trança.
+ star | A ring and a wheel that share almost nothing, so it takes a good many turns before the line comes home. ~ Um aro e uma roda que quase não têm divisor em comum, então são muitas voltas até a linha chegar em casa.
+ flower | The same wheel, but rolling round the outside of the ring. Now the loops point inwards. ~ A mesma roda, mas rolando por fora do aro. Agora os laços apontam para dentro.

@knot: one_side curves
> trefoil | The trefoil, the simplest knot there is: twice round the ring and three times through the hole. You could tie it in a shoelace, if you then glued the ends together. ~ O trevo, o nó mais simples que existe: duas vezes em volta do aro e três pelo buraco. Dava para fazer com um cadarço, desde que depois você colasse as pontas.
> cinque | Five times through the hole instead of three. It cannot be turned into the other one without scissors, and there is a proof of that. ~ Cinco vezes pelo buraco em vez de três. Não dá para transformar no outro sem tesoura, e existe uma prova disso.
# The whole knot is one angle going round, read twice: once times p, once times q. ~ O nó inteiro é um ângulo dando a volta, lido duas vezes: uma vezes p, outra vezes q.
> chain | Give both numbers a common divisor and it falls apart into two rings that will not let go of each other. ~ Dê aos dois números um divisor comum e ele se separa em dois anéis que não se largam.
= Round the ring p times while the distance swings q times. ~ Em volta do aro p vezes, enquanto a distância oscila q vezes.
= Up and down q times as well: together that is the way through the hole. ~ Para cima e para baixo também q vezes: juntos, é o caminho pelo buraco.
= The fewest crossings you can draw it with. ~ O menor número de cruzamentos com que dá para desenhá-lo.
+ three | Three times round and four times through: eight crossings, and no way to see them all from one side. ~ Três vezes em volta e quatro pelo buraco: oito cruzamentos, e nenhum lado de onde dê para ver todos.
+ weave | Seven and eight. At this point it is less a knot and more a piece of basketwork. ~ Sete e oito. A essa altura é menos um nó e mais uma peça de cestaria.
+ loose | Only once round the ring, and five times through the hole. It looks tangled, but one good pull and it is a plain loop. ~ Só uma vez em volta do aro, e cinco pelo buraco. Parece embolado, mas com um bom puxão vira um laço simples.

@one_side: knot tesseract
> mobius | A strip with half a twist in it. Watch the amber fellow walk once round: he comes back to where he started, upside down. ~ Uma faixa com meia torção. Veja o âmbar dar uma volta andando: ele chega aonde começou, de cabeça para baixo.
> plain | Without the twist it is an ordinary belt. Two sides, two edges, and our walker stays respectable. ~ Sem a torção é um cinto comum. Dois lados, duas bordas, e o nosso caminhante continua respeitável.
# The trick sits in one place only: the strip turns by half the angle that you walk. ~ O truque está num lugar só: a faixa gira metade do ângulo que você anda.
> klein | Close up the edge too and you get Klein's bottle. No inside, no outside, and frankly useless for wine. ~ Feche também a borda e você tem a garrafa de Klein. Sem dentro, sem fora, e francamente inútil para vinho.
= The width leans over by half the angle, n times. ~ A largura se inclina metade do ângulo, n vezes.
= That lean lifts one side of the strip while the other goes down. ~ Essa inclinação levanta um lado da faixa enquanto o outro desce.
= Corners minus edges plus faces: for all three of them it comes out as zero. ~ Vértices menos arestas mais faces: para as três dá zero.
+ three | Three half twists. Still only one side, but now its single edge is tied in a trefoil knot. ~ Três meias torções. Ainda um lado só, mas agora a única borda está amarrada num nó de trevo.
+ eight | The same bottle, made by sweeping a figure eight round a circle with half a twist. Less like a bottle, easier to follow. ~ A mesma garrafa, feita levando um oito em volta de um círculo com meia torção. Menos parecida com garrafa, mais fácil de acompanhar.

@tank: ripple string
> pair | Two dippers tapping in step. In some directions the rings help each other, in others they cancel, and there the water simply lies flat. ~ Duas hastes batendo no mesmo passo. Em algumas direções os anéis se ajudam, em outras se cancelam, e ali a água simplesmente fica parada.
> against | Now they work against each other. The middle, where it was wildest a moment ago, goes quiet. ~ Agora elas trabalham uma contra a outra. O meio, que há pouco era o lugar mais agitado, se acalma.
# It is only addition. Every point of the water adds up two sine waves, and does so rather quickly. ~ É só soma. Cada ponto da água soma duas ondas de seno, e faz isso bem depressa.
> long | With long waves there is no room between the dippers for a quiet line, and the two of them behave like one. ~ Com ondas longas não cabe uma linha calma entre as hastes, e as duas se comportam como uma só.
= The height is the sum of both waves, each fading on its way. ~ A altura é a soma das duas ondas, cada uma enfraquecendo pelo caminho.
= Wavelength is speed divided by frequency. ~ O comprimento de onda é a velocidade dividida pela frequência.
= Flat water where one path is half a wave longer than the other. ~ Água parada onde um caminho é meia onda mais longo que o outro.
+ alone | One dipper by itself: plain rings, getting lower as they get wider. ~ Uma haste sozinha: anéis simples, mais baixos quanto mais largos.
+ fine | Short waves and dippers far apart. Count the quiet lines, there are plenty now. ~ Ondas curtas e hastes afastadas. Conte as linhas calmas, agora há várias.

@well: gravity spacetime
> rosette | Something small rolls past something heavy, and the dent keeps it. The path never quite closes, so it draws a flower instead. ~ Uma coisa pequena passa rolando por uma pesada, e o buraco a segura. O caminho nunca fecha direito, então ele desenha uma flor.
> round | At exactly the right speed it is a circle. A little slower and it dips, a little faster and it swings out. ~ Na velocidade exata é um círculo. Um pouco mais devagar e ela mergulha, um pouco mais rápido e ela se afasta.
# Newton's pull, with the very middle softened so that nothing divides by zero. ~ A atração de Newton, com o centro suavizado para que nada seja dividido por zero.
> leave | And with about one and a half times that speed it climbs out and does not write home. ~ E com cerca de uma vez e meia essa velocidade ela sai e nem manda notícias.
= The pull fades with the square of the distance; epsilon softens the middle. ~ A atração enfraquece com o quadrado da distância; epsilon suaviza o centro.
= The depth of the sheet: the energy it takes to get away from here. ~ A profundidade do lençol: a energia necessária para sair daqui.
= Leaving takes the square root of two times the speed of the circle. ~ Para sair é preciso raiz de dois vezes a velocidade do círculo.
+ dive | Launched too slowly it falls almost straight in, whips round the middle, and comes all the way back up. ~ Lançada devagar demais, ela cai quase direto, contorna o centro num estalo e sobe tudo de volta.
+ spiral | With a little friction the circle shrinks. Notice that it gets faster as it loses energy, which feels like cheating. ~ Com um pouco de atrito o círculo encolhe. Repare que ela fica mais rápida enquanto perde energia, o que parece trapaça.
+ heavy | Twice the mass, twice the dent, and everything has to hurry. ~ O dobro da massa, o dobro do buraco, e tudo precisa correr.

@orbitals: string chladni
> ring | A sphere can ring like a bell, and this is one of the ways. Blue goes out while orange goes in. Chemists call this one d, and it comes with a belt. ~ Uma esfera pode vibrar como um sino, e este é um dos jeitos. O azul sai enquanto o laranja entra. Os químicos chamam este de d, e ele vem com cinto.
> p | One step simpler: two halves that take turns. Between them is a plane where nothing ever happens. ~ Um passo mais simples: duas metades que se alternam. Entre elas há um plano onde nunca acontece nada.
# Two numbers say it all: l counts the lines of silence, m says how many of them run through the poles. ~ Dois números dizem tudo: l conta as linhas de silêncio, m diz quantas delas passam pelos polos.
> bell | And here is the same family as a real ringing ball, rather exaggerated, I admit. ~ E aqui está a mesma família como uma bola vibrando de verdade, bastante exagerada, admito.
= One part for the way from pole to pole, one for the way round. ~ Uma parte para o caminho de polo a polo, outra para o caminho em volta.
= The rule of every pure tone on a sphere: bent back in proportion to itself. ~ A regra de todo tom puro numa esfera: curvado de volta na proporção de si mesmo.
= Planes and cones of silence always add up to l. ~ Planos e cones de silêncio sempre somam l.
+ s | The simplest: the same in every direction. A ball. I did promise shapes, and this is one. ~ A mais simples: igual em todas as direções. Uma bola. Eu prometi formas, e esta é uma.
+ clover | Four leaves in one plane. Two planes of silence cross at the axis. ~ Quatro folhas num plano. Dois planos de silêncio se cruzam no eixo.
+ f | Eight lobes, one towards each corner of a cube. ~ Oito lóbulos, um para cada canto de um cubo.

@lorentz: charges attractor
> coil | A charge flies into a magnetic field and gets turned, and turned again. It never gets faster. It just cannot go straight any more. ~ Uma carga entra num campo magnético e é desviada, e desviada de novo. Ela nunca fica mais rápida. Só não consegue mais ir reto.
> circle | At a right angle to the field the coil closes into a circle. ~ Em ângulo reto com o campo, a mola se fecha num círculo.
# The force is always sideways to the motion, so it does no work. A very diligent idler. ~ A força é sempre de lado em relação ao movimento, então não realiza trabalho. Um preguiçoso muito dedicado.
> drift | Add an electric field across it and the circle starts to wander off sideways, which is not at all where the field is pulling. ~ Some um campo elétrico atravessado e o círculo começa a passear de lado, que não é nem de longe para onde o campo puxa.
= Two pushes: one along the electric field, one sideways to the velocity. ~ Dois empurrões: um ao longo do campo elétrico, outro de lado em relação à velocidade.
= Heavier or faster means a wider circle, a stronger field a tighter one. ~ Mais pesada ou mais rápida, círculo maior; campo mais forte, círculo mais fechado.
= The time of one turn does not depend on the speed at all. ~ O tempo de uma volta não depende em nada da velocidade.
+ stretch | The electric field now points along the magnetic one. The turns stay just as wide, but each one is longer than the last. ~ O campo elétrico agora aponta ao longo do magnético. As voltas continuam com a mesma largura, mas cada uma é mais comprida que a anterior.
+ electron | Lighter, and with the opposite sign: tight little turns, and the other way round. ~ Mais leve e com o sinal oposto: voltinhas apertadas, e para o outro lado.

@tesseract: one_side linear_map
> inside | This is a cube with one direction more than we have room for. What you see is only its shadow, and the shadow turns inside out although the thing itself merely rotates. ~ Isto é um cubo com uma direção a mais do que cabe aqui. O que você vê é só a sombra dele, e a sombra vira do avesso embora ele só esteja girando.
> far | From far away the two cubes come out equally large. The difference was only perspective. ~ De longe, os dois cubos saem do mesmo tamanho. A diferença era só perspectiva.
# Turning mixes two directions; perspective divides by the distance. The same as in any video game, with one letter more. ~ Girar mistura duas direções; a perspectiva divide pela distância. Igual a qualquer videogame, com uma letra a mais.
> twenty | And this one has twenty-four cells and no relative in our world. Four dimensions have it to themselves. ~ E este tem vinte e quatro células e nenhum parente no nosso mundo. Quatro dimensões o têm só para si.
= A turn in the plane of x and w. ~ Um giro no plano de x e w.
= Whatever is nearer in the fourth direction comes out larger. ~ O que está mais perto na quarta direção sai maior.
= Corners minus edges plus faces minus cells: always zero. ~ Vértices menos arestas mais faces menos células: sempre zero.
+ one | One single turn, of x with w. Pick a corner and follow it all the way through the middle and out again. ~ Um giro só, de x com w. Escolha um vértice e siga ele passando pelo meio e saindo de novo.
+ simplex | Five corners, each one joined to all the others. It is what the triangle becomes when it grows up twice. ~ Cinco vértices, cada um ligado a todos os outros. É no que o triângulo se transforma depois de crescer duas vezes.
+ cross | Sixteen cells round eight corners: the cousin of the octahedron. ~ Dezesseis células em volta de oito vértices: o primo do octaedro.

@curl: fluid vector_field
> aurora | Nine hundred specks following a current that nobody blows. It swirls everywhere and piles up nowhere. ~ Novecentos grãos seguindo uma corrente que ninguém sopra. Ela gira por toda parte e não se acumula em lugar nenhum.
> smoke | Make the swirls wider and it turns lazy, like smoke in a room where nobody is in a hurry. ~ Deixe os redemoinhos mais largos e ela fica preguiçosa, como fumaça num quarto onde ninguém tem pressa.
# The trick is the curl: use only how a field turns, and it cannot gather anywhere even if it wanted to. ~ O truque é o rotacional: use só como o campo gira, e ele não consegue se acumular nem que queira.
> fire | Finer, faster, warmer. Same formula, very different evening. ~ Mais fino, mais rápido, mais quente. A mesma fórmula, uma noite bem diferente.
= The velocity is the curl of a smooth field. ~ A velocidade é o rotacional de um campo suave.
= Its divergence is zero: what flows in flows out. ~ A divergência é zero: o que entra, sai.
= The smooth field is a handful of waves, added up. ~ O campo suave é um punhado de ondas somadas.
+ candy | Fourteen hundred of them. It is getting crowded, and still nobody bumps into anybody. ~ Mil e quatrocentos deles. Está ficando lotado, e ainda assim ninguém esbarra em ninguém.

@cloth: string sandbox
> curtain | A thousand points on threads, a rail and a bit of wind. Nobody drew these folds; the threads worked them out between them. ~ Mil pontos presos por fios, um varão e um pouco de vento. Ninguém desenhou estas dobras; os fios se entenderam entre si.
> drape | Let go of it above a ball and it does what tablecloths do. ~ Solte por cima de uma bola e ele faz o que as toalhas de mesa fazem.
# Move every point a little, then put every thread back to its proper length. Then do it again, a few thousand times a second. ~ Mova cada ponto um pouco, depois devolva cada fio ao comprimento certo. E faça isso de novo, alguns milhares de vezes por segundo.
> flag | On a pole in a strong wind. The flapping comes free of charge. ~ Num mastro com vento forte. O tremular vem de graça.
= The next place comes from the last two, so the speed never has to be written down. ~ O próximo lugar vem dos dois últimos, então a velocidade nem precisa ser anotada.
= Every thread wants to keep its length. ~ Todo fio quer manter o seu comprimento.
= The wind pushes only as far as a patch faces it. ~ O vento só empurra na medida em que o pedaço está de frente para ele.
+ hammock | Held by its four corners it sags into a hammock. All it lacks is a good book. ~ Preso pelas quatro pontas, ele cede e vira uma rede. Só falta um bom livro.
+ moon | The same cloth on the Moon. The folds take their time, and there would be no wind there, but never mind. ~ O mesmo tecido na Lua. As dobras não têm pressa, e lá não haveria vento, mas deixa para lá.

@terrain: fractal patterns
> one | One layer of smooth noise. Pleasant, but no one would buy a postcard of it. ~ Uma camada de ruído suave. Agradável, mas ninguém compraria um cartão-postal.
> islands | Now six layers, each finer and lower than the last, and suddenly there are islands with proper coasts. ~ Agora seis camadas, cada uma mais fina e mais baixa que a anterior, e de repente há ilhas com litoral de verdade.
# It is a sum. The first layer makes the mountains, the last one the pebbles. ~ É uma soma. A primeira camada faz as montanhas, a última as pedrinhas.
> alps | Fold the noise at zero and every fold becomes a ridge. That is a whole mountain range for the price of one minus sign. ~ Dobre o ruído no zero e cada dobra vira uma crista. É uma cordilheira inteira pelo preço de um sinal de menos.
= Each layer is twice as fine and g times as high as the one before. ~ Cada camada é duas vezes mais fina e tem g vezes a altura da anterior.
= Fold it at zero, turn it over, and you have a crest. ~ Dobre no zero, vire ao contrário e você tem uma crista.
+ dunes | Three soft layers and no water: dunes, or a very large duvet. ~ Três camadas suaves e nenhuma água: dunas, ou um edredom muito grande.
+ coast | Eight rough layers. The coast is so torn that its length depends on how closely you look. ~ Oito camadas ásperas. O litoral é tão rasgado que o comprimento dele depende de quão perto você olha.

@life3d: life boids
> life | Every cell counts its twenty-six neighbours. Too few or too many and it is gone; exactly five and an empty place wakes up. ~ Cada célula conta as suas vinte e seis vizinhas. Poucas ou muitas demais e ela some; exatamente cinco e um lugar vazio desperta.
> clouds | Another rule, and the noise clots into clouds. Nothing in the rule mentions clouds. ~ Outra regra, e o ruído coalha em nuvens. Nada na regra fala de nuvens.
# Two conditions, that is all. Everything you see is counting. ~ Duas condições, só isso. Tudo o que você vê é contagem.
> crystal | And from one single cell this rule grows a crystal, always the same one, down to the last corner. ~ E, a partir de uma única célula, esta regra faz crescer um cristal, sempre o mesmo, até o último canto.
= A living cell stays with a middling number of neighbours. ~ Uma célula viva continua com um número médio de vizinhas.
= An empty place comes alive only with the right number. ~ Um lugar vazio só ganha vida com o número certo.
+ sparse | A stricter rule. Most of it dies, and what is left has good reasons to be there. ~ Uma regra mais severa. Quase tudo morre, e o que sobra tem bons motivos para estar ali.

@tree: fractal terrain
> oak | One rule: every twig grows three smaller ones. Used seven times, it has well over a thousand branches and nobody planned any of them. ~ Uma regra: cada galho faz nascer três menores. Usada sete vezes, dá bem mais de mil galhos, e ninguém planejou nenhum.
> steps=3 | Used only three times you can still see the trick. The same fork, again and again. ~ Usada só três vezes, ainda dá para ver o truque. A mesma forquilha, de novo e de novo.
# Written down it is a rule for replacing one letter. A biologist came up with it, for real plants. ~ No papel é uma regra para trocar uma letra. Foi um biólogo que a inventou, para plantas de verdade.
> pine | Change the rule, let one shoot go on straight, and you get a conifer. ~ Mude a regra, deixe um broto seguir reto, e você tem um pinheiro.
= Every F becomes an F with three more on it, each turned. ~ Todo F vira um F com mais três em cima, cada um girado.
= Three times as many each round. That adds up quickly. ~ Três vezes mais a cada rodada. Isso cresce depressa.
+ bare | The same tree in winter. Without the leaves you can read the rule. ~ A mesma árvore no inverno. Sem as folhas dá para ler a regra.
+ perfect | Without any chance in it the tree is flawless, and looks like it was ordered from a catalogue. ~ Sem nenhum acaso a árvore é impecável, e parece encomendada de um catálogo.
+ bush | Four twigs at every fork, and it becomes a bush. Do not ask me to trim it. ~ Quatro galhos em cada forquilha, e vira um arbusto. Não me peça para podar.
+ fern | All in one plane, with two fronds at every step: a fern. ~ Tudo num plano só, com duas folhas a cada passo: uma samambaia.

@flock3d: boids life3d
> flock | Every bird watches only the few nearest to it. Do not bump, fly as they fly, do not get lost. Nobody is in charge. ~ Cada ave só observa as poucas mais próximas. Não esbarre, voe como elas voam, não se perca. Ninguém está no comando.
> swarm | Take away the second rule, and the flock is a cloud of gnats. ~ Tire a segunda regra, e o bando vira uma nuvem de mosquitos.
# One line with three terms, one for each rule. The sliders are the three weights. ~ Uma linha com três termos, um para cada regra. Os controles são os três pesos.
> hawk | And now a hawk flies through the middle. The hole closes behind it, and no one has given an order. ~ E agora um gavião atravessa o meio. O buraco se fecha atrás dele, e ninguém deu ordem nenhuma.
= Away from those too close, along with the others, back to the middle. ~ Para longe de quem está perto demais, junto com as outras, de volta ao meio.
= How far all of them fly the same way: zero for a muddle, one for a formation. ~ Quanto todas voam para o mesmo lado: zero para uma bagunça, um para uma formação.
+ river | Matching the neighbours counts for most of it now. They pour through the box like a river. ~ Imitar as vizinhas agora é o que mais conta. Elas escorrem pela caixa como um rio.
+ alone | Every bird for itself. This is what no rules at all looks like. ~ Cada uma por si. É assim que fica sem regra nenhuma.

@gyroscope: well double_pendulum
> nod | A spinning wheel, held at one end. By rights it should drop. Instead it walks round, nodding politely as it goes. ~ Uma roda girando, presa por uma ponta. Por direito ela deveria cair. Em vez disso ela dá a volta, acenando educadamente pelo caminho.
> steady | Set it off with just the right push and the nodding disappears. ~ Solte com o empurrão exato e o aceno some.
# Gravity pulls down and the axle goes sideways. The faster the wheel spins, the slower it walks. ~ A gravidade puxa para baixo e o eixo vai para o lado. Quanto mais rápido a roda gira, mais devagar ela anda.
> slow | Spin it too slowly, and the nod turns into a plunge. It still recovers, just without dignity. ~ Gire devagar demais, e o aceno vira um mergulho. Ela ainda se recupera, só que sem elegância.
= A twist changes the direction of the spin, not only its amount. ~ Um torque muda a direção do giro, não só a quantidade.
= The walk is weight divided by spin. ~ A caminhada é o peso dividido pelo giro.
= The full equation of the leaning, with the nodding in it. ~ A equação completa da inclinação, com o aceno incluído.
+ loops | Pushed backwards at the start, the tip draws loops. The wheel is making up for lost ground. ~ Empurrada para trás no início, a ponta desenha laços. A roda está recuperando o terreno perdido.
+ fast | At sixty radians a second the nod is too small to see and the walk is very slow. That is how a good toy top behaves. ~ A sessenta radianos por segundo o aceno é pequeno demais para ver e a caminhada é bem lenta. É assim que se comporta um bom pião.
+ float | No gravity, no walk. The axle simply stays where it points, which is rather useful if you happen to be a satellite. ~ Sem gravidade, sem caminhada. O eixo simplesmente fica para onde aponta, o que é bem útil se por acaso você for um satélite.
"""
