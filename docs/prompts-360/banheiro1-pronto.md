# Banheiro 1 360°: pronto

## O que foi feito

- `tools/banheiro1-360.py` monta a cena, grava `blender/banheiro1-360.blend` e gera as três imagens.
- Produto na coleção **Produto Elegance · Espelho redondo iluminado**: espelho de 1,24 m com
  moldura de alumínio bronze escuro e fita LED 2700 K acesa atrás.
- Ambiente: gabinete suspenso de nogueira, bancada de pedra, cuba de apoio oval, torneira alta,
  bacia com caixa acoplada, box de vidro com folha de correr, chuveiro e registro, nicho com LED,
  janela com vista, porta-toalha, toalhas, bandeja com eucalipto, vela e saboneteira, quadro,
  lixeira, tapete e porta aberta.
- Atrás da porta há um quarto simples (cama, cortinas, abajur), visto no reflexo e no panorama.
- Render final feito e as três imagens conferidas.

## Como renderizar de novo

Seguir a fila de render de `regras.md`.

```bash
"C:/Program Files/Blender Foundation/Blender 5.2/blender.exe" -b -Y --factory-startup --python-exit-code 1 --python tools/banheiro1-360.py
```

Gera em `dist/teste-360/`: `banheiro1.webp` (8192×4096, até 6.000.000 bytes),
`banheiro1-4096.webp` e `banheiro1-foto.webp` (1920×1080).

## Diferenças em relação à referência

- Nogueira mais fosca e menos avermelhada (usa a cor definida nas regras), com veios mais marcados.
- Halo do espelho um pouco mais suave e menos dourado.
- Revestimento com grão mais uniforme, sem as nuvens do calcário da foto.
- Toalhas dobradas mais lisas, sem o felpo visível.
- Vista da janela do box é pintada e simples.
- O quarto no reflexo é simplificado.
- O piso quase não aparece na foto e o tapete fica fora do enquadramento.

## Passeio 360° (`rooms` em `dist/teste-360/index.html`)

```js
banheiro1: {name:'Banheiro 1', article:'do banheiro', product:{name:'Espelho redondo iluminado', at:[.32,.13]},
            go:{to:'quarto1', text:'Ir para o quarto \u2192', at:[2.58,-.3]},
            view:aspect => [.32 - .36*Math.min(1,aspect), -.08]},
```

- Produto: longitude 0,32, latitude 0,13.
- Vista inicial: longitude de -0,04 (tela larga) a 0,16 (celular em pé), latitude -0,08.
- Única passagem: a porta, em longitude 2,58, para o quarto (`quarto1`). Se o passeio ligar o
  banheiro pelo corredor, use a mesma direção com `to:'corredor'`.
- Não há passagem para o Banheiro 2 (parede cega à direita do espelho).
