# 0006: Publicação na AWS Lambda

**Situação:** ambiente `demo` publicado em 27/12/2026, em `us-east-1`. A validação ainda não terminou.

## Decisões

- **Permissões só no `bootstrap`.** O papel usado pelo GitHub não cria nem amplia papéis. Uma mudança de permissão exige aplicar o `bootstrap` à mão.
- **Identidade do GitHub com números fixos.** O repositório usa o formato `repo:dono@id/repositório@id`, que não pode ser herdado por outro repositório com o mesmo nome.
- **Google sem chave fixa.** O Lambda troca a identidade da AWS por um acesso temporário, limitado ao papel `second-brain-demo-api`.
- **Sem execuções reservadas.** A conta tem limite de 10 execuções simultâneas, e a AWS não deixa reservar parte de um limite tão baixo.

## O que foi conferido na AWS

| Item | Resultado |
|---|---|
| Resposta do Muse Ember pelo acesso sem chave | funcionou |
| Texto chega aos poucos | sim, primeiro trecho em 1,5 s e resposta completa em 3,7 s (uma pergunta, diário vazio) |
| `POST /events` no endereço público | recusado com 405 |
| Guardar anotação na demonstração | recusado com 403 |
| Varredura e mensagem na fila | processadas, sem sobra na fila de falhas |
| Partida de uma instância nova | 3,5 a 4,4 s em 7 medições |
| Primeira partida após a publicação | **passou de 10 s**, e a AWS precisou recomeçar |
| Memória usada pela `api` | até 282 MB de 1.024 MB |

## Com as anotações do projeto

Em 28/12/2026, a publicação carregou as 36 anotações de `demo/projeto.md`. Cinco perguntas de visitante, uma vez cada:

| Pergunta | Resposta completa em |
|---|---|
| Por que Postgres? | 3,3 s |
| Quanto custa por mês manter o projeto? | 2,1 s |
| Quais tecnologias e linguagens o projeto usa? | 2,0 s |
| Como funciona a busca e por que ela não é híbrida? | 5,8 s |
| O projeto tem aplicativo para iPhone na App Store? (sem resposta no diário) | 3,7 s |

As quatro primeiras bateram com as anotações citadas, e a quinta foi recusada. O custo total foi de US$ 0,0024. O começo da resposta final não foi medido, porque o modelo escreve antes uma frase como "Vou buscar no seu diário", que a tela apaga. São poucas perguntas para concluir sobre o RNF02.

## O que falta

- Rastros no Grafana: 20 de 20 perguntas completas.
- Uma falha provocada volta à fila, e só ela.
- IP real com cabeçalhos falsos no endereço público. Até aqui, conferido só no emulador.
- Tempos do RNF01 ao RNF03 com mais perguntas.
