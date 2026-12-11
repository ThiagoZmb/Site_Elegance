# Quarto 1 em 360° (quarto1)

## O que foi feito

`tools/quarto1-360.py` monta a cena (`blender/quarto1-360.blend`) com a composição de
`dist/assets/visita/quarto.webp`: roupeiro com duas portas de correr em vidro fumê bronze,
perfis escuros e interior de nogueira iluminado (coleção
`Produto Elegance · Roupeiro com portas de correr`), cama estofada com manta e franjas,
criado-mudo com luminária e ramos de oliveira, painel de nogueira atrás da cabeceira,
cortinas, janela com vista de morro e prédios, tapete de juta e porta do quarto aberta.
Atrás da câmera há cômoda suspensa, quadros, aparador e planta.

Versão final gerada e conferida em 11/12/2026:

- `dist/teste-360/quarto1.webp` (8192×4096, 1,8 MB)
- `dist/teste-360/quarto1-4096.webp` (4096×2048)
- `dist/teste-360/quarto1-foto.webp` (1920×1080)

## Diferenças em relação à referência

- Luz um pouco mais contida e vidro do roupeiro com menos reflexo da cama.
- Roupas mais lisas, sem botões e com cabides menos visíveis.
- Manta, almofadas e cortinas com tramas mais simples; cestos com trançado mais regular.
- A vista da janela é pintada por código, menos detalhada que a foto.

## Passeio 360°

Ângulos calculados a partir da câmera do panorama em (0,45; 2,55; 1,42):
`longitude = atan2(dx, dy)` (zero olha para +Y, positivo para a direita) e
`latitude = atan2(dz, hypot(dx, dy))`.

- Produto (centro do roupeiro, 0,87; 5,03; 1,36): `[.17, -.02]`
- Passagem pela porta do quarto, a única saída (centro do vão, -1,05; 0,71; 1,00): `[-2.46, -.18]`
- A janela e a cama ficam a leste (longitude perto de 1,5); não há outra porta.
- Vista inicial: `aspect => [.17 + .24*Math.min(1,aspect), -.08]`

```js
quarto1: {name:'Quarto 1', article:'do quarto 1', product:{name:'Portas de correr', at:[.17,-.02]},
          go:{to:'sala', text:'Ir para a sala \u2192', at:[-2.46,-.18]},
          view:aspect => [.17 + .24*Math.min(1,aspect), -.08]},
```
