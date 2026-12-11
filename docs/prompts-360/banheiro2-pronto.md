# Banheiro 2 em 360°

## O que foi feito

Script `tools/banheiro2-360.py` (cena em `blender/banheiro2-360.blend`), interior de 1,98 × 3,95 m.

- Destaque na coleção `Produto Elegance · Espelho retangular em alumínio bronze`: espelho de
  1,14 × 1,05 m, moldura fina de alumínio bronze escuro, sem iluminação própria.
- Gabinete suspenso de nogueira com frentes ripadas e LED embaixo, tampo de quartzo claro,
  cuba de apoio retangular e torneira de parede em bronze.
- Vaso com caixa acoplada, prateleiras de nogueira, toalhas, plantas, quadro, cesto com tampa.
- Box de vidro com perfis escuros, chuveiro de teto quadrado, nicho iluminado e janela alta.
- Porta de nogueira aberta para um trecho do corredor.
- Luz: spots, rasgo de luz no forro junto à parede do espelho, nicho e janela.

## Diferenças em relação à referência e ao Banheiro 1

- Espelho retangular sem retroiluminação no lugar do espelho redondo retroiluminado.
- Cuba retangular (não oval), torneira de parede (não de bancada), gabinete ripado (não liso).
- Toalhas enroladas no tampo; toalhas de banho na parede oposta ao espelho.
- O arranjo segue o cômodo estreito: espelho e vaso na parede leste, box no fundo, ocupando
  toda a largura, com a janela na parede externa. Em `modelar-apartamento.py` (função
  `bathroom`) o gabinete fica na parede do fundo e o box na lateral.

## Para o passeio 360°

Valores calculados com a câmera panorâmica em (-0,30; 1,65; 1,55).

```js
banheiro2: {name:'Banheiro 2', article:'do banheiro 2',
            product:{name:'Espelho com moldura bronze', at:[1.61,.13]},
            go:{to:'corredor', text:'Ir para o corredor →', at:[3.03,-.32]},
            view:aspect => [1.61 - .35*Math.min(1,aspect), -.08]},
```

- Produto (centro do espelho): longitude 1,61, latitude 0,13.
- Vista inicial: longitude 1,61 menos 0,35 × min(1, proporção da tela), latitude -0,08.
- Passagem para o corredor (porta), único vizinho com acesso: longitude 3,03, latitude -0,32.
- Se ainda não houver panorama do corredor no passeio, aponte `go.to` para `sala`.
