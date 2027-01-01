# Loja do agent-vision

O catálogo de pacotes do [agent-vision](https://github.com/pedroluizmossi/agent-vision), o app que orquestra agents de IA na sua
máquina. Cada pasta de `packages/` é um pacote que o app instala com um clique, sem esperar uma versão nova dele.

**Para usar, atualize o agent-vision para a [0.41.0](https://github.com/pedroluizmossi/agent-vision/releases/tag/v0.41.0) ou mais nova** e
abra a **Loja**, no cabeçalho do app. Por enquanto só entram pacotes nossos: vamos abrir para outras pessoas quando houver como revisar o
que chega e tirar do ar o que der problema.

![A loja no app: três destaques, as coleções e as novidades](docs/imagens/loja-descobrir.webp)

Cada pacote tem uma página, com prints, um exemplo e o que mudou em cada versão:

![A página do plugin Git, com o print da tela dele e o que ele pede ao lado](docs/imagens/loja-pagina.webp)

Uma **coleção** junta pacotes que funcionam bem juntos. Você lê tudo de uma vez e tira o que não quer:

![A coleção Kit de revisão, com o motivo de cada pacote e o botão para instalar os quatro](docs/imagens/loja-colecao.webp)

**Experimentar** mostra o pacote no app inteiro, sem instalar nada. Aqui, o Espaço em prévia, com o Axolote já instalado:

![O Mundo no visual Espaço, com um axolote em cada lua e a faixa que diz que nada foi instalado](docs/imagens/loja-mundo.webp)

Um plugin executa código, então a página dele mostra o que ele pede antes de baixar, e ele só liga depois que você aprova.

Uma skill, um preset ou um workflow é um texto que os agents vão seguir, então você lê tudo antes de instalar:

![A leitura antes de instalar o pacote de acessibilidade, com o texto da skill e o do preset](docs/imagens/loja-ler-antes.webp)

## O que já tem

![Os temas Pinheiros, Deserto e Neve no agent-vision, no modo claro em cima e no escuro embaixo](docs/imagens/temas.webp)

| Pacote | O que é |
| --- | --- |
| [Pinheiros](packages/pines-theme) | tema em verdes de mata fechada |
| [Deserto](packages/desert-theme) | tema em areia e barro queimado |
| [Neve](packages/snow-theme) | tema em branco gelado e azul de geleira |
| [Espaço](packages/space-skin) | visual do Mundo em luas flutuantes, com um foguete no lugar do farol |
| [Axolote](packages/axolotl-mascot) | mascote com os doze gestos do companheiro |
| [Gato preto](packages/black-cat-mascot) | mascote de olhos âmbar, com os doze gestos do companheiro |
| [Frajola](packages/tuxedo-cat-mascot) | mascote preto e branco gordinho, com os doze gestos do companheiro |
| [Robô](packages/robot-mascot) | mascote de tela no rosto, em desenho liso e em pixel art |
| [Gato](packages/cat-mascot) | mascote cinza listrado, em desenho liso e em pixel art |
| [Polvo](packages/octopus-mascot) | mascote roxo de gravata-borboleta, em desenho liso e em pixel art |
| [Raposa](packages/fox-mascot) | mascote laranja de cachecol, em desenho liso e em pixel art |
| [Tartaruga](packages/turtle-mascot) | mascote de faixa na testa, em desenho liso e em pixel art |
| [Abelha](packages/bee-mascot) | mascote de gravata-borboleta, em desenho liso e em pixel art |
| [Coruja com pena](packages/feather-icon) | ícone do app |
| [Coruja no quadrado](packages/geometric-tile-icon) | ícone do app |
| [Pena no quadrado](packages/feather-tile-icon) | ícone do app |
| [Coruja em pixel art](packages/pixel-owl-icon) | ícone do app |
| [Coruja de anime](packages/anime-owl-icon) | ícone do app |
| [Coruja de origami](packages/origami-icon) | ícone do app, com um tema verde-água que combina |
| [My TODO](packages/todo-plugin) | plugin com as suas pendências por prazo, prioridade e projeto |
| [Excalidraw](packages/excalidraw-plugin) | plugin de quadros para desenhar junto com os agents |
| [Explorador de arquivos](packages/explorer-plugin) | plugin com a árvore dos arquivos dos projetos |
| [Git](packages/git-plugin) | plugin com as mudanças do projeto e o grafo dos commits |
| [Pesquisar](packages/search-plugin) | plugin que pesquisa e substitui texto nos projetos |
| [Ambiente](packages/environment-plugin) | plugin que mostra quais ferramentas os agents acham no Windows e o que atrapalha; só para Windows |
| [Portas](packages/ports-plugin) | plugin que mostra quem ocupa cada porta e encerra o programa a seu pedido; só para Windows |
| [ai-memory](packages/ai-memory-plugin) | plugin que leva aos agents a memória do projeto, guardada num servidor do ai-memory |
| [Artificial Analysis](packages/artificial-analysis-plugin) | plugin com as notas e os preços dos modelos do Artificial Analysis |
| [Dify](packages/dify-plugin) | plugin que roda os apps do seu Dify e avisa os bots quando um deles termina |
| [Gemini Transcribe](packages/gemini-transcribe-plugin) | plugin que acrescenta o Gemini aos modelos do ditado; pede uma chave da API e manda a sua voz ao Google |
| [Kit do Dify](packages/dify-kit) | duas skills e um preset para instalar o Dify e criar fluxos nele |
| [Context7](packages/context7-mcp) | servidor MCP com a documentação atual das bibliotecas; funciona sem chave |
| [DeepWiki](packages/deepwiki-mcp) | servidor MCP que responde sobre repositórios públicos do GitHub |
| [Conventional Commits](packages/conventional-commits-skill) | skill para escrever mensagens de commit no padrão |
| [Decisões de arquitetura](packages/adr-kit) | uma skill e um preset para registrar por que o projeto é como é |
| [Quiet: notas para agents](packages/quiet-kit) | duas skills e um preset para ler, escrever e desenhar nas notas do Quiet |
| [Revisão de acessibilidade](packages/accessibility-kit) | uma skill e um revisor que só lê |
| [Caça a bugs com conferência](packages/bug-hunt-workflow) | workflow em que dois agents procuram bugs e um terceiro confere |
| [Notas da versão](packages/release-notes-workflow) | workflow que escreve as notas e espera o seu sim para gravar |

![O visual Espaço, com o Axolote em duas luas](docs/imagens/espaco.webp)

O Mundo é uma tela do app em que cada equipe de agents ganha um terreno, e o companheiro é o mascote que mostra o que o agent
está fazendo. Os servidores MCP, as skills, os presets e os workflows aparecem a partir do agent-vision 0.42.0, e as
páginas, as coleções e os destaques, a partir da 0.43.0. Os ícones do app e o Gemini Transcribe pedem a 0.45.1.

## Como funciona

1. Um pacote é uma pasta com um `package.yaml`, que diz o que ele é, e os arquivos dele. Um tema, por exemplo, são dez cores, cada uma
   com a versão clara e a escura. O que a loja conta dele (para que serve, os prints, o que mudou) fica à parte, em `vitrine/`.
2. A cada mudança, o GitHub Actions confere todos os pacotes: o formato, os arquivos que vieram junto e, num tema, se dá para ler o
   texto sobre cada fundo.
3. Na `main`, cada versão vira um arquivo nas [releases](https://github.com/pedroluizmossi/agent-vision-store/releases), e a lista de
   todos eles, o `index.json`, é assinada e publicada.
4. O app lê essa lista e só instala um arquivo que seja idêntico ao que está nela.

Uma versão publicada nunca muda. Para corrigir algo, sai uma versão nova.

## Fazer um tema

Você precisa do Python 3.12 ou mais novo.

```sh
python3 -m venv .venv && .venv/bin/pip install --require-hashes -r requirements.txt
```

1. Copie `packages/snow-theme` para `packages/<id>` e `vitrine/snow-theme` para `vitrine/<id>`. Mude o `package.yaml`, as cores do `theme.json` e o `page.yaml`. Para partir das cores que você já
   usa, vá em **Configurações → Aparência → Tema e cor**, no app, e clique em **Exportar estas cores**.
2. Rode `.venv/bin/python scripts/store.py check`. Se um texto ficar apagado, ele diz qual cor, em qual fundo e quanto falta.
3. Rode `.venv/bin/python scripts/store.py lock`, que registra a versão, e commite tudo junto.

Os campos estão em [docs/formato.md](docs/formato.md). Como o catálogo é assinado e publicado, em
[docs/publicacao.md](docs/publicacao.md).

## Licença

O código e os pacotes daqui são [MIT](LICENSE), menos quando o `package.yaml` disser outra.
