# Painel de Suporte

[![Testes](https://github.com/mathshow10/painel-suporte/actions/workflows/testes.yml/badge.svg)](https://github.com/mathshow10/painel-suporte/actions/workflows/testes.yml)

Ferramenta para Windows que **acelera o atendimento de tickets de suporte** de um jogo online: você digita um atalho
em qualquer caixa de texto e a resposta pronta aparece, e uma IA ajuda a achar, melhorar e resumir respostas.

> **Esta é a edição de demonstração.** As 16 respostas e os 9 tickets de exemplo são **fictícios** (um jogo inventado,
> "Reino de Aurora"). Não há dados reais de jogadores, empresas ou sistemas neste repositório.

![Expansor de atalhos](docs/expansor.png)

## A ideia

Quem trabalha com suporte responde às mesmas dúvidas dezenas de vezes por dia: senha esquecida, pagamento pendente,
morte por lag, pedido de reembolso. O trabalho repetitivo é copiar a resposta certa, colar no ticket e ajustar.
Este projeto ataca três pontos:

1. **Achar a resposta rápido.** Uma biblioteca de respostas com busca e um *expansor global*: em qualquer programa
   (navegador, chat), digitar `;pag` abre uma lista, e Enter cola a resposta formatada e envia.
2. **Escolher a resposta certa quando você não lembra o atalho.** Você seleciona a mensagem do jogador, aperta
   `Ctrl+F11`, e o programa sugere as respostas mais adequadas, incluindo casos parecidos que já foram resolvidos.
3. **Escrever menos.** Para o que não tem resposta pronta, a IA melhora o seu rascunho (`Ctrl+F10`) ou resume o ticket (`Ctrl+F8`).

Tudo isso também está no **menu do botão direito do Chrome**, por uma extensão que acompanha o projeto.

![Sugestões com caso parecido](docs/sugestoes.png)

## O que ele faz

| Atalho | Função |
|---|---|
| `;atalho` em qualquer caixa de texto | Abre a lista de respostas; **Enter** cola e envia, **Tab** só cola |
| `Ctrl+F11` | Lê a mensagem do jogador selecionada e sugere a resposta certa (busca local primeiro; IA só se precisar) |
| `Ctrl+F10` | Melhora o texto selecionado com IA, seguindo o estilo das respostas do acervo; mostra uma prévia perto do cursor |
| `Ctrl+F8` | Resume o ticket em texto corrido e copia o resumo |
| `Ctrl+F7` | Monta o reporte de bug para o Discord da equipe (`Ticket` / `Jogador` + mensagem original) e copia; **Tab** troca para uma versão resumida pela IA |
| `Ctrl+F9` | Guarda o texto escrito no ticket como uma nova resposta pronta |
| Botão direito no Chrome | As mesmas funções pelo menu do navegador (extensão em `extensao_chrome/`) |
| Cartão na página do ticket | Sugestão que leva em conta a conversa inteira, botão de colar e resumo de conversa longa |
| Alertas do Windows | Avisam quando há mais de 20 tickets esperando ou mais de 10 denúncias pendentes |

Quando a mensagem do jogador fala em bug ("não funciona", "travou", "deu erro"), o `Ctrl+F11` sempre inclui a resposta
que pede print ou vídeo (`;pedirprint`) entre as opções.

Também tem: ícone na bandeja, painel de busca, lista de atalhos em HTML (com busca), contador de usos (as respostas
mais usadas aparecem primeiro) e relatório das buscas sem resultado, para saber que resposta está faltando.

![Janela principal, com a lista de respostas, a prévia e as opções do expansor](docs/painel.png)

### Casos reais parecidos

O programa pode consultar um arquivo de **tickets já respondidos** (aqui, `tickets_exemplo.json`, fictício) e buscar os
mais parecidos com a mensagem do jogador. Respostas bem avaliadas pelo jogador pesam mais. Isso acontece **localmente, sem
gastar IA**, e, quando o caso é muito parecido, ele aparece direto como sugestão. As respostas que você aprova e cola
também entram nesse acervo e sobem na lista nas próximas buscas.

![Resumo do ticket](docs/resumo.png)

### Menu do botão direito no Chrome

![Menu do botão direito no Chrome](docs/menu_chrome.png)

A pasta `extensao_chrome/` tem uma extensão que coloca as funções no menu do botão direito: **Sugerir resposta**,
**Melhorar meu texto com IA**, **Resumir o ticket**, **Reporte para Discord**, **Guardar como nova resposta** e
**Abrir o painel**. Cada opção faz exatamente o mesmo que o atalho de teclado correspondente.

A extensão também serve de **ponte** entre o programa e a página do ticket: em vez de simular `Ctrl+C`/`Ctrl+V`, o
programa pede à extensão para ler a seleção (ou a página) e para colar a resposta direto na caixa do ticket, com
negrito e parágrafos. Isso resolve um problema real: o anti-cheat do cliente do jogo, quando aberto, bloqueia teclas
simuladas no Windows inteiro, e a colagem automática parava de funcionar. Se a extensão não responder, o programa
volta sozinho ao teclado e deixa o texto copiado para um `Ctrl+V` manual.

### Cartão na página do ticket

![Cartão com a sugestão ao lado de um ticket inventado](docs/cartao.png)

Com um ticket aberto (ou pendente), a extensão mostra um cartão no canto de cima da página:

- **Sugestão:** se a busca local tem certeza, a resposta aparece na hora, sem gastar IA. Senão, **Gerar agora** pede à IA,
  que lê a conversa inteira e não repete o que a equipe já disse. **Outra versão** guarda a anterior, para comparar.
- **Colar** põe o texto na caixa de resposta, acima da assinatura. O cartão **nunca envia**: quem confere e envia é você.
- **Resumir** aparece em conversas com 5 mensagens ou mais.
- Dá para arrastar pela barra de cima (dois cliques nela voltam ao canto) e recolher. Sem o mouse em cima, ele fica
  transparente.

Notas internas da equipe **não entram na sugestão**, porque o texto vai para o jogador; no resumo, que só a equipe lê, elas
entram marcadas. A IA também pode preparar a sugestão sozinha quando você fica um tempo no ticket, mas isso vem
**desligado**. As opções ficam em `dados/config_painel.json`: `cartao_no_ticket`, `cartao_resumo_min_mensagens`,
`sugestao_automatica`, `sugestao_automatica_espera_s` e `sugestao_automatica_max_hora`.

### Alertas de fila

De 2 em 2 minutos a extensão pergunta ao sistema de tickets **só o total** de tickets esperando e de denúncias pendentes.
Passou do limite, aparece um aviso do Windows, uma vez só até o número baixar de novo; clicar nele abre a página. É preciso
ter uma aba do sistema aberta. Os limites ficam no começo de `alertas.js`.

### Instalar a extensão


1. Abra `chrome://extensions` e ligue o **Modo do desenvolvedor**.
2. Clique em **Carregar sem compactação** e escolha a pasta `extensao_chrome`.
3. Em `manifest.json`, troque `https://tickets.exemplo.com/*` (aparece duas vezes) pelo endereço do seu sistema de tickets:
   é o único site em que a extensão pode ler e colar.
4. Para o cartão e os alertas, ajuste também `sistema_tickets.js`. O endereço e o formato que estão lá são **inventados**: diga
   de onde vêm as mensagens e os totais no seu sistema. Sem isso, o menu do botão direito funciona e o cartão não aparece.

## Como rodar

Requisitos: **Windows 10/11** e **Python 3.9+** (com Tkinter, que já vem no instalador oficial).

```bash
python painel_suporte.py
```

Na primeira execução ele instala sozinho as dependências do `requirements.txt` (`keyboard`, `pystray`, `pillow`). Para abrir sem janela
preta, use `iniciar_painel.vbs`. Para ver mensagens de erro, use `iniciar_painel_diagnostico.bat`.

Outros modos: `--listar` (lista os atalhos), `--sem-expansor`, `--minimizado`, `--lista` (abre a lista de atalhos no
navegador), `--teclas` (diagnóstico do teclado).

### IA (opcional)

Os recursos de IA usam a API do **Google Gemini**, que tem camada gratuita. Crie uma chave em
[aistudio.google.com](https://aistudio.google.com) e coloque em `dados/config_painel.json` (criado na primeira execução):

```json
{ "gemini_api_key": "SUA_CHAVE_AQUI" }
```

Sem a chave, tudo continua funcionando, exceto `Ctrl+F10`, `Ctrl+F8`, **Gerar** e **Resumir** no cartão, o resumo do `Ctrl+F7` e a parte de IA do `Ctrl+F11`.
Antes de enviar um texto à IA, e-mails e números longos são trocados por marcadores e restaurados depois.

## Como usar com as suas respostas

- Edite a lista `RESPOSTAS_PADRAO` em [painel/respostas_padrao.py](painel/respostas_padrao.py), ou
- Escreva a resposta no ticket e aperte `Ctrl+F9`: ela é guardada em `dados/respostas_custom_painel.json`.
  A gravação é segura (nunca deixa o arquivo pela metade) e o painel guarda uma cópia por dia de `dados/` em
  `dados/backups/AAAA-MM-DD/` (últimos 14 dias). Se o arquivo estragar, o painel guarda o estragado ao lado
  (`.estragado-...`), volta a cópia boa mais nova e avisa; sem cópia boa, ele não grava por cima.

Cada resposta tem `atalho`, `palavras_chave`, `categoria`, `titulo` e `resposta`. Regras de formato seguidas pelas
respostas de exemplo: parágrafos separados por linha em branco, passos numerados só em procedimentos e `**negrito**`
em poucos trechos-chave. Ao colar, o texto vai também como **HTML** (`<p>`, `<strong>`), para o editor do ticket
preservar parágrafos e negrito.

## Como as partes conversam

```mermaid
flowchart LR
  T["Teclado<br/>(hook global)"] --> E[Expansor]
  C["Extensão<br/>do Chrome"] <-->|"HTTP em 127.0.0.1"| E
  E -->|fila| J["Janela<br/>(thread do Tkinter)"]
  J --> B["Busca local e<br/>casos parecidos"]
  J -->|"outra thread"| G["Gemini, sem<br/>dados pessoais"]
  G -->|fila| J
  J --> E
  E -->|cola| X["Caixa de texto<br/>do ticket"]
```

## Decisões técnicas

- **Hook global de teclado** (`keyboard`) com `suppress=True`: o callback precisa devolver `True`/`False` explícito, e as
  teclas que o próprio programa envia são ignoradas por uma flag. O programa também espera soltar Ctrl/Shift/Alt antes de
  enviar teclas, para não disparar atalhos do navegador sem querer.
- **Tkinter não é thread-safe:** o hook e as chamadas de IA rodam em threads e mandam mensagens por uma fila, que a thread
  da interface consome. Cada tipo de mensagem tem um tratador ([janela.py](painel/ui/janela.py)).
- **O teclado, a janela ativa e a área de transferência entram pelo construtor** do expansor
  ([expansor.py](painel/expansor.py)), e por isso os testes trocam os três por versões falsas.
- **Área de transferência via Win32 (`ctypes`)**, com texto simples e `HTML Format`, para colar com formatação.
- **Caixinhas sem foco** (`WS_EX_NOACTIVATE`): aparecem perto do cursor sem roubar o foco do ticket; no Windows 11 usam
  cantos arredondados, borda e sombra do DWM, e transparência configurável (`popup_opacidade`).
- **Busca de casos parecidos** por palavras raras (idf), com bônus para assuntos-chave, nota do jogador e uso anterior.
- **IA resiliente:** vários modelos em ordem de preferência, pausa automática de um modelo quando a cota gratuita acaba
  (429) ou quando ele está sobrecarregado (503), e nova tentativa.
- **Ponte local com a extensão:** o programa abre um servidor HTTP só em `127.0.0.1`, que exige um cabeçalho próprio e
  recusa qualquer `Origin` que não seja `chrome-extension://`, para nenhuma página da internet conseguir acioná-lo. Um
  documento *offscreen* da extensão fica em *long-poll* esperando pedidos (`ler` ou `colar`), e cada pedido leva um prazo:
  a página não age atrasada, para nunca colar duas vezes.
- **Colagem por evento `paste` sintético** (`DataTransfer` com texto e HTML): o editor do ticket (ProseMirror) trata o
  evento como uma colagem real e mantém negrito e linhas em branco. Antes de colar, a extensão confere que o `;atalho`
  digitado está mesmo antes do cursor.
- **O sistema de tickets fica num arquivo só** (`sistema_tickets.js`): o cartão, os alertas e o painel conhecem apenas um
  formato próprio. O nome do jogador nem é pedido, e e-mails e números longos são mascarados antes da IA.
- **Cartão em Shadow DOM fechado, só com texto puro:** nada que venha do ticket vira HTML, e o estilo da página não o afeta.
- **Nenhum erro fecha o programa em silêncio:** tudo é registrado em `dados/erro_painel.log`.

## Estrutura

```
painel_suporte.py            # entrada do programa
painel/
  expansor.py                # percebe o ;atalho e as teclas Ctrl+F7 a F11, e cola a resposta
  ponte_chrome.py            # servidor local que conversa com a extensão
  area_transferencia.py      # área de transferência do Windows, com texto e HTML
  respostas_padrao.py        # as respostas de exemplo
  acervo.py                  # as suas respostas: gravação segura, cópia diária e recuperação
  busca.py, casos.py         # busca nas respostas e nos tickets já respondidos
  sugestoes.py               # escolhe a resposta para a mensagem do jogador
  gemini.py, privacidade.py  # chamadas à IA e a troca de dados pessoais por marcadores
  cartao.py                  # cartão do ticket: lê a conversa e guarda a sugestão e o resumo
  ticket.py, wiki.py         # leitura do ticket, reporte de bug e consulta a wikis
  ui/                        # janela, editor, caixinhas perto do cursor e bandeja (Tkinter)
extensao_chrome/             # menu do botão direito, ponte com o ticket, cartão e alertas
tests/                       # testes automáticos
tickets_exemplo.json         # tickets fictícios (formato usado na busca de casos)
iniciar_painel.vbs           # abre sem a janela preta (há também .bat e um .bat de diagnóstico)
```

Pastas criadas ao usar (não vão para o repositório, estão no `.gitignore`): `dados/` (`config_painel.json`,
`usos_painel.json`, `respostas_custom_painel.json`, `casos_aprendidos_painel.json`, `erro_painel.log`, `backups/`) e
`relatorios/` (`buscas_sem_resultado.csv`, `lista_atalhos.html`).

## Testes

```bash
pip install -r requirements-dev.txt
python -m pytest
ruff check .
```

São 122 testes, e nenhum mexe no computador de quem roda: os arquivos vão para uma pasta temporária, a internet é
bloqueada, e o teclado e a área de transferência são falsos. Eles cobrem:

- o expansor inteiro, da tecla digitada até o texto colado;
- a janela de verdade, aberta em uma área de trabalho invisível do Windows;
- o servidor da extensão, com requisições HTTP, inclusive as que ele precisa recusar;
- o cartão do ticket: nota interna fora da sugestão, limite de uso da IA, mensagem nova que descarta a sugestão;
- cota esgotada, chave recusada e modelo fora do ar na IA;
- arquivo de respostas estragado e a volta da cópia boa.

O GitHub Actions roda tudo a cada envio: no Windows, com o Python 3.9 e com o mais novo, e no Linux, sem a janela.

## Estado do projeto

Projeto pessoal, em evolução. Desenvolvido e testado no **Windows 11**; no Windows 10 as caixinhas ficam com cantos
retos. Este repositório mostra o funcionamento com conteúdo fictício e **não inclui** nenhuma integração com sistemas
de tickets reais.

## Aviso

Este código é apenas de **demonstração** e **não contém dados reais**: as respostas e os tickets são fictícios.
Todos os direitos reservados a **Matheus Lencione**. Não é permitido copiar, modificar ou redistribuir sem autorização.
