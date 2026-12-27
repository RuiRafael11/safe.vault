<div align="center">

<img src="docs/images/logo.png" width="112" alt="Logótipo do Cofre Local">

# Cofre Local

Gestor de palavras-passe para Windows, totalmente offline.

![Versão](https://img.shields.io/badge/Vers%C3%A3o-1.9.0-4F5BD5)
![Plataforma](https://img.shields.io/badge/Plataforma-Windows-0078D4)
![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![Cifragem](https://img.shields.io/badge/Cifragem-AES--256--GCM-2EA043)

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/images/cofre-pearl.png">
  <img src="docs/images/cofre-midnight.png" width="820" alt="Lista de contas e detalhes de uma credencial, com dados fictícios">
</picture>

</div>

Os dados ficam num ficheiro `.vault` cifrado que só tu controlas. Não existe conta, servidor
nem sincronização automática.

## O que faz

- Guarda credenciais com utilizador, palavra-passe, endereço, categoria e notas.
- Pesquisa e organiza as contas, com favoritos e logótipos dos serviços.
- Gera palavras-passe fortes.
- Bloqueia sozinho ao fim de 1 a 60 minutos.
- Exporta cópias cifradas para levares o cofre para outro computador.

## Segurança

- O cofre completo é cifrado com AES-256-GCM, com um nonce novo em cada gravação.
- A chave deriva da palavra-passe mestra com scrypt (`N=2^17`, `r=8`, `p=1`) e salt aleatório.
- A área de transferência é limpa após 30 segundos, se ainda tiver o que a aplicação copiou.
- A pesquisa nunca lê as palavras-passe.
- Os logótipos vêm incluídos. A aplicação nunca os procura na internet.

> [!IMPORTANT]
> A palavra-passe mestra não é guardada e não pode ser recuperada.

Os limites desta proteção estão em [Segurança e recuperação](docs/SEGURANCA.md).

## Desempenho

Tempo desde a ação até ao ecrã desenhado, face à versão 1.3.0:

| Operação | 100 contas, 1.3.0 | 100 contas, 1.9.0 | 1000 contas, 1.3.0 | 1000 contas, 1.9.0 |
| --- | ---: | ---: | ---: | ---: |
| Abrir a lista | 154 ms | **89 ms** (−42%) | 1503 ms | **86 ms** (−94%) |
| Selecionar uma conta | 149 ms | **35 ms** (−77%) | 1629 ms | **36 ms** (−98%) |
| Mostrar a palavra-passe | 143 ms | **30 ms** (−79%) | 1581 ms | **30 ms** (−98%) |
| Pesquisar | 45 ms | **31 ms** (−32%) | 142 ms | **36 ms** (−75%) |

Com 1000 contas, a aplicação responde quase tão depressa como com 100.
[Como foi medido](docs/DESENVOLVIMENTO.md#desempenho).

## Começar

Requer Windows e Python 3.14. Só a instalação precisa de internet.

```powershell
git clone https://github.com/RuiRafael11/safe.vault.git
cd safe.vault
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run_cofre.py
```

Escolhe **Criar novo cofre** e usa uma palavra-passe mestra longa e única.

| Atalho | Ação |
| --- | --- |
| Enter | Desbloquear o cofre |
| Ctrl+F | Pesquisar |
| Ctrl+N | Nova credencial |
| Ctrl+L | Bloquear |

## Documentação

- [Utilização e cópias de segurança](docs/UTILIZACAO.md)
- [Segurança e recuperação](docs/SEGURANCA.md)
- [Desenvolvimento, testes e criação do executável](docs/DESENVOLVIMENTO.md)
- [Alterações por versão](docs/CHANGELOG.md)
- [Licenças de terceiros](docs/TERCEIROS.md)

A licença da aplicação Cofre Local ainda está por definir.
