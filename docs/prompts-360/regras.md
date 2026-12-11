# Regras comuns: ambientes 360°

Vale para todo chat que monta um ambiente. Outros chats trabalham ao mesmo tempo na mesma pasta.

## Objetivo

Foto e panorama 360° fotorrealistas do ambiente, no padrão da cozinha e da sala já feitas.
Faça tudo de uma vez, sem parar para pedir aprovação: monte, gere prévia, compare com a
referência, corrija e gere a versão final.

## O que ler antes

- `tools/cozinha-360.py`: modelo a seguir (materiais, vidro, luz, câmeras, render, argumentos).
- `blender/biblioteca/LEIA-ME.md`: peças prontas para reaproveitar.
- `tools/biblioteca.py` e `tools/coringas.py`: funções de apoio.
- `tools/modelar-apartamento.py`: móveis e medidas de cada ambiente.
- `dist/showroom.js` (lista `rooms`): limites do ambiente na planta.

## Arquivos

Troque `<id>` pelo identificador do seu ambiente.

Crie somente:

- `tools/<id>-360.py`
- `blender/<id>-360.blend`
- `dist/teste-360/<id>.webp` (8192×4096, até 6.000.000 bytes)
- `dist/teste-360/<id>-4096.webp` (4096×2048)
- `dist/teste-360/<id>-foto.webp` (1920×1080)

Não edite `dist/teste-360/index.html`, `tools/cozinha-360.py`, `tools/sala-360*.py`,
`tools/biblioteca.py`, `tools/coringas.py` nem nada em `blender/biblioteca/`. Se precisar
mudar uma função de um deles, copie para o seu script. Não importe `cozinha-360.py`
(ele monta a cena ao ser carregado).

Não faça commit, push, `git stash`, `git checkout` nem `git reset`.

## Visual

- Madeira: a nogueira de `reference_walnut` em `tools/cozinha-360.py` (veios tirados da foto
  da cozinha, marrom sem alaranjado, cor `(.210, .127, .092)`).
- Vidro dos móveis: fumê bronze, `glass(..., (.56, .47, .38), .085)`.
- Alumínio bronze escuro, LED 2700 K, AgX Medium High Contrast, exposição perto de 0,62.
- O produto Elegance do ambiente é o destaque: coloque-o numa coleção própria
  (`Produto Elegance · <nome>`) para poder ser trocado pelo produto real.

## Fila de render

O computador só aguenta um render por vez. Antes de qualquer render, prévia ou final:

1. Pegue a vez: `mkdir "$TEMP/elegance-render.lock"` (Bash). Se falhar, outro chat está
   renderizando: espere em segundo plano até conseguir.
2. Confirme que não há `blender.exe` aberto (`tasklist`). Se houver, espere.
3. Renderize.
4. Libere sempre, mesmo se der erro: `rmdir "$TEMP/elegance-render.lock"`.

Se a trava existir há mais de 10 minutos sem nenhum `blender.exe` rodando, ela sobrou de um
chat interrompido: pode apagar. Nunca encerre um Blender que você não abriu.

Comando:

```bash
"C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" -b -Y --factory-startup --python-exit-code 1 --python tools/<id>-360.py -- --draft
```

Sem `-- --draft` gera a entrega final (leva cerca de 45 minutos).

## Ao terminar

Confira visualmente as três imagens. Depois escreva `docs/prompts-360/<id>-pronto.md` com:
o que foi feito, diferenças em relação à referência, e, para o passeio 360°, a longitude e
latitude (radianos, no formato de `rooms` em `dist/teste-360/index.html`) do produto, a vista
inicial e a direção das passagens para os ambientes vizinhos.
