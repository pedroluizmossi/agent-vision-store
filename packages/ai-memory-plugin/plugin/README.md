# ai-memory

Plugin oficial da loja para conectar os agents ao servidor MCP do [ai-memory](https://github.com/akitaonrails/ai-memory), com isolamento de projeto e lista fechada de ferramentas.

## Configuração

1. Instale o plugin em **Configurações → Plugins → Plugins oficiais** (ou `av plugin install-official ai-memory`).
2. Guarde o token do servidor do `ai-memory` no **Cofre** (por exemplo, `ai-memory-token`).
3. Em **Acessos e extensões → http**, libere a origem do servidor com a credencial do Cofre:

```json
[
  {
    "host": "http://127.0.0.1:49374",
    "auth": {
      "source": { "from": "vault", "name": "ai-memory-token" },
      "scheme": "bearer"
    }
  }
]
```

> Para um servidor remoto em HTTPS na porta padrão, informe apenas o domínio (ex.: `"memoria.empresa.com"`).

4. Ligue o plugin e use **Testar** para validar a conexão.
5. Não precisa informar o nome de cada projeto. Ele sai da mesma regra dos hooks do ai-memory, nesta ordem:
   - o `project` do `.ai-memory.toml` mais próximo;
   - o remoto do git, `upstream` e depois `origin`: `github.com/acme/api` vira `acme-api`, também numa subpasta ou numa worktree;
   - o nome da pasta, quando não há remoto.

## Quando o plugin recusa

Se não der para saber o nome com segurança, a ferramenta responde com o motivo e não consulta nada. Informe então `project` no projeto, em
**Acessos e extensões**, ou no `.ai-memory.toml`. Acontece quando:

- o nome da pasta já é, no servidor, de outro repositório, ou outra pasta do agent-vision já o usa;
- o mesmo caminho existe em dois servidores de git (`github.com/acme/api` e `gitlab.com/acme/api`);
- o projeto é uma subpasta de um repositório sem remoto;
- o `.ai-memory.toml` usa `identity`, `identity_style = "host_path"` ou, na pasta do usuário, rotas;
- o servidor não deixa o token conferir de quem é o nome de uma pasta sem remoto.

No Linux, o sandbox esconde a pasta do projeto: vale o remoto que o agent-vision informa, com `origin` primeiro. Num fork com `upstream`, com
`.ai-memory.toml` ou sem remoto, informe `project`.
