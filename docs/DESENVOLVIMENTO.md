# Desenvolvimento

Requer Windows e Python 3.14. A instalação inicial das dependências precisa de
Internet; a utilização do cofre é local. Num checkout novo:

```powershell
git clone https://github.com/RuiRafael11/safe.vault.git
cd safe.vault
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
$env:PYTHONPATH = "src"
python -m unittest discover -s tests -v
python run_cofre.py
```

Se o PowerShell impedir a ativação, usa diretamente
`.\.venv\Scripts\python.exe` em vez de `python` nos comandos seguintes.

## Organização do código

| Caminho | Responsabilidade |
| --- | --- |
| `src/cofre_local/vault.py` | Cifragem, validação, ficheiros, backups e sessões |
| `src/cofre_local/logos.py` | Leitura dos logótipos locais |
| `src/cofre_local/ui_flet/` | Interface, temas, componentes e preferências |
| `tests/` | Testes de armazenamento, segurança, interface e versão |
| `tools/build.ps1` | Testes e criação do executável para Windows |
| `tools/benchmark.py` | Medição de tempos com contas sintéticas |
| `docs/SEGURANCA.md` | Limites de segurança e recuperação |

Os testes usam dados sintéticos e ficheiros temporários. Não precisam de abrir
um cofre pessoal. Consulta também [Segurança e recuperação](SEGURANCA.md)
e as [alterações da versão 1.9.0](CHANGELOG.md).

## Criar o executável

Para criar o executável de distribuição e respetivos metadados:

```powershell
.\tools\build.ps1 -Python .\.venv\Scripts\python.exe
```

O comando executa primeiro os testes e produz `outputs/CofreLocal.exe`,
`outputs/CofreLocal-SHA256.txt` e `outputs/CofreLocal-version.json`. O binário
não deve ser colocado num repositório de código.

## Verificar a interface

Para verificar visualmente a interface desktop com dados fictícios, sem abrir
o cofre pessoal nem carregar ou guardar as preferências reais:

```powershell
.\.venv\Scripts\python.exe tools\verify_liquid_ui.py
```

Este comando percorre a aplicação, valida os fluxos principais e a limpeza dos
dados ao bloquear. Os resultados ficam em `outputs/ui-check/`.

## Como funciona o cofre

1. Ao criar um cofre, escolhes o ficheiro `.vault` e uma palavra-passe mestra.
2. O scrypt deriva uma chave de 256 bits dessa palavra-passe com um salt aleatório.
3. O AES-256-GCM cifra o conteúdo e permite detetar alterações ao texto cifrado.
4. Ao desbloquear, a aplicação deriva novamente a chave e decifra os dados
   localmente para a sessão. A palavra-passe mestra não fica guardada no ficheiro.
5. Ao guardar, o programa cifra novamente os dados com um nonce novo e substitui
   o ficheiro através de uma gravação atómica. Ao bloquear, limpa a sessão que controla.

O ficheiro contém os parâmetros criptográficos e o conteúdo cifrado. As
preferências de interface e o caminho do último cofre ficam separadamente em
`%LOCALAPPDATA%\Cofre Local\preferences.json`; as credenciais ficam no cofre cifrado.

## Desempenho

Os resultados estão no [README](../README.md#desempenho).

O tempo deixou de crescer com o número de contas:

- a lista cria 40 linhas de cada vez, à medida que se desliza;
- selecionar uma conta atualiza só as linhas e o painel afetados;
- mostrar a palavra-passe redesenha uma única linha;
- os logótipos são lidos um a um de um único ficheiro, só quando aparecem.

O desbloqueio não foi acelerado: o tempo da derivação da chave protege o cofre.

Mediana de três rondas alternadas no mesmo computador, com contas sintéticas. Os valores variam com o
equipamento. Para repetir, com outra cópia do código como termo de comparação opcional:

```powershell
.\.venv\Scripts\python.exe tools\benchmark.py 1000 [pasta-de-outra-versao]
```
