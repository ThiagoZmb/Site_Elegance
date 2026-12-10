'use strict';

const products = [
  { name: 'Estante Evidence', room: 'sala', position: [4.42, 1.18, 6.0], scene: 'sala',
    description: 'Perfis de alumínio da linha Evidence, da Alternativa Componentes, formam os módulos desta estante. A iluminação integrada pode valorizar os objetos expostos.',
    link: 'outras-linhas' },
  { name: 'Portas de giro', room: 'cozinha', position: [11.2, 1.86, 6.92], scene: 'cozinha',
    description: 'Portas de alumínio e vidro abrem para fora do armário, dando acesso direto à louça. Vale prever espaço livre à frente do móvel.',
    link: 'portas' },
  { name: 'Portas de correr', room: 'quarto1', position: [.96, 1.35, 2.12], scene: 'quarto',
    description: 'As folhas deslizam na horizontal, liberando a passagem entre o roupeiro e a cama. Uma aplicação para quartos e closets.',
    link: 'portas' },
  { name: 'Espelho iluminado', room: 'banheiro1', position: [5.28, 1.64, .49], scene: 'banheiro',
    description: 'A moldura de alumínio integra o espelho à iluminação do banheiro. A mesma solução pode ser aplicada em closets e painéis.',
    link: 'outras-linhas' },
  { name: 'Porta basculante', room: 'lavanderia', position: [13.04, 1.9, 6.78], scene: 'lavanderia',
    description: 'A folha abre para cima. Neste armário aéreo, a abertura facilita o acesso a itens guardados acima da bancada.',
    link: 'portas' },
  { name: 'Painel para projeto especial', room: 'quarto2', position: [13.45, 1.3, 2.08], scene: 'especial',
    description: 'Este painel ilustra uma solução desenvolvida a partir do desenho do móvel, combinando perfis de alumínio, vidro e luz de acordo com o projeto.',
    link: 'projetos-especiais' },
];


const tourOperations = [
  ['Apagar luz da estante', 'Acender luz da estante'],
  ['Abrir porta de giro', 'Fechar porta de giro'],
  ['Deslizar porta', 'Fechar porta'],
  ['Apagar luz do espelho', 'Acender luz do espelho'],
  ['Levantar porta', 'Baixar porta'],
  null,
];
const tourProductStates = products.map(() => false);
const tourProductProgress = products.map(() => 0);

function setTourProductState(index, active, progress = Number(active)) {
  tourProductStates[index] = active;
  tourProductProgress[index] = progress;
  document.dispatchEvent(new CustomEvent('tour:product', { detail: { index, active, progress } }));
}
