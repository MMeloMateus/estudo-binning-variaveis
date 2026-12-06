# Algoritmos: Força bruta e Ajuste de faixas

Dois algoritmos criados aqui para achar um binning que **não cruza entre safras** e que, entre os estáveis, separa o melhor possível. O `SBOptimalBinning` é da biblioteca OptBinning e só aparece aqui como comparação.

## Definições comuns ([`scripts/metricas.py`](scripts/metricas.py))

Uma variável `x`, um alvo binário `y` (evento = 1) e uma safra `t` por linha. Um binning é uma lista ordenada de cortes `c1 < c2 < … < ck`, o que gera `k+1` bins.

**Tabela de contagens.** `n[t, b]` é o número de linhas e `bad[t, b]` o número de eventos da safra `t` no bin `b`. A taxa de evento é `r[t, b] = bad[t, b] / n[t, b]`.

**Cruzamento** (`crossings`):
1. Ordena os bins pela taxa de evento **agregada** (todas as safras juntas): `b(1), b(2), …, b(k+1)`.
2. Em cada safra `t`, para cada par vizinho nessa ordem, conta um cruzamento se `r[t, b(i+1)] - r[t, b(i)] <= min_gap`, ou seja, se a ordem inverte ou a distância fica abaixo do mínimo.
3. Ignora o par se alguma das duas células tiver menos de `min_n` linhas (padrão 30), porque com pouca amostra a taxa é ruído.

A ordem vem dos dados e não de uma tendência imposta. Por isso a definição vale para relação monotônica e também para formatos em U.

**IV** (`iv`): o Information Value do binning na base agregada, com suavização de 0,5 para evitar `log(0)`.

**Restrições de tamanho** (`too_small`), sempre na base agregada:
- cada bin tem pelo menos `min_bin_pct` das linhas (padrão 5%);
- cada bin tem pelo menos `min_bads` eventos e `min_bads` não-eventos (padrão 20).

Não se exige tamanho mínimo por safra. Com variáveis sazonais, um bin pode quase sumir em certas safras; nesse caso a célula só sai da contagem de cruzamentos.

**Critério de escolha** (lexicográfico, o mesmo nos dois algoritmos):
1. menos bins violando as restrições de tamanho (só o Ajuste de faixas usa este nível; a força bruta descarta esses candidatos);
2. menos cruzamentos no treino;
3. maior IV agregado.

Ou seja, estabilidade vem antes de poder de separação, e o IV só desempata.

---

## Força bruta ([`scripts/forca_bruta.py`](scripts/forca_bruta.py))

**Ideia:** fixar uma grade de cortes candidatos e testar **todas** as combinações. O resultado é o ótimo exato dentro dessa grade.

```
candidatos ← quantis de x (n_prebins-1 cortes; padrão 20 pré-bins)
N[t, j], B[t, j] ← contagens por safra × pré-bin
CN, CB ← somas acumuladas de N e B ao longo dos pré-bins
para k = 1 … max_bins-1:
    para cada combinação de k cortes entre os candidatos:
        n, bad ← CN[:, fim] - CN[:, início]   (uma subtração por bin)
        se too_small(n, bad): pular
        chave ← (cruzamentos(n, bad), -IV(n, bad))
        guardar se chave < melhor
devolver cortes do melhor, cruzamentos, IV
```

**O truque das somas acumuladas.** Juntar os pré-bins `i…j` num bin só equivale a calcular `CN[:, j] - CN[:, i-1]`. A base de dados é lida **uma vez**; depois disso, cada candidato custa `O(T × k)`, sem voltar a ela.

**Custo:** são `Σ C(P-1, k)` candidatos para `k = 1 … max_bins-1`, com `P` pré-bins. Com `P = 20` e `max_bins = 6`, dá cerca de 16 mil candidatos, menos de 2 s por variável. O custo cresce de forma combinatória: com `P = 50`, passa de 2 milhões.

**Parâmetros:**

| Parâmetro | Padrão | O que faz |
|---|---|---|
| `n_prebins` | 20 | Tamanho da grade. Maior = cortes mais finos, mas custo combinatório. |
| `max_bins` | 6 | Máximo de bins. |
| `min_bin_pct` | 0,05 | Fração mínima da base por bin (agregado). |
| `min_bads` | 20 | Mínimo de eventos e de não-eventos por bin (agregado). |
| `min_gap` | 0 | Distância mínima de taxa entre bins vizinhos em cada safra. Com 0,02, diferenças abaixo de 2pp contam como cruzamento. |

**Garantias e limites:**
- ✅ É ótimo **dentro da grade**: não existe combinação de candidatos com menos cruzamentos, ou com os mesmos cruzamentos e mais IV.
- ✅ É determinístico e não depende de rascunho.
- ❌ A grade por quantis é grosseira. O ótimo verdadeiro pode estar entre dois candidatos, e por isso a Força bruta perde um pouco de IV para o Ajuste de faixas em algumas variáveis.
- ❌ O custo explode com grades finas ou muitos bins.

---

## Ajuste de faixas ([`scripts/ajuste_de_faixas.py`](scripts/ajuste_de_faixas.py))

**Ideia:** imitar o ajuste manual. Parte de um rascunho de cortes, mesmo "furado" (com cruzamentos ou bins pequenos demais), e vai melhorando com pequenos movimentos até nenhum ajudar mais.

```
cortes ← rascunho (quintis, saída do OptBinning, do SB, um binning manual…)
nota ← (too_small, cruzamentos, -IV) de cortes
repetir até max_iter:
    vizinhos ← todos os movimentos possíveis a partir de cortes:
        • mover o corte i em -step ou +step (sem atravessar os cortes vizinhos)
        • remover o corte i (juntar dois bins), se sobrar pelo menos 1 corte
        • dividir o bin b inserindo um corte nos quartis 25/50/75 dos dados de b,
          se ainda couber (bins < max_bins)
    melhor_vizinho ← o de menor nota
    se melhor_vizinho não melhora a nota: parar
    cortes ← melhor_vizinho
se ainda houver bin pequeno demais: erro
devolver cortes, cruzamentos, IV
```

**Detalhes:**
- **`step`:** o padrão é 1/50 da faixa entre os percentis 5 e 95 da variável. Dá para passar em unidades da variável, por exemplo `step=100`.
- **Divisão de bin:** é o "adicionar um pré-bin dentro do bin". Os candidatos são os quartis **dos dados do próprio bin**, então a divisão se adapta à densidade local.
- **Melhor melhoria:** a cada passo, todos os vizinhos são avaliados e aplica-se o melhor.
- **Pode partir de um rascunho inválido.** Como "bins pequenos demais" é o primeiro nível do critério, a busca primeiro conserta o tamanho dos bins, depois os cruzamentos e por fim o IV.

**Custo:** cada passo avalia cerca de `3k + 3(k+1)` vizinhos, e cada avaliação recontabiliza a base (`O(N)`). No experimento, foram de 0,3 a 0,7 s por variável.

**Garantias e limites:**
- ✅ Não fica preso a uma grade: os cortes podem cair em qualquer valor, por isso costuma ter mais IV que a força bruta.
- ✅ Roda em qualquer formato de relação e qualquer rascunho.
- ❌ Para em **ótimo local**. O resultado depende do rascunho: no experimento, partir de quintis deu mais estabilidade, e partir do OptBinning deu mais IV.
- ❌ Um `step` fixo pode ser grande demais (pula o ótimo) ou pequeno demais (anda devagar). Veja o exemplo abaixo.

### Que tipo de algoritmo é

É uma **busca local gulosa**: um ***hill climbing*** ("subida de encosta") na variante de **melhor melhoria** (*steepest ascent*).

- **Guloso:** em cada rodada, aplica a melhor ação daquele momento, sem olhar à frente e sem voltar atrás.
- **Determinístico:** os mesmos dados e o mesmo rascunho dão sempre o mesmo resultado.
- **Não garante a melhor solução:** para no primeiro **ótimo local**, quando nenhuma ação isolada melhora a nota. Às vezes piorar um pouco agora abriria caminho para algo melhor depois, e o guloso nunca aceita isso. Por isso o resultado depende do rascunho.

A **Força bruta** é o oposto: uma **busca exaustiva**. Também é determinística, mas **garante o ótimo dentro da grade** de pré-bins, porque testa todas as combinações.

### Dá para chegar na melhor solução?

Dá, com outro algoritmo:
- **Relação monotônica:** um cruzamento só depende de dois bins vizinhos no eixo, e o IV é uma soma por bin. Então a nota se decompõe, e **programação dinâmica** acha o ótimo exato numa grade fina (100–200 pré-bins) em `O(P² × max_bins × T)`, sem testar todas as combinações.
- **Relação em U:** a ordem de risco depende do binning inteiro, e a nota não se decompõe. Os caminhos são otimização inteira (MIP), como o OptBinning faz por baixo, ou a força bruta numa grade mais grossa.
- **Cuidado:** a melhor solução **no treino** não é necessariamente a melhor **fora do tempo**. No experimento, a Força bruta (ótima na grade) foi menos estável fora do tempo que o Ajuste de faixas (guloso). O ótimo exato ajuda, mas não substitui a validação em safras OOT.

### Em uma frase

Começa nos quintis. A cada rodada, gera **todas** as variações possíveis das 3 ações (cada corte para cima e para baixo, cada corte removido, cada bin dividido em 3 pontos), dá uma nota a cada uma e aplica só a de melhor nota. Para quando nenhuma variação melhora a nota atual.

A **nota** compara, nesta ordem: 1) menos bins pequenos demais; 2) menos cruzamentos entre safras; 3) mais IV. Uma variação com menos cruzamentos sempre ganha, mesmo perdendo IV; o IV só desempata.

### O passo (`step`)

O passo é **calculado sozinho** para cada variável, a partir dos dados de treino:

```
step = (percentil 95 − percentil 5) / 50
```

Dá para fixar outro valor com `ajuste_de_faixas(..., step=100)`. O experimento usou o padrão em todas as variáveis.

### Exemplo passo a passo: vento acumulado (Beijing PM2.5)

É a variável do [gráfico de exemplo](resultados/grafico_exemplo.png). O percentil 5 é 0,89 e o 95 é 120,7, então o **passo = 2,4**.

| Rodada | Melhor ação | Cruzamentos no treino | IV | Cortes |
|---|---|---|---|---|
| início | rascunho por quintis | 5 | 0,38 | 1,79 · 3,58 · 9,84 · 31,29 |
| 1 | remover o corte 31,29 | 1 | 0,30 | 1,79 · 3,58 · 9,84 |
| 2 | remover o corte 9,84 | **0** | 0,23 | 1,79 · 3,58 |
| 3 | nenhuma ação melhora → para | | | |

Leitura:
- **Troca de IV por estabilidade:** cada rodada removeu um corte. O IV caiu de 0,38 para 0,23, mas os cruzamentos foram de 5 para 0, e a nota prioriza cruzamentos.
- **Mover corte nunca venceu:** a variável é muito assimétrica, e um passo de 2,4 é enorme perto dos cortes baixos. Mover 1,79 para baixo sai da faixa de valores; mover 3,58 para baixo atravessa o corte 1,79. Aqui o resultado saiu só de juntar bins.
- **Limite conhecido:** passo fixo em unidades da variável funciona mal com variáveis assimétricas. Medir o passo em quantis (por exemplo, mover o corte 1 ou 2 percentis) resolveria isso; está nas evoluções abaixo.

---

## Possíveis evoluções

### Para os dois
- **Tolerância estatística no cruzamento:** contar a inversão só quando for significativa, por exemplo com intervalo de Wilson das duas taxas ou teste z. Hoje, uma inversão de 0,1pp numa célula com 30 linhas conta igual a uma de 10pp.
- **Pesos por safra:** safras recentes pesando mais, ou peso proporcional ao volume.
- **Fronteira de Pareto em vez de critério lexicográfico:** devolver todas as soluções não dominadas (cruzamentos × IV) e deixar o analista escolher o ponto da troca. Hoje 1 cruzamento a menos sempre vence, mesmo custando metade do IV.
- **Outras métricas de estabilidade:** PSI da distribuição dos bins entre safras, ou desvio da taxa por bin ao longo do tempo, como penalidade.
- **Missing e valores especiais** como bins próprios, como faz o OptBinning.
- **Variáveis categóricas:** agrupar categorias em vez de cortar um eixo numérico. Para a Força bruta isso vira um problema de partição; para o Ajuste de faixas, de mover uma categoria entre grupos.
- **Validação cruzada temporal:** escolher os parâmetros (`min_gap`, `max_bins`) por janelas deslizantes de safras, e não com um único corte treino/OOT.

### Força bruta
- **Programação dinâmica:** quando a ordem de risco é a ordem do eixo (caso monotônico), os cruzamentos se somam por pares de bins vizinhos. Aí dá para resolver em `O(P² × max_bins × T)` em vez de combinatório, o que permite grades de 100+ pré-bins.
- **Poda (branch and bound):** montar as combinações corte a corte e abandonar um prefixo assim que ele já tiver mais cruzamentos que a melhor solução achada.
- **Pré-bins melhores:** cortes de árvore (CART) ou a união dos cortes ótimos de cada safra, em vez de quantis.
- **Formulação MIP:** escrever "zero cruzamento por safra, sem impor tendência" como restrição de um programa inteiro, no estilo do OptBinning. Seria um SB que funciona para relações em U.

### Ajuste de faixas
- **Multi-start:** rodar a partir de vários rascunhos (quintis, OptBinning, SB, aleatórios) e ficar com o melhor. É a evolução mais barata e a que mais ajuda.
- **Escapar de ótimos locais:** busca local iterada (perturbar e reotimizar) ou *simulated annealing*, que aceita pioras pequenas no início.
- **Passo adaptativo:** começar com passo grande e reduzir quando nada melhora (do grosso para o fino), ou medir o passo em quantis em vez de unidades.
- **Avaliação incremental:** um movimento só altera 1 ou 2 bins. Com somas acumuladas sobre uma grade fina, cada vizinho sairia por `O(T)`, sem recontar a base.
- **Primeira melhoria:** aplicar o primeiro vizinho que melhora, em vez de avaliar todos. É mais rápido em bases grandes.
- **Cortes "redondos":** depois de convergir, aproximar cada corte para um valor legível (100, 1.000, 0,5) se isso não piorar a nota.
- **Reparo de binning manual:** usar um binning feito à mão como rascunho, para só consertar os cruzamentos. Já funciona hoje; falta um exemplo documentado.
