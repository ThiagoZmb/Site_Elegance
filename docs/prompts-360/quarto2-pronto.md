# Quarto 2 em 360° (quarto2)

## O que foi feito

`tools/quarto2-360.py` monta a cena (`blender/quarto2-360.blend`) com a composição de
`dist/assets/visita/especial.webp`: painel de vidro canelado com perfis de alumínio bronze e
luz vertical (coleção `Produto Elegance · Painel de vidro canelado`), bancada com três gavetas,
prateleiras com LED, cadeira giratória, cama, criado-mudo, painel ripado, cortinas, plantas,
guarda-roupa, cômoda suspensa, porta do corredor e vista de cidade, mar e morro.

Só as prévias foram geradas (em `%TEMP%\elegance-quarto2-360\`). Falta a versão final:

```bash
"C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" -b -Y --factory-startup --python-exit-code 1 --python tools/quarto2-360.py
```

## Diferenças em relação à referência

- A vista da janela é pintada por código, menos detalhada que a foto.
- Vidro canelado com caneluras mais regulares; os decanters aparecem mais discretos.
- Madeira um pouco menos avermelhada (usa a cor padrão da nogueira da cozinha).
- Cortinas mais lisas e menos transparentes; planta de mesa com folhas menores.
- Painel ripado, criado-mudo, guarda-roupa e cômoda não aparecem na foto de referência:
  ficam atrás ou ao lado da câmera.

## Passeio 360°

Ângulos calculados a partir da câmera do panorama em (0,10; 1,50; 1,42):
`longitude = atan2(dx, dy)` (zero olha para +Y, positivo para a direita) e
`latitude = atan2(dz, hypot(dx, dy))`.

- Produto (centro do painel, 0,27; 3,57; 1,36): `[.08, -.03]`
- Passagem para o corredor (centro da porta, 2,15; 3,59; 1,00): `[.78, -.14]`
- Não há porta direta para outros ambientes.
- Vista inicial: `aspect => [.08 - .38*Math.min(1,aspect), -.08]`

```js
quarto2: {name:'Quarto 2', article:'do quarto 2', product:{name:'Painel de vidro canelado', at:[.08,-.03]},
          go:{to:'sala', text:'Ir para a sala \u2192', at:[.78,-.14]},
          view:aspect => [.08 - .38*Math.min(1,aspect), -.08]},
```
