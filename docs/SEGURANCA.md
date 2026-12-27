# Segurança e recuperação

O Cofre Local cifra todo o conteúdo do ficheiro `.vault` com AES-256-GCM. A
chave é derivada localmente da palavra-passe mestra por scrypt; a palavra-passe
mestra não é guardada nem existe recuperação para uma palavra-passe esquecida.

O programa funciona offline e bloqueia o ficheiro para que uma segunda
instância não o abra em simultâneo. Mantém também uma verificação do ficheiro
para recusar gravações se o cofre tiver mudado fora da sessão atual.

## Restaurar uma cópia `.backup`

1. Feche o Cofre Local e faça uma cópia segura do `.vault` e do `.vault.backup`.
2. Renomeie ou mova o ficheiro `.vault` atual.
3. Mude o nome de `cofre.vault.backup` para `cofre.vault`.
4. Abra o ficheiro restaurado no Cofre Local.

Uma `.backup` criada ao mudar a palavra-passe mestra é uma cópia da versão
anterior: abra-a com a palavra-passe mestra antiga. A versão principal usa a
nova palavra-passe.

Os campos de um rascunho que ainda não foi guardado são descartados ao voltar,
bloquear ou fechar a aplicação. Isto reduz a retenção na interface, mas não é
uma promessa de eliminação integral da memória: o sistema operativo, as
bibliotecas e o hardware podem manter cópias transitórias.

## Revisão local

O formato v1 mantém AES-256-GCM com nonce aleatório de 12 bytes por gravação
e scrypt com N = 131072, r = 8, p = 1 e salt de 16 bytes. Referências da OWASP
sobre [armazenamento cifrado](https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html)
e [derivação de chaves](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html).
O mínimo de 15 caracteres para uma nova palavra-passe mestra toma como referência
o [NIST SP 800-63B-4](https://pages.nist.gov/800-63-4/sp800-63b.html).
Esse documento trata de autenticação digital e não certifica cofres locais.

A pesquisa exclui o campo da palavra-passe. As notas e os nomes aparecem em claro
na sessão aberta. Evita guardar palavras-passe nesses campos.
A máscara tem comprimento fixo. A ocultação ao perder o foco aplica-se aos
detalhes da credencial. Bloqueia o cofre antes de te afastares, inclusive no editor.
A limpeza da área de transferência é uma tentativa após 30 segundos ou ao bloquear.
O histórico do Windows, a sincronização e outros programas podem guardar cópias.
Desativa o histórico e a sincronização se copiares segredos. O último caminho
fica nas preferências locais. Abrir um site envia o endereço ao navegador.

Os testes locais cobrem rejeição de palavras-passe erradas e conteúdo alterado,
bloqueio concorrente, conflitos de gravação, recuperação e mudança da chave.
Não se avaliou a segurança do sistema operativo, a cadeia de fornecimento das
dependências ou a resistência a programas maliciosos. A revisão não é uma
certificação nem uma auditoria independente.
