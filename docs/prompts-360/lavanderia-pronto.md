# Lavanderia 360° (lavanderia): pronto

## O que foi feito

- `tools/lavanderia-360.py` monta a cena, grava `blender/lavanderia-360.blend` e gera as três imagens
  em `dist/teste-360/` (`lavanderia.webp` 8192x4096 com 2,2 MB, `lavanderia-4096.webp`, `lavanderia-foto.webp`).
- Produto na coleção **Produto Elegance · Porta basculante**: aéreo de nogueira com porta basculante
  de alumínio bronze escuro e vidro fumê bronze, levantada, com braços de apoio, spots e fita LED.
- Ambiente: gabinete inferior de nogueira (duas portas, três gavetas), bancada de pedra com cuba de inox
  e torneira alta, máquina de lavar sob a bancada, cesto de palha com tampa, toalhas, cesto, frascos âmbar,
  vaso com folhagem, jiboia na prateleira, janela com vista, porta de correr de vidro para a sala de jantar.
- Atrás da câmera: armário alto de nogueira, prateleiras, quadros, varal, tábua de passar e passadeira de juta.
- Render final feito e as três imagens conferidas. Nenhum commit, e `index.html` não foi editado.

## Como renderizar de novo

Seguir a fila de render de `regras.md`.

```bash
"C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" -b -Y --factory-startup --python-exit-code 1 --python tools/lavanderia-360.py
```

## Diferenças em relação à referência

- Gabinete em nogueira (regra do projeto), não em carvalho claro como na foto.
- Parede e bancada em calcário creme com grão mais uniforme.
- Máquina de lavar mais simples (sem texto e sem os detalhes do painel).
- A jiboia da biblioteca é mais rala que a da foto; vista da janela pintada por código.
- A sala de jantar vista pela porta é simplificada.
- A porta ocupa cerca de 12% da borda direita da foto.

## Passeio 360° (`rooms`)

Câmera do panorama em (0,05; 0,30; 1,45). Angulos em radianos.

```js
lavanderia: {name:'Lavanderia', article:'da lavanderia', product:{name:'Porta basculante', at:[.10,.21]},
             go:{to:'cozinha', text:'Ir para a cozinha \u2192', at:[.48,-.20]},
             view:aspect => [.10 + .12*Math.min(1,aspect), -.03]},
```

- Produto (porta basculante levantada): longitude 0,10, latitude 0,21.
- Passagem: porta de correr de vidro, longitude 0,48, latitude -0,20, para a cozinha
  (se o passeio ligar pela sala, use `to:'sala'`). Não há outra saída.
- A janela fica à esquerda do produto (longitude perto de -0,5).
