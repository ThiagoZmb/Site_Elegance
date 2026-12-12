# Elegance Alumínio · site

Site estático da Elegance Alumínio (Vila Velha, ES): portas de alumínio para móveis planejados. Tudo que vai ao ar fica em `dist/`.

## Abrir no computador

Dê dois cliques em `abrir-site.bat` (precisa do Node.js) e acesse http://localhost:8000. Os panoramas 360° não abrem direto do arquivo; precisam do servidor.

## O que há no site

| Página | Conteúdo |
|---|---|
| `dist/index.html` | Página inicial e contato |
| `dist/catalogos.html` | Portas de giro, correr e basculante |
| `dist/showroom.html` | Apartamento 3D interativo |
| `dist/teste-360/index.html` | Passeio 360° fotorrealista por 9 ambientes |

## Testes

```bash
node --test tools/test/*.test.mjs
```

## Recompilar o showroom 3D

```bash
cd tools
npm install
npm run build:renderer
```

## Refazer um ambiente do passeio 360°

Cada ambiente tem um script em `tools/` (a sala usa `sala-360-nova.py`). As regras de visual e de fila de render estão em [docs/prompts-360/regras.md](docs/prompts-360/regras.md). Precisa do Blender 5.2; um render final leva cerca de 45 minutos.

```bash
blender -b -Y --factory-startup --python-exit-code 1 --python tools/cozinha-360.py -- --draft
```

Sem `-- --draft`, o script grava a versão final em `dist/teste-360/`.

Os arquivos `blender/*-360*.blend` passam do limite de tamanho do GitHub e ficam só no computador. A sala parte de `blender/sala-360.blend`: guarde uma cópia dele. A origem das texturas e modelos está em [blender/FONTES.md](blender/FONTES.md).
