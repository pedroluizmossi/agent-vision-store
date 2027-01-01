# AGENTS.md

Catálogo de pacotes do [agent-vision](https://github.com/pedroluizmossi/agent-vision). O app baixa daqui um índice assinado e instala os
pacotes. O formato está em `docs/formato.md`; a publicação, em `docs/publicacao.md`.

**Vai criar ou mudar um plugin, ou a tela de um?** Leia antes a skill `plugin-da-loja` (`.agents/skills/plugin-da-loja/SKILL.md`): ela lista os componentes,
os blocos, os lugares e as permissões que já existem.

## Mapa

```text
packages/<id>/         um pacote por pasta: package.yaml e os arquivos dele
catalog.lock.json      o SHA-256 de cada versão; gerado, e só cresce
revoked.json           versões que o app deve desligar ou avisar
vitrine/<id>/          a página de cada pacote: textos, prints e o que mudou; `home.yaml` tem as coleções e os destaques
scripts/store.py       confere, registra e monta o catálogo
scripts/theme.py       as regras de um tema (formato das cores e contraste)
scripts/art.py         as regras de visual, mascote e ícone (imagens, medidas e lugares)
scripts/library.py     as regras de servidor MCP, skill, preset e workflow
scripts/check_workflows.py  confere os workflows com o leitor do app
scripts/showcase.py    as regras da vitrine
scripts/pr_labels.py   põe em cada PR as labels de tamanho, de área e de tipo (este sai do título); as faixas e as pastas ficam no topo dele
scripts/skill.py       avisa quando o agent-vision ganha uma peça que a skill dos plugins não cita
scripts/plugin.py      as regras de um plugin: o que o índice diz que ele pede sai do plugin.toml
fontes/                os geradores do Espaço e dos mascotes; a versão em pixel art dos seis que vinham no app (`*-pixel.png`) veio pronta de lá. Não edite as imagens deles à mão
fontes/plugins/<id>/   os testes de cada plugin, a fonte da tela do Excalidraw e o gerador dos ícones do Explorador; o código fica em packages/<id>-plugin/plugin/
fontes/plugins/dify/ponta-a-ponta.py  prova num daemon temporário que um workflow chama o Dify e o Dify dispara um workflow; leva um minuto e fica fora da CI
fontes/plugins/{git,search,environment,ports}/  o código em Rust do Git, do Pesquisar, do Ambiente e do Portas (os dois últimos só funcionam no Windows), cada um com a cópia do SDK em `sdk/`
fontes/plugins/compilar.sh  compila um deles e grava os binários no pacote; mudou o código? rode-o. Sem um Ubuntu, o job **Conferir os programas em Rust** do PR guarda os dele no artefato `programas`
fontes/plugins/telas/  os testes das telas do Explorador, do Git, do Pesquisar, do Ambiente e do Portas, com o app simulado
fontes/plugins/telas/kit.js  o kit de interface do app (`app/src/plugin-kit` do agent-vision), que o teste põe na tela de quem o pede; é gerado
.agents/skills/plugin-da-loja/  o que existe para construir um plugin; `.claude/skills` tem só um link para ela, porque o Claude Code não lê `.agents`
rules/app-colors.json  as cores de estado e de marca do app, usadas no contraste
```

## Regras

- **Nada de um pacote é executado**, nem na conferência. Ele é conteúdo de fora, lido como dado.
- **Versão registrada não muda.** Mudou qualquer arquivo de um pacote, suba a `version` e rode `python3 scripts/store.py lock`. Não edite o
  `catalog.lock.json` à mão.
- **O histórico da `main` não é reescrito.** O número do catálogo é a conta de commits, e o app recusa um que diminuiu.
- **Nenhum programa do repositório roda no job que vê a chave** (`publish`, em `.github/workflows/store.yml`).
- **Um plugin executa código na máquina de quem instala.** Permissão nova (`network`, `scopes`, `max_autonomy`) ou comando diferente faz o
  app pedir aprovação de novo: só peça mais quando precisar. A `version` do `plugin.toml` é a do pacote.
- **O que instrui um agent é lido por gente antes.** Escreva o texto inteiro para ser entendido na tela do app, sem caractere invisível nem pedido de baixar
  algo. Um preset ou workflow com `full` precisa de um motivo.
- **Servidor MCP só com versão exata**, conferida na documentação de quem o faz: o nome da variável da chave muda de uma versão para outra.
- **Tipo novo de aparência** é uma função em `TYPES` (`scripts/store.py`), com teste e uma seção em `docs/formato.md`. Um pacote de aparência nunca traz código.
- **Subiu a versão? Conte o que mudou** em `vitrine/<id>/page.yaml`, para quem usa. É o que a pessoa lê antes de atualizar.
- **A vitrine não promete o que o pacote não faz.** O texto e o exemplo saem do que ele faz hoje, e o print é da tela de verdade.
- **Mudou o `index.json`?** Só acrescente campos. Tirar ou mudar o sentido de um pede `contract` novo e uma versão do app que o entenda.
- Pacotes de fora ainda não são aceitos.

## Verificar

```sh
python3 -m unittest discover -s tests
fontes/plugins/compilar.sh git --check
fontes/plugins/compilar.sh search --check
fontes/plugins/compilar.sh environment --check
fontes/plugins/compilar.sh ports --check
python3 scripts/store.py check
python3 scripts/check_workflows.py "$(command -v av)"
node fontes/espaco.mjs --check
(cd fontes/plugins && npm ci --ignore-scripts && npx tsc && npm test)
```

## Convenções

- Comentários, testes, documentação e commits em **português**, no formato Conventional Commits. Nomes de pacote e resumo em português e inglês.
- Agents de IA assinam os commits com `Co-Authored-By`.
- Ao abrir ou atualizar um PR, preencha [o modelo](.github/pull_request_template.md) com o que foi feito e conferido, sem as instruções nem as seções vazias.
