# Ambiente

O que os agents enxergam no seu Windows: as ferramentas com a versão, as instaladas que eles ainda não veem, as que faltam e as configurações que atrapalham.

- **O que pede:** nada do agent-vision e nenhuma rede. No Windows não há sandbox, então ele roda com as suas permissões.
- **Só leitura:** mostra o comando que resolve, e quem o roda é você.
- **Para os agents:** `check_environment`, que só consulta.
- **Precisa de:** Windows de 64 bits. É um programa em Rust, e o código está em [fontes/plugins/environment](https://github.com/pedroluizmossi/agent-vision-store/tree/main/fontes/plugins/environment).
