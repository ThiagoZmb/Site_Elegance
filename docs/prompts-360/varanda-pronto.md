# Varanda em 360° (varanda)

## O que foi feito

`tools/varanda-360.py` monta a cena (`blender/varanda-360.blend`). O destaque é a esquadria de
correr em alumínio bronze entre a varanda e a sala, com quatro folhas (uma recolhida, abrindo a
passagem), trilhos e puxadores, na coleção `Produto Elegance · Esquadria de correr`. A cena tem
ainda a sala mobiliada atrás do vidro, guarda-corpo, laje, cortinas, painel ripado, banco, mesa
com cadeiras, plantas, paisagem urbana, terreno e céu de dia.

Versão final gerada em `dist/teste-360/`:

- `varanda.webp` (8192×4096, 1.683.818 bytes)
- `varanda-4096.webp` (4096×2048)
- `varanda-foto.webp` (1920×1080)

O script usa o céu de `blender/sala-360.blend`, que precisa existir para rodar.

## Diferenças em relação à referência

- Não há foto própria da varanda; o estilo segue `dist/assets/visita/sala.webp`.
- Dia claro, em vez do entardecer da referência.
- Banco, painel ripado e mesa de bistrô são criação nova.
- Os prédios e casas próximos são simples e ainda parecem maquete.
- A folha aberta é pouco evidente no panorama.

## Passeio 360°

- Produto (puxador da folha 3): `[1.34, -.18]`
- Passagem para a sala: `[1.68, -.43]`
- Vista inicial: `[1.31, -.16]`
- Única passagem: sala.

```js
varanda: {name:'Varanda', article:'da varanda', product:{name:'Esquadria de correr', at:[1.34,-.18]},
          go:{to:'sala', text:'Ir para a sala →', at:[1.68,-.43]},
          view:aspect => [1.31, -.16]},
```
