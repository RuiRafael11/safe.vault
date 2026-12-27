# Alterações

## 1.9.0

Reúne o trabalho feito desde a versão 1.3.0.

### Desempenho

- Com 1000 contas, abrir a lista passou de 1503 para 86 ms e selecionar uma conta de 1629 para 36 ms.
- A lista cria 40 linhas de cada vez, e cada ação atualiza só o que muda.
- `tools/benchmark.py` mede e compara versões com contas sintéticas.

### Segurança e privacidade

- A palavra-passe revelada volta a ficar oculta quando a janela perde o foco.
- A máscara tem comprimento fixo e os campos não alimentam sugestões de escrita.
- A área de transferência só é limpa se a aplicação lá tiver copiado algo.
- Uma nova palavra-passe mestra exige 15 caracteres. Os cofres anteriores continuam a abrir.
- Cerca de 4600 logótipos incluídos na aplicação, sem consultas à internet, e esquecidos ao bloquear.

### Utilização

- Interface renovada.
- Enter desbloqueia. Ctrl+F pesquisa, Ctrl+N cria uma credencial e Ctrl+L bloqueia.

O formato do cofre, a derivação da chave e a cifragem não mudaram.

## 1.3.0

- Interface Flet com superfícies neutras, separadores discretos e foco azul.
- Quatro temas: Pearl, Midnight, Aurora e Graphite; Midnight por predefinição.
- Editor de credenciais em página própria, com ações fora da área de scroll.
- Nova identidade visual e ícone para Windows.
- Transições que respeitam a preferência de animações do Windows.

O formato do cofre mantém a versão 1, com AES-256-GCM e scrypt.
