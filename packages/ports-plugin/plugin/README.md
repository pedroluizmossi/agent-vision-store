# Portas

As portas TCP em uso no seu Windows e o programa de cada uma, com um botão para encerrar.

- **O que pede:** nada do agent-vision e nenhuma rede. No Windows não há sandbox, então ele roda com as suas permissões.
- **Encerrar é só com você:** a tela pergunta antes. Programas do Windows e o próprio agent-vision não têm o botão.
- **Para os agents:** `list_ports`, que só consulta e não mostra a linha de comando dos programas.
- **Precisa de:** Windows de 64 bits. É um programa em Rust, e o código está em [fontes/plugins/ports](https://github.com/pedroluizmossi/agent-vision-store/tree/main/fontes/plugins/ports).
