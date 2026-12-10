'use strict';

const doorLines = {
  giro: {
    label: 'Giro', title: 'Portas de giro', scene: 'cozinha', room: 'cozinha',
    alt: 'Cristaleira com porta de giro em alumínio e vidro parcialmente aberta',
    caption: 'Porta de giro aplicada em uma cristaleira.',
    description: 'Abrem para fora do móvel e dão acesso direto ao interior.',
    applications: 'Cristaleiras, vitrines e armários.',
    clearance: 'Considere a área de abertura à frente do móvel.',
  },
  correr: {
    label: 'Correr', title: 'Portas de correr', scene: 'quarto', room: 'quarto1',
    alt: 'Roupeiro com uma porta de correr deslocada para expor o vão esquerdo',
    caption: 'Porta de correr aplicada em um roupeiro.',
    description: 'As folhas deslizam na horizontal sobre trilhos e liberam a área de circulação à frente do móvel.',
    applications: 'Roupeiros, closets e móveis em espaços compactos.',
    clearance: 'Verifique o espaço para os trilhos e qual vão ficará acessível a cada abertura.',
  },
  basculante: {
    label: 'Basculante', title: 'Portas basculantes', scene: 'lavanderia', room: 'lavanderia',
    alt: 'Armário aéreo de lavanderia com porta basculante levantada',
    caption: 'Porta basculante aplicada em um armário aéreo.',
    description: 'A folha se eleva e deixa livre a frente da bancada.',
    applications: 'Armários aéreos de cozinhas, lavanderias e áreas de serviço.',
    clearance: 'Reserve altura para o movimento da folha e considere o alcance do usuário.',
  },
};

function doorImage(line, open = true) {
  return `assets/visita/${line.scene}${open ? '-uso' : ''}.webp`;
}
