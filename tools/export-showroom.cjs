const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('dist/showroom.js', 'utf8');
const boundary = source.indexOf('const byId =');
if (boundary < 0) throw new Error('Model geometry boundary missing');
const furniture = 'dist/assets/showroom/mobiliario.js';
const importedModel = fs.existsSync(furniture) && !process.argv.includes('--somente-arquitetura') ? fs.readFileSync(furniture, 'utf8') : '';
const data = vm.runInNewContext(importedModel + source.slice(0, boundary) +
  ';makeApartment(); JSON.stringify({faces, palette, roomFloors});');
fs.writeFileSync(process.argv[2], data);
