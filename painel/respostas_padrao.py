"""Respostas de exemplo, de um jogo inventado ("Reino de Aurora"). Troque pelas do seu atendimento."""
from __future__ import annotations

RESPOSTAS_PADRAO: list[dict[str, object]] = [
    # Respostas FICTÍCIAS de exemplo (jogo inventado: "Reino de Aurora"). Troque pelas do seu atendimento.
    {
        "atalho": "pedirprint",
        "palavras_chave": ["pedirprint", "print", "captura de tela", "screenshot", "horario do problema"],
        "categoria": "Atendimento Geral",
        "frequencia": "Muito Alta",
        "titulo": "Pedir print e horário do problema",
        "resposta": (
            "Para conseguirmos analisar o que aconteceu, precisamos de mais algumas informações.\n"
            "\n"
            "Por favor, envie aqui no ticket um **print da tela inteira** mostrando o problema e o **horário aproximado** em que ele ocorreu.\n"
            "\n"
            "Se o problema se repetir, um vídeo curto também ajuda bastante."
        ),
    },
    {
        "atalho": "solicitarvideo",
        "palavras_chave": ["solicitarvideo", "gravar video", "enviar video", "google drive", "link do video"],
        "categoria": "Atendimento Geral",
        "frequencia": "Alta",
        "titulo": "Solicitar vídeo (passo a passo)",
        "resposta": (
            "Um vídeo curto mostrando o problema ajuda muito na nossa análise. Siga os passos abaixo:\n"
            "\n"
            "1. Grave o vídeo mostrando claramente o problema.\n"
            "2. Envie o arquivo para o seu **Google Drive**.\n"
            "3. Clique com o botão direito no arquivo e escolha \"Compartilhar\".\n"
            "4. Mude a permissão para **\"Qualquer pessoa com o link pode visualizar\"**.\n"
            "5. Copie o link e envie aqui no ticket."
        ),
    },
    {
        "atalho": "recuperarconta",
        "palavras_chave": ["recuperarconta", "recuperar conta", "esqueci a senha", "perdi a senha", "redefinir senha"],
        "categoria": "Conta & Segurança",
        "frequencia": "Muito Alta",
        "titulo": "Recuperar acesso à conta (senha esquecida)",
        "resposta": (
            "Entendemos a sua preocupação em ficar sem acesso à conta. Isso é bem comum e tem solução simples.\n"
            "\n"
            "Na tela de login do jogo, clique em **\"Esqueci minha senha\"** e informe o e-mail cadastrado. Você receberá um link para criar uma nova senha, válido por **30 minutos**.\n"
            "\n"
            "Se o e-mail não chegar, confira a caixa de spam. Caso ainda não encontre, nos informe aqui o e-mail usado no cadastro para que possamos verificar."
        ),
    },
    {
        "atalho": "trocaremail",
        "palavras_chave": ["trocaremail", "trocar email", "alterar email", "mudar email", "email antigo"],
        "categoria": "Conta & Segurança",
        "frequencia": "Alta",
        "titulo": "Troca de e-mail da conta",
        "resposta": (
            "Por segurança, a troca de e-mail só pode ser feita pelo **e-mail atual** cadastrado na conta.\n"
            "\n"
            "Acesse as configurações da conta, escolha **\"Alterar e-mail\"** e confirme o código enviado ao endereço antigo. Depois da confirmação, o novo e-mail passa a valer imediatamente.\n"
            "\n"
            "Se você não tem mais acesso ao e-mail antigo, nos avise aqui para indicarmos o procedimento de verificação."
        ),
    },
    {
        "atalho": "autenticador",
        "palavras_chave": ["autenticador", "2fa", "dois fatores", "codigo de verificacao", "perdi o celular"],
        "categoria": "Conta & Segurança",
        "frequencia": "Média",
        "titulo": "Perdi o autenticador (2FA)",
        "resposta": (
            "Sentimos pelo transtorno. Sem o aplicativo autenticador não é possível entrar, mas existem duas formas de resolver.\n"
            "\n"
            "A primeira é usar o **código de recuperação** que foi exibido quando o autenticador foi ativado. Na tela do código, escolha \"Usar código de recuperação\".\n"
            "\n"
            "Se você não guardou esse código, nos informe aqui o **e-mail da conta** e a **data aproximada de criação** para iniciarmos a verificação de titularidade."
        ),
    },
    {
        "atalho": "contahackeada",
        "palavras_chave": ["contahackeada", "hackeado", "invadiram", "roubaram", "acesso nao autorizado"],
        "categoria": "Conta & Segurança",
        "frequencia": "Alta",
        "titulo": "Conta invadida (orientações iniciais)",
        "resposta": (
            "Lamentamos muito pelo ocorrido e vamos te ajudar. O mais importante agora é proteger a conta.\n"
            "\n"
            "Siga estes passos:\n"
            "\n"
            "1. Troque a **senha** da conta e do e-mail cadastrado.\n"
            "2. Ative o **autenticador (2FA)** nas configurações.\n"
            "3. Nos informe aqui os itens ou valores que sumiram e o horário em que você percebeu.\n"
            "\n"
            "Com esses dados, a equipe de segurança consegue verificar o histórico de acessos da conta."
        ),
    },
    {
        "atalho": "lagmorte",
        "palavras_chave": ["lagmorte", "morri por lag", "morte por lag", "lag e morri", "travou e morri"],
        "categoria": "Conexão & Desempenho",
        "frequencia": "Muito Alta",
        "titulo": "Morte por lag (sem falha no servidor)",
        "resposta": (
            "Lamentamos pelo ocorrido e entendemos a sua frustração.\n"
            "\n"
            "Analisamos o horário informado e **não identificamos instabilidade nos nossos servidores** nesse período. Isso indica que a oscilação pode ter vindo da sua conexão ou da rota do seu provedor.\n"
            "\n"
            "Por esse motivo, neste caso não é possível reverter a morte. Se acontecer de novo, nos envie o horário exato e o resultado de um teste de rota para investigarmos melhor."
        ),
    },
    {
        "atalho": "quedageral",
        "palavras_chave": ["quedageral", "servidor caiu", "queda geral", "servidor fora do ar", "devolucao automatica"],
        "categoria": "Conexão & Desempenho",
        "frequencia": "Média",
        "titulo": "Queda geral do servidor (devolução automática)",
        "resposta": (
            "Houve uma instabilidade que afetou vários jogadores nesse horário, e pedimos desculpas pelo transtorno.\n"
            "\n"
            "Nesses casos, as perdas causadas pela queda são **devolvidas automaticamente** em até **48 horas**, sem necessidade de abrir novo ticket.\n"
            "\n"
            "Se depois desse prazo algo ainda não tiver sido devolvido, responda aqui com o nome do personagem e o item para conferirmos."
        ),
    },
    {
        "atalho": "clientenaoabre",
        "palavras_chave": ["clientenaoabre", "jogo nao abre", "tela preta", "client nao inicia", "antivirus"],
        "categoria": "Conexão & Desempenho",
        "frequencia": "Alta",
        "titulo": "Jogo não abre / tela preta",
        "resposta": (
            "Entendemos o incômodo de não conseguir abrir o jogo. Na maioria dos casos, o problema é resolvido com os passos abaixo:\n"
            "\n"
            "1. Feche o jogo completamente pelo Gerenciador de Tarefas.\n"
            "2. Abra o launcher como **administrador**.\n"
            "3. Adicione a pasta do jogo às exceções do **antivírus**.\n"
            "4. Se continuar, reinstale o cliente pelo site oficial.\n"
            "\n"
            "Se o erro persistir, nos envie um print da mensagem exibida."
        ),
    },
    {
        "atalho": "pagamentopendente",
        "palavras_chave": ["pagamentopendente", "pagamento pendente", "paguei e nao caiu", "pix nao compensou", "aguardando pagamento"],
        "categoria": "Pagamentos & Loja",
        "frequencia": "Muito Alta",
        "titulo": "Pagamento pendente / não compensou",
        "resposta": (
            "Entendemos a sua preocupação. Alguns meios de pagamento levam um tempo para confirmar.\n"
            "\n"
            "O **PIX** costuma compensar em poucos minutos, mas outros métodos podem levar até **2 dias úteis**. Assim que o pagamento for aprovado, os itens são liberados automaticamente na conta.\n"
            "\n"
            "Se o prazo já passou, envie aqui o **comprovante** e o e-mail da conta para verificarmos manualmente."
        ),
    },
    {
        "atalho": "itemnaoentregue",
        "palavras_chave": ["itemnaoentregue", "item nao chegou", "compra nao entregue", "nao recebi o item", "caixa de entrada"],
        "categoria": "Pagamentos & Loja",
        "frequencia": "Alta",
        "titulo": "Item comprado não chegou",
        "resposta": (
            "Sentimos pelo transtorno. Antes de qualquer verificação, confira um ponto importante.\n"
            "\n"
            "Os itens da loja chegam na **caixa de entrada da loja**, dentro do seu depósito, e não no inventário. Procure por lá e retire o item.\n"
            "\n"
            "Se ele não estiver lá, nos envie o **print da compra** e o horário para investigarmos."
        ),
    },
    {
        "atalho": "reembolso",
        "palavras_chave": ["reembolso", "estorno", "devolver dinheiro", "cancelar compra", "quero meu dinheiro"],
        "categoria": "Pagamentos & Loja",
        "frequencia": "Média",
        "titulo": "Pedido de reembolso (política)",
        "resposta": (
            "Entendemos o seu pedido. Pela nossa política, compras de itens digitais **já entregues na conta não são reembolsáveis**.\n"
            "\n"
            "A exceção são os casos de **cobrança em duplicidade** ou **item não entregue**, que analisamos individualmente. Se for o seu caso, envie o comprovante e o e-mail da conta.\n"
            "\n"
            "Agradecemos a compreensão."
        ),
    },
    {
        "atalho": "recompensaevento",
        "palavras_chave": ["recompensaevento", "recompensa do evento", "nao recebi recompensa", "evento sazonal", "premio do evento"],
        "categoria": "Eventos & Recompensas",
        "frequencia": "Média",
        "titulo": "Recompensa de evento não recebida",
        "resposta": (
            "Obrigado por avisar. As recompensas dos eventos são entregues **até 24 horas depois do fim do evento**, na caixa de correio do personagem.\n"
            "\n"
            "Confira também se o personagem cumpriu todos os requisitos listados na página do evento. Se tudo estiver certo e o prazo já tiver passado, nos informe o **nome do personagem** e qual recompensa faltou."
        ),
    },
    {
        "atalho": "passepontos",
        "palavras_chave": ["passepontos", "passe de batalha", "pontos do passe", "nao conta pontos", "temporada do passe"],
        "categoria": "Eventos & Recompensas",
        "frequencia": "Alta",
        "titulo": "Pontos do passe de batalha não contam",
        "resposta": (
            "Entendemos a frustração de ver os pontos parados. Os pontos do passe são atualizados em intervalos, e pode haver um pequeno atraso.\n"
            "\n"
            "Pedimos que **feche e abra o jogo** e aguarde cerca de **10 minutos** antes de conferir novamente. Se a pontuação continuar parada, envie um print da tela do passe e o nome do personagem."
        ),
    },
    {
        "atalho": "denuncia",
        "palavras_chave": ["denuncia", "denunciar jogador", "ofensas no chat", "report", "comportamento inadequado"],
        "categoria": "Regras & Denúncias",
        "frequencia": "Alta",
        "titulo": "Como denunciar um jogador",
        "resposta": (
            "Lamentamos o ocorrido e agradecemos por avisar.\n"
            "\n"
            "Para que a equipe consiga analisar o contexto e aplicar as medidas cabíveis, a denúncia precisa ser feita **dentro do jogo**, pela opção **\"Denunciar\"** no menu do jogador ou da mensagem.\n"
            "\n"
            "Por regra, não informamos individualmente qual punição foi aplicada ao jogador denunciado."
        ),
    },
    {
        "atalho": "banrevisao",
        "palavras_chave": ["banrevisao", "fui banido", "revisao de banimento", "recorrer ban", "suspensao"],
        "categoria": "Regras & Denúncias",
        "frequencia": "Média",
        "titulo": "Revisão de banimento",
        "resposta": (
            "Entendemos a sua situação. Todo banimento é aplicado após análise da equipe, com base nas regras do jogo.\n"
            "\n"
            "Se você acredita que houve um engano, responda este ticket com o **nome do personagem**, a **data aproximada** do banimento e a sua versão dos fatos. O pedido de revisão será analisado em até **5 dias úteis**."
        ),
    },
]
