# Formato

O que entra num pacote e o que o app recebe. Quem confere tudo isto é `scripts/store.py`, e o que não está descrito aqui é recusado.

## O pacote

Uma pasta em `packages/`, com o nome igual ao `id`:

```text
packages/snow-theme/
├── package.yaml
├── theme.json
├── README.md     (opcional)
└── LICENSE       (opcional; obrigatória se a licença dos arquivos pedir)
```

O arquivo de cada item (`theme.json`, `skin.json` ou `mascot.json`) pode ficar numa subpasta, com as imagens dele ao lado.

- Só entram arquivos que algum item usa, mais os da lista acima. Link e arquivo oculto são recusados.
- Os nomes têm letras sem acento, números, `.`, `_` e `-`.
- Até 200 arquivos e 20 MiB.

### `package.yaml`

```yaml
schema: agent-vision/package@1
id: snow-theme
version: 1.0.0
name: { pt: Neve, en: Snow }
summary:
  pt: Branco gelado e azul de geleira, com um escuro de noite polar
  en: "Icy white and glacier blue, with a polar night for dark mode"
author: pedroluizmossi
license: MIT
min_app: 0.41.0
items:
  - { type: theme, id: snow, path: theme.json }
```

Todos os campos são obrigatórios.

| Campo | Regra |
| --- | --- |
| `schema` | a versão deste formato |
| `id` | minúsculas, números e hífens, até 40. É único na loja inteira e não muda; termine com o tipo, como `-theme`, para não disputar o nome com outro pacote |
| `version` | três números (`1.0.0`) |
| `name`, `summary` | em português e em inglês, até 40 e 160 caracteres |
| `author` | um usuário do GitHub |
| `license` | `MIT`, `Apache-2.0`, `BSD-2-Clause`, `BSD-3-Clause`, `ISC`, `0BSD`, `CC0-1.0` ou `CC-BY-4.0` |
| `min_app` | a menor versão do agent-vision que entende o pacote |
| `items` | de 1 a 20 itens, cada um com `type` (`theme`, `skin`, `mascot`, `icon`, `plugin`, `connection`, `skill`, `preset` ou `workflow`), `id` e `path`, o caminho do arquivo dele (num plugin e numa skill, da pasta). Com mais de um item, cada um precisa também de `name`, em `pt` e `en` |

O YAML não aceita âncora, tag nem campo repetido, e todo valor é lido como texto.

**Um pacote tem uma classe só**, porque o app pergunta coisas diferentes de cada uma:

| Classe | Tipos | O que o app faz antes de instalar |
| --- | --- | --- |
| Aparência | `theme`, `skin`, `mascot`, `icon` | mostra o resultado, com **Experimentar** |
| O que instrui os agents | `skill`, `preset`, `workflow` | mostra o texto inteiro |
| Servidor MCP | `connection`, sozinho | mostra o comando ou o endereço e a chave que ele pede |
| Plugin | `plugin`, sozinho | mostra o que ele pede; a aprovação vem depois |

### Tema

O `theme.json` tem dez cores, cada uma com a do modo claro primeiro e a do escuro depois:

```json
{ "colors": { "background": ["oklch(0.968 0.009 240)", "oklch(0.205 0.022 250)"] } }
```

| Cor | Onde aparece |
| --- | --- |
| `background` | o fundo da página |
| `surface` | os blocos e cartões, um tom acima da página |
| `muted` | faixas, campos e itens em destaque leve |
| `foreground`, `muted-foreground` | o texto e o texto secundário |
| `primary`, `primary-foreground` | os botões principais e o texto deles |
| `border`, `input`, `ring` | as divisórias, a borda dos campos e o foco do teclado |

A cor é sempre `oklch(L C H)`, com até quatro casas (duas no matiz) e sem transparência. É o formato do app, e só aceitar números impede que
uma cor vire outra regra de CSS.

A partir do `min_app` `0.48.0`, o tema pode trazer mais três partes, todas opcionais:

| Parte | O que tem |
| --- | --- |
| `code` | as cores do código: `comment`, `keyword`, `string`, `constant`, `function` (e tipos), `variable` e `tag` |
| `terminal` | as 16 do terminal: `black`, `red`, `green`, `yellow`, `blue`, `magenta`, `cyan`, `white` e as mesmas com `bright-` |
| `style` | o estilo que o tema sugere, como `{ "radius": "none", "code-font": "jetbrains-mono" }`. O app oferece, e a pessoa decide |

`code` e `terminal` vêm inteiros, com a cor do claro e a do escuro. Sem eles, o código e o terminal ficam com as cores do app. O `style` aceita só estas opções:

| Opção | Valores |
| --- | --- |
| `shape` | `flat`, `relief`, `pixel` |
| `radius` | `none`, `sm`, `md` |
| `density` | `comfortable`, `compact` |
| `panes` | `separated`, `joined` |
| `title-font`, `figure-font`, `ui-font`, `text-font`, `code-font` | as fontes do app: a lista está em `FONTS`, em `scripts/theme.py`. `text-font` aceita também `ui`, a mesma da interface |

O jeito mais fácil de fazer o arquivo é pelo app: **Criar tema**, em Configurações → Aparência, e depois **Exportar esta aparência**.

O contraste é conferido nos dois modos, sobre `background`, `surface` e `muted`:

| O quê | Mínimo |
| --- | --- |
| Textos, `primary` como texto e o texto do botão principal | 4,5:1 |
| Texto sobre os fundos tingidos com o destaque (5% e 10%) | 4,5:1 |
| Borda dos campos e foco | 3:1 |
| Cores de estado e de marca, que são do app | 3:1 |
| Cores do código, e os comentários | 4,5:1 e 3:1 |
| Cores do terminal, só sobre `background`. Não contam os brancos no claro nem os pretos no escuro | 3:1 |

As cores do app estão em `rules/app-colors.json`, copiadas do `app/src/index.css` do agent-vision. Se elas mudarem lá, atualize aqui.

### Visual do Mundo

O `skin.json` diz que imagens o Mundo usa e onde cada coisa pisa. O formato é o do app, explicado em
[Pacotes visuais](https://github.com/pedroluizmossi/agent-vision/blob/master/docs/contribuir/pacotes-visuais.md), com estas diferenças:

- Não tem `name`, que vem do `package.yaml`, nem `mascots`: aqui um mascote é um item à parte.
- `base` é `island` ou `pixel`, os visuais que vêm com o app. Sem ela, o visual precisa trazer todas as peças.
- As cores de `sea` e `trail` são `#rrggbb`, e `night` só aceita `brightness`, `saturate`, `contrast`, `sepia` e `hue-rotate`.

A conferência abre cada imagem e recusa a que não tem a medida do manifesto (`size`, vezes os quadros e a `density`), lugar fora do
desenho e terreno fora de ordem.

### Mascote

O `mascot.json` descreve uma imagem só, com os gestos em fila e os quadros de cada gesto juntos:

```json
{
  "art": "axolotl.png",
  "size": [66, 54], "foot": [26.4, 52.8],
  "frames": 4, "seconds": 1.2,
  "scale": 2.08, "density": 3,
  "moods": ["resting", "working", "thinking"]
}
```

| Campo | O que é |
| --- | --- |
| `size`, `foot` | a medida de um quadro e o ponto que encosta no chão, em pontos da arte. No campo da conversa, um ponto é um pixel; o corpo tem uns 38 de largura |
| `frames`, `seconds` | quantos quadros tem cada gesto e quanto dura uma volta |
| `scale` | quantas vezes ele cresce no Mundo |
| `density` | pontos do arquivo por ponto da arte |
| `moods` | os gestos, na ordem da imagem: `resting` (obrigatório), `working`, `thinking`, `writing`, `reading`, `command`, `asking`, `background`, `retry`, `done`, `failed` e `stalled`. No que faltar, o app usa `working` ou `resting` |

A imagem mede `size` × `density`, vezes os quadros e os gestos na largura. Para desenhar só o corpo e aproveitar os gestos do app, veja
`fontes/mascote.mjs`.

### Ícone do app

Uma imagem quadrada, sem JSON do lado: o `path` do item é ela. O app a mostra no cabeçalho, na janela e na bandeja do sistema. O ícone do menu
de aplicativos não muda, porque o sistema o lê dos arquivos instalados.

```yaml
items:
  - { type: icon, id: origami-owl, path: owl.svg, theme: origami, name: { pt: Coruja de origami, en: Origami owl } }
  - { type: theme, id: origami, path: theme.json, name: { pt: Origami, en: Origami } }
```

- SVG com `viewBox` quadrado, ou PNG de 128 a 1024 px de lado, até 256 KiB. Deixe o fundo transparente e confira o desenho em 16 px, no claro e no escuro.
- `theme` é opcional e aponta um tema do mesmo pacote. **Usar**, na loja, põe os dois; quem troca só o ícone nas Configurações recebe o tema como oferta.
- O `min_app` é pelo menos `0.45.1`.

### Imagens

Só PNG e SVG. O SVG é só desenho: sem script, estilo, animação, imagem embutida nem endereço de fora, e com `viewBox` a partir de `0 0`.

### Plugin

Um plugin vem sozinho no pacote. O item aponta para a pasta dele, e tudo o que está nela vai para a pasta de plugins do app:

```text
packages/todo-plugin/
├── package.yaml
├── README.md
└── plugin/
    ├── plugin.toml
    ├── main.ts
    └── ...
```

```yaml
items:
  - type: plugin
    id: todo
    path: plugin
    needs: { pt: Node.js 22.18 ou mais novo, en: Node.js 22.18 or newer }
```

O `id` é o do `plugin.toml`, e a `version` dos dois arquivos é a mesma. `needs` é opcional: diz, em até 80 caracteres, o que precisa estar
instalado no computador. O manifesto é o dos plugins do app, explicado em
[Plugins: manifesto e protocolo](https://github.com/pedroluizmossi/agent-vision/blob/master/docs/referencia/plugins.md).

O índice leva o que o plugin pede (`network`, `scopes`, `max_autonomy` e `command`) e o que ele acrescenta, tirados do `plugin.toml`. É isso que o
app mostra antes de instalar. Ao receber o pacote, ele confere que o manifesto pede o mesmo e recusa se não pedir.

- O comando começa por um interpretador de `/usr/bin`, como `/usr/bin/node`, ou é um programa do pacote, como `bin/search`. Nesse caso o pacote leva
  os dois sistemas, `bin/search` (Linux) e `bin/search.exe` (Windows), os dois de 64 bits (x86-64), e o `min_app` é pelo menos `0.45.0`.
- O código de um programa fica em `fontes/plugins/<id>/`, e o `fontes/plugins/compilar.sh <id>` grava os binários. A CI compila de novo e recusa se o binário não sair igual, byte a byte.
- `data/` é onde o plugin grava, e não vai no pacote.
- Uma permissão que `scripts/plugin.py` não conhece é recusada, porque o app não saberia mostrar.

**Instalar não liga.** A pessoa aprova o que ele pede, como em qualquer plugin. Numa versão nova que pede o mesmo, a aprovação continua valendo
no Linux. No Windows, onde não há sandbox, cada versão pede a confiança de novo.

O código fica em `packages/<id>-plugin/plugin/`, e os testes, em `fontes/plugins/<id>/`. A tela do Excalidraw (`ui/board.html`) é gerada: mude
`fontes/plugins/excalidraw/ui-src/` e rode lá `pnpm install --frozen-lockfile && pnpm build`. Os ícones do Explorador (`icons/material.json`) também são:
rode `python3 fontes/plugins/explorer/icones.py <pasta do material-icon-theme>`.

### Servidor MCP

Um `connection` vem sozinho no pacote. O `id` é o nome que a conexão recebe no app, e o `server.json` diz como falar com o servidor:

```json
{
  "transport": { "kind": "stdio", "command": ["npx", "-y", "@exemplo/servidor-mcp@1.2.3"] },
  "credential": {
    "var": "EXEMPLO_TOKEN",
    "target": { "to": "env", "var": "EXEMPLO_TOKEN" },
    "help": { "pt": "Onde conseguir a chave.", "en": "Where to get the key." }
  }
}
```

| Campo | Regra |
| --- | --- |
| `transport` | `{ "kind": "http", "url": "https://..." }` ou `stdio`, com `command` e, se preciso, `env`, sem segredo |
| `credential` | o nome da variável e para onde ela vai: `bearer`, `header` (com `name`) ou, num `stdio`, `env` (com `var`). `optional` diz que o servidor funciona sem. **O valor nunca vai no pacote** |
| `tools`, `read_tools` | só estas ferramentas, e as que só leem. Sem as listas, vale o que o servidor diz |

- O `command` é `npx -y <pacote>@<versão exata>` ou `uvx <pacote>==<versão exata>`. Com `latest`, o que roda mudaria sem a loja saber.
- `needs`, no item, diz o que precisa estar instalado no computador, como num plugin.

A conexão entra desligada. Numa versão nova que só muda a versão do pacote npm ou PyPI, ela continua como a pessoa deixou; se mudar o comando, o endereço
ou para onde vai a chave, volta desligada.

### Skill

O item aponta para a pasta da skill, que é o formato aberto: um `SKILL.md`, com `description` no cabeçalho, e os outros arquivos de texto ao lado. O `id` é
o nome dela.

### Preset

```yaml
description: { pt: Registra decisões de arquitetura, en: Records architecture decisions }
access: full
level: strong
skills: [write-adr]
instructions: |
  Você registra decisões de arquitetura deste projeto.
```

`access` é `read-only` ou `full`. `level` (`light`, `standard` ou `strong`) diz o modelo que o trabalho pede: a CLI e o modelo são os que a pessoa escolheu
para esse nível. `skills` cita os itens `skill` do mesmo pacote. `isolated: true` faz o trabalho numa cópia do projeto.

### Workflow

O arquivo `.yaml` de um [workflow](https://github.com/pedroluizmossi/agent-vision/blob/master/docs/guias/app/workflows.md), com estes limites:

- Só passos `agent`, `confirm` e `reduce`. Os outros rodariam um comando ou um pedido de rede sem um agent no meio.
- Cada passo diz o `level`, e não a CLI, e não cita preset nem skill: na máquina de quem instala, o mesmo nome pode ser outra coisa.

A CI também passa o arquivo pelo leitor do próprio app (`scripts/check_workflows.py`), que aponta a linha de um erro. Nenhum passo é executado: para ver o
resultado, [teste no app antes de publicar](publicacao.md#testar-no-app-antes-de-publicar).

### O texto para os agents

Caractere invisível (espaço de largura zero, controle de direção, letra escondida e o seletor de emoji) é recusado em skill, preset e workflow: ele
esconderia uma instrução de quem lê. Num emoji, use a forma sem o seletor, ou nenhum.

### Onde um plugin aparece

O app mostra na loja os lugares que o `plugin.toml` cita em `location`, além das telas: uma faixa na conversa, uma página nas Configurações.
Cada lugar nasceu numa versão do agent-vision, e um app mais antigo recusa o plugin inteiro. Por isso a conferência exige o `min_app` certo:

| Lugares | `min_app` |
| --- | --- |
| `palette`, `task`, `screen`, `dashboard`, `chat`, `message`, `project`, `file`, `session` | `0.41.0` |
| `task_details`, `composer_toolbar`, `composer_chip`, `chat_header`, `chat_banner`, `turn_footer`, `settings_section` | `0.42.0` |

Num plugin em TypeScript que use um lugar da segunda linha, copie também o `av-plugin-sdk.ts` do agent-vision 0.42.0 ou mais novo: o tipo `surface` só
conhece esses nomes a partir dele. O de Python não muda.

### O que pede um app mais novo

Um app mais antigo também recusa o plugin que usa algo que ele não conhece. A partir do `min_app` `0.45.1`: a capacidade `speech` e os campos
`[[secrets]]`, a chave que a pessoa preenche no cartão do plugin, e `[[http]]`, os sites que o daemon chama por ele.

## A vitrine

O que a loja conta de cada pacote fica em `vitrine/`, fora dele. Trocar um texto ou um print não pede versão nova, porque nada disto entra no arquivo
do pacote. Ela só informa: o que o pacote pede e faz, o app lê dos itens dele.

```text
vitrine/
├── home.yaml                os destaques e as coleções
└── git-plugin/              uma pasta por pacote, obrigatória
    ├── page.yaml
    ├── cover-light.webp     a capa, no modo claro e no escuro
    ├── cover-dark.webp
    ├── graph-light.webp     um print
    └── graph-dark.webp
```

### `page.yaml`

```yaml
about: { pt: "Para que serve, em até 600 caracteres.", en: "..." }
uses:
  - { pt: "O que dá para fazer com ele.", en: "..." }
example:
  ask: { pt: "Um pedido.", en: "..." }
  answer: { pt: "O que sai dele.", en: "..." }
cover: { kind: image, file: cover, alt: { pt: "O que a imagem mostra", en: "..." } }
shots:
  - { file: graph, alt: { pt: "O que o print mostra", en: "..." } }
changes:
  - { version: 1.0.0, date: 2026-12-31, notes: [{ pt: "O que mudou para quem usa.", en: "..." }] }
```

| Campo | Regra |
| --- | --- |
| `about` | para que serve, até 600 caracteres |
| `uses` | até 6 linhas de 160 caracteres |
| `example` | um pedido (200) e a resposta (600, com quebra de linha). Mostre um resultado que o pacote dá de verdade |
| `cover` | a capa. Sem ela, o app desenha um tema, um visual ou um mascote com as peças dele, e nos outros mostra o ícone e o nome |
| `shots` | até 4 prints |
| `changes` | o que mudou, da versão mais nova para a mais antiga. A primeira é a versão de agora, então **subir a versão pede uma linha nova aqui** |

Só `about` e `changes` são obrigatórios. Todo texto vem em `pt` e `en`, sem caractere invisível.

As imagens são WebP, de 900 a 2000 px de largura e até 200 KiB, sempre em par: `<file>-light.webp` e `<file>-dark.webp`, do mesmo tamanho. Tire os prints num
projeto de exemplo, sem dado de ninguém.

| `kind` da capa | Campos | Para |
| --- | --- | --- |
| `image` | `file`, `alt` | plugins, com um pedaço da tela que dê para ler num cartão |
| `text` | `before`, `title`, `text` (120) | um texto antes e depois |
| `document` | `title`, `note`, `heading`, `text` (160) | uma folha |
| `question` | `ask`, `tool`, `answer` (120) | servidores: a pergunta e a ferramenta que responde |
| `flow` | `steps`: até 4 colunas com até 3 passos, cada um com `name` (40) e, no que decide, `strong: true` | workflows |

Menos a `image`, o app desenha todas com as cores que a pessoa usa.

### `home.yaml`

`featured` são os três destaques do topo, e o primeiro aparece maior. `title` (60) e `text` (240) são opcionais. `collections` são os pacotes que funcionam bem
juntos: `id`, `name` (40), `summary` (120), `about` (400) e de 2 a 12 `packages`, cada um com o `why` (160), o motivo de estar ali.

Pacotes que são alternativas, como vários ícones ou mascotes, também cabem numa coleção: o app instala todos de uma vez, e a pessoa escolhe qual usar. Ele só
oferece **Experimentar** numa coleção em que dois pacotes não trazem o mesmo tipo.

Uma coleção é só uma lista: não tem versão nem se instala como pacote. O que muda a aparência não vai na mesma coleção que o resto, porque o app deixa
experimentar um e pede para ler o outro.

## O registro

`catalog.lock.json` guarda, de cada versão, o SHA-256 e o tamanho do arquivo publicado. Ele é gerado por `store.py lock` e só cresce: a CI
recusa mudar ou apagar uma linha. Para tirar um pacote da loja, apague a pasta e deixe a linha.

O `.tar.gz` sai igual em qualquer máquina: sem data nem dono, e com o gzip sem comprimir, porque o resultado da compressão muda com a
versão da biblioteca.

## O `index.json`

O que o app baixa. `store.py build` o monta só com o que está no repositório.

| Campo | O que é |
| --- | --- |
| `contract` | a versão deste formato. O app recusa um número maior que o que conhece |
| `sequence` | cresce a cada publicação. O app recusa um catálogo com número menor que o último que viu |
| `generated_at` | a hora do commit |
| `packages` | os dados de cada pacote, as versões (da mais nova para a mais antiga), com endereço, tamanho e SHA-256, e os itens. Um tema traz as cores, para a loja mostrar a prévia sem baixar nada. `page` é a página da [vitrine](#a-vitrine), com o SHA-256 e o tamanho de cada imagem, que fica em `media/<sha256>.webp` ao lado do índice |
| `revoked` | versões com problema |
| `collections`, `featured` | as coleções e os destaques da [vitrine](#a-vitrine) |

Quem lê o índice deve ignorar um campo ou um tipo de item que não conhece. Assim dá para acrescentar algo sem deixar versões antigas do app
sem loja. Uma mudança que não caiba nisso sobe o `contract`.

## Versões revogadas

`revoked.json` é a lista do que não deve mais ser usado:

```json
[{ "id": "snow-theme", "versions": "<1.1.0", "action": "disable", "reason": { "pt": "...", "en": "..." } }]
```

`versions` aceita `*`, `=1.0.0`, `<1.1.0` e `<=1.1.0`. Com `disable` o app desliga o pacote e mostra o motivo; com `warn`, só avisa. Nenhum dos
dois apaga dados.
