# Utilização

## Levar o cofre para outro computador

1. Em **Definições**, escolhe **Exportar cópia cifrada**.
2. Transfere o ficheiro `.vault` por uma pen USB ou outro meio sob o teu controlo.
3. No segundo computador, abre a aplicação e seleciona esse ficheiro.

Evita editar duas cópias do mesmo cofre ao mesmo tempo: a aplicação não combina alterações.
Só uma instância pode abrir o mesmo ficheiro de cada vez.

## Cópias de segurança e recuperação

Antes de uma gravação que substitui o ficheiro, o Cofre Local tenta guardar a
versão anterior em `cofre.vault.backup`. Essa cópia continua cifrada. Para a
restaurar, fecha o cofre, faz uma cópia de segurança dos dois ficheiros e
substitui o ficheiro `.vault` pelo `.vault.backup`; abre então o ficheiro
restaurado normalmente.

Depois de alterar a palavra-passe mestra, a cópia `.backup` contém a versão
anterior e deve ser aberta com a **palavra-passe mestra antiga**. O ficheiro
principal passa a usar a nova palavra-passe.

Se uma gravação não puder ser concluída antes do bloqueio, a aplicação pode
oferecer um rascunho de recuperação cifrado na abertura seguinte. Os rascunhos
de edição que ainda não foram guardados existem apenas na página atual; voltar,
bloquear ou fechar a aplicação descarta-os e limpa os campos da interface.
