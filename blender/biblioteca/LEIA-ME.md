# Biblioteca da Sala 360° Elegance

Abra **catalogo.png** para consultar a biblioteca completa e **coringas.png** para ver as peças contemporâneas em fotos de estúdio legendadas. Cada peça tem seu próprio arquivo **.blend**. As medidas estão em metros e as texturas estão incorporadas. Você pode mover a pasta inteira para outro computador.

## Adicionar a biblioteca ao Blender 5.2

1. Abra o Blender e vá a **Edit > Preferences**.
2. No menu lateral, clique em **Asset Libraries**. Clique em **+** para adicionar uma biblioteca local. Se abrir um menu, escolha **Add Local Asset Library**.
3. Selecione a pasta **biblioteca**, que contém o arquivo **blender_assets.cats.txt** e as subpastas das peças. Confirme em **Add Asset Library**.
4. No nome da biblioteca, digite **Elegance — Sala 360°**. Se o salvamento automático de preferências estiver desativado, use **Save Preferences** no menu inferior esquerdo da janela.

## Montar outra sala

1. Abra uma cena. No seletor **Editor Type** do canto esquerdo de uma área do Blender, escolha **Asset Browser**. Você pode usar a área de baixo para deixar a **3D Viewport** aberta acima.
2. No seletor de bibliotecas do **Asset Browser**, escolha **Elegance — Sala 360°**. Abra uma categoria na barra lateral ou digite o nome da peça no campo de busca.
3. No menu **Import Method**, escolha **Append (Reuse Data)** para incorporar a peça à sua cena e reaproveitar os dados ao colocar outras cópias. Arraste a miniatura para a **3D Viewport**.
4. Use **G** para mover, **R** para girar e **G**, depois **Z**, para ajustar a altura. O ponto de inserção fica no centro da base ou no ponto de fixação. Posicione quadros na parede, cortinas pelo topo e o pendente pelo ponto de contato com o teto. Posicione a jiboia pela base do vaso. Os ramos pendem abaixo do ponto de inserção.

Para aplicar um acabamento, abra **Materiais** no **Asset Browser** e arraste a miniatura sobre o objeto. O couro aprovado faz parte do acabamento da cadeira e usa o atributo **Couro** da malha, com valor 1 no estofado. Os pés usam o acabamento de alumínio preto. Para ver os acabamentos na cena, use **Material Preview** (a terceira esfera no canto superior direito da **3D Viewport**).

Para consultar a montagem original, abra **sala-360.blend**, um nível acima desta pasta. A sala inclui as câmeras **Foto** e **Panorama**.

## Coringas contemporâneos

O sofá inclui duas almofadas soltas e uma manta com franjas. As três peças têxteis também estão disponíveis separadamente. As mesas de jantar e de centro têm tampos arredondados de nogueira. A decoração inclui os dois vasos de grés, duas pilhas de livros com formatos e capas distintos, uma tigela torneada, uma bandeja, três arranjos vegetais e um abajur cogumelo. Os suportes de estúdio das fotos da manta e da jiboia são cenográficos.

O roteiro `tools/coringas.py` modela e renderiza as peças localmente, reaproveitando os acabamentos de `materiais.blend`. Execute os comandos na raiz do repositório com o Blender 5.2. A primeira execução prepara os arquivos em `blender/.coringas/`. A segunda verifica os ativos, guarda a biblioteca anterior em `blender/biblioteca-antiga/` se a cópia ainda não existir e instala os arquivos preparados. Use `-- --preview` no primeiro comando para gerar estudos. O gerador `tools/biblioteca.py` recria a biblioteca original da sala.

```powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.2/blender.exe'
$script = (Resolve-Path tools/coringas.py).Path
& $blender -b -Y --factory-startup --python-exit-code 1 --python $script
& $blender -b -Y --factory-startup --python-exit-code 1 --python $script -- --publish
```

## Cozinha 360°

Abra **cozinha.png** para ver as peças da cozinha. Em **Móveis**: banqueta alta curva e ilha de travertino com cascata. Em **Produtos Elegance**: armário com portas de giro (perfis de alumínio, vidro fumê, puxadores e LEDs internos, sem a louça). Em **Arquitetura**: torneira, cooktop, forno e coifa. Em **Iluminação**: pendente linear de bronze. Em **Decoração**: louças, vaso com ramos de oliveira, fruteira com limões, tábuas de corte e panela.

O roteiro `tools/cozinha-360.py` monta a cena `blender/cozinha-360.blend` e gera as imagens em `dist/teste-360/`. O armário fica na coleção **Produto Elegance · Portas de giro**, para ser trocado pelo produto real.

```powershell
$blender = 'C:/Program Files/Blender Foundation/Blender 5.2/blender.exe'
$script = (Resolve-Path tools/cozinha-360.py).Path
& $blender -b -Y --factory-startup --python-exit-code 1 --python $script -- --draft          # teste rápido
& $blender -b -Y --factory-startup --python-exit-code 1 --python $script                     # imagens finais
& $blender -b -Y --factory-startup --python-exit-code 1 --python $script -- --only biblioteca # regrava as peças
```
