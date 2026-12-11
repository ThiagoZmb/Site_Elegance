# Corredor em 360° (corredor)

## O que foi feito

`tools/corredor-360.py` monta a cena (`blender/corredor-360.blend`): corredor de 14 x 1,05 m com
piso de porcelanato e tapete de juta, painéis ripados de nogueira (parede sul e entre as portas),
quatro portas de nogueira com guarnição, batente e maçaneta de alumínio bronze (Quarto 1,
Banheiro 1, Banheiro 2, Quarto 2), abertura com guarnição para a sala (com um trecho da sala
iluminado ao fundo), aparador com vaso e livros, quadros, ficus e luminárias de teto embutidas com
friso de LED. O destaque é o painel do fundo, com perfil de alumínio bronze, espelho e vidro fumê
sobre luz quente, na coleção `Produto Elegance · Painel do corredor` (troque pelo produto real).

Entrega final em `dist/teste-360/`: `corredor.webp` (8192x4096, 1.582.160 bytes),
`corredor-4096.webp` (4096x2048) e `corredor-foto.webp` (1920x1080).

## Diferenças em relação à referência

- Não há foto própria do corredor; estilo de `sala.webp` e paleta da cozinha.
- A nogueira usa textura repetida (sem espelhamento) com deslocamento aleatório por peça.
- Paredes e luz um pouco mais alaranjadas que as da cozinha.
- Numa foto de corredor as paredes laterais ocupam boa parte do quadro; a foto usa lente 30 mm,
  com ripado de um lado e parede com quadro do outro.
- A vista da sala pela abertura é simples (sofá, janela, quadro).
- Existe um painel de vidro/espelho na foto que reflete o próprio corredor.

## Passeio 360°

Câmera do panorama em (8,0; 0,525; 1,45) (x ao longo do corredor, y = 0 na parede da sala).
`longitude = atan2(dx, dy)` (zero olha para +Y, a parede dos quartos) e
`latitude = atan2(dz, hypot(dx, dy))`.

- Produto (painel do fundo, leste): `[1.57, -.01]`
- Porta do Quarto 1: `[-1.46, -.10]`
- Porta do Banheiro 1: `[-1.38, -.16]` (muito perto da do Quarto 1, distantes 4 graus)
- Porta do Banheiro 2: `[-.85, -.51]`
- Porta do Quarto 2: `[1.25, -.26]`
- Abertura para a sala (parede sul): `[-2.15, -.44]`
- Vista inicial: `aspect => [1.42, -.08]`

```js
corredor: {name:'Corredor', article:'do corredor', product:{name:'Painel de alumínio e vidro', at:[1.57,-.01]},
           go:{to:'sala', text:'Ir para a sala →', at:[-2.15,-.44]},
           view:aspect => [1.42, -.08]},
// outras passagens, se o passeio aceitar várias:
// quarto1 [-1.46,-.10], banheiro1 [-1.38,-.16], banheiro2 [-.85,-.51], quarto2 [1.25,-.26]
```
