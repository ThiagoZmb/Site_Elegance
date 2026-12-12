# Peças interativas no passeio 360° · piloto: armário com portas de giro

## Intenção

No passeio 360°, o que a Elegance fabrica precisa responder ao visitante: abrir a porta segurando o mouse ou o dedo, ligar e desligar a luz, e escolher cor do perfil, vidro e iluminação. Nas palavras do dono: "o usuário precisa ter interação e liberdade com cores, vidros e iluminação".

O piloto é uma peça só, o armário com portas de giro da cozinha. As demais só começam depois que o dono aprovar o piloto.

## Objetivos

1. Portas do armário desenhadas em 3D ao vivo, dentro do panorama da cozinha, alinhadas com a foto.
2. Abrir e fechar segurando sobre a porta.
3. Trocar a cor do perfil e o tipo de vidro, com resultado imediato.
4. Luz interna do armário: desligada, quente (2700 K) ou neutra (4000 K).
5. Funcionar no celular e no computador.

## Fora do escopo do piloto

- Portas de correr, porta basculante, estante, espelhos e painéis (próximas etapas).
- Trocar madeira, puxadores, medidas ou layout.
- Orçamento, envio da escolha para o vendedor ou salvar a configuração.
- Mudar o showroom 3D (`dist/showroom.html`).

## Seria uma falha

- Porta 3D desalinhada do móvel da foto, ou com aparência de adesivo colado.
- Oferecer como real uma cor ou um vidro que a Elegance não fabrica.
- Girar o ambiente e abrir a porta sem querer, ou o contrário.
- O passeio ficar lento ou quebrar onde funciona hoje.

## Restrições

- Site estático em `dist/`, sem servidor próprio. `dist/teste-360/index.html` usa WebGL direto, sem bibliotecas.
- O projeto já depende de `three` 0.187.0 (em `tools/package.json`).
- Arquivos `.blend` grandes ficam fora do Git. Um render por vez, com a trava descrita em `docs/prompts-360/regras.md`.

## Abordagens

| | Como é | A favor | Contra |
|---|---|---|---|
| A · janela "Personalizar" | peça em 3D num painel separado | todas as combinações, fácil de repetir | menos real, fora do ambiente |
| **B · peça 3D dentro do passeio** | portas em 3D sobre a foto 360° | muda no próprio ambiente, mais convincente | luz do 3D precisa combinar com a foto, render extra por peça |
| C · imagens prontas | um render por combinação | qualidade de foto | centenas de imagens por peça |

O dono escolheu a **B** em 12/12/2026.

## Como funciona

### O que é foto e o que é 3D

- **Foto:** o ambiente, o móvel, as prateleiras, a louça. Um recorte do panorama, renderizado **sem as portas**, cobre a região do armário. São três recortes, um por estado de luz (desligada, 2700 K, 4000 K).
- **3D ao vivo:** só as duas portas (perfis, vidro, puxadores, dobradiças). As medidas vêm de `swing_doors()` em `tools/cozinha-360.py` (`CAB_X`, `CAB_Z`, perfil de 26 mm).
- **Alinhamento:** a câmera do panorama está em (-0,05; 0,85; 1,55) m, voltada para +Y. A câmera 3D usa a mesma posição e a mesma vista do visitante.
- **Luz e reflexo:** o próprio panorama serve de ambiente para iluminar o 3D e refletir no vidro e no alumínio.

### Controles

```
        Cozinha 360°
   ┌───────────┬───────────┐
   │           │           │   segurar sobre uma porta = ela abre
   │     ┆     │     ┆     │
   └───────────┴───────────┘
 ┌──────────────────────────────┐
 │ Portas de giro            ✕  │
 │ Perfil  ● ● ● ●              │
 │ Vidro   ▢ ▢ ▢ ▢              │
 │ Luz     Desligada Quente Neutra
 │ [ Abrir portas ]             │
 └──────────────────────────────┘
```

- O marcador "+" do armário abre o painel. No celular ele fica embaixo e não cobre as portas.
- **Segurar** sobre uma porta a move enquanto durar o toque; ao soltar, ela para onde está. Segurar de novo continua; no fim do curso, o próximo toque inverte o sentido. Cada porta é independente e abre até 100°.
- **Arrastar** continua girando o ambiente: se o ponteiro andar mais de 8 px antes de 200 ms, é giro, não abertura.
- O botão "Abrir portas" / "Fechar portas" faz o mesmo por teclado e leitor de tela.

### Opções de acabamento (provisórias)

- Perfil: preto, bronze escuro (atual), champanhe, inox.
- Vidro: fumê bronze (atual), incolor, fumê cinza, canelado.

Ficam numa única lista no código, com nome e valores, para serem trocadas pela lista real da fábrica. Enquanto a lista real não chegar, o passeio não vai para o público com esses controles.

### Quando não dá para desenhar

Sem WebGL, ou se o 3D ou os recortes não carregarem, a cozinha mostra o que mostra hoje (foto com as portas) e os controles não aparecem.

## Cuidados de construção (decididos pelo assistente após a revisão do Codex)

- **Alinhamento:** portas, recortes e área de toque usam a mesma conversão de eixos e a mesma projeção do visualizador. Conferir girando, com zoom no mínimo e no máximo e em tela em pé e deitada, não só na vista inicial.
- **Objetos na frente:** o panorama não tem profundidade. Verificar o curso inteiro das folhas; onde a ilha ou outro objeto cruzar uma porta, usar máscara para a porta passar por trás.
- **Recorte:** cobrir também sombras, reflexos e luz que mudem fora do contorno do armário.
- **Reflexo:** o ambiente usado para refletir vem do panorama com o recorte sem portas aplicado, para as portas antigas não reaparecerem no vidro.
- **Luz:** nos três estados mudam as fitas, as luzes de prateleira e as luzes laterais do armário (`cabinet_body()`); o resto da cozinha fica igual.
- **Toque:** um segundo dedo cancela a abertura e vira zoom; soltar ou cancelar o toque para a porta.
- **Botão:** se alguma folha não está toda aberta, abre as duas; se as duas estão abertas, fecha.

## Como saber que deu certo

1. Portas fechadas com bronze e fumê: lado a lado com o panorama atual, os contornos coincidem e a diferença de tom não salta aos olhos.
2. Todas as combinações de perfil, vidro e luz aplicam na hora.
3. Segurar abre; arrastar gira; no celular os dois funcionam.
4. Os outros oito ambientes continuam iguais e os testes passam.
5. O dono olha e aprova antes de repetir nas outras peças.

## A critério de quem constrói

- Usar `three` ou desenhar as portas direto no WebGL atual, desde que o peso extra carregado pela página fique abaixo de 800 KB.
- Forma de renderizar os recortes (região de render no Blender ou recorte de um render maior) e o formato dos arquivos.
- Organização do código em arquivos separados do `index.html`.
