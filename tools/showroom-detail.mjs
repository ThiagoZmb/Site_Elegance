import { LinearMipmapLinearFilter, RepeatWrapping, SRGBColorSpace, TextureLoader, Vector3 } from 'three';

const woodFloors = new Set(['#c29265', '#cba27a', '#d4c4a9']);
const tileFloors = new Set(['#ddd3bf', '#b7c0b6', '#b6baad', '#d0ccbf']);

export function classifyFaceDetail({ material, hex, group, normal, points }) {
  switch (material) {
    case 'madeira': return 'wood';
    case 'pedra': return 'stone';
    case 'tecido':
    case 'tapete': return 'fabric';
    case undefined: break;
    default: return null;
  }
  if (hex === '#d1c5b2' && (group === 1 || group === 7)) return 'plaster';
  if (group !== 0 || normal[1] < .99 || !points.every(point => Math.abs(point[1] - .005) < .001)) return null;
  if (woodFloors.has(hex)) return 'plank';
  if (tileFloors.has(hex)) return 'tile';
  return null;
}

export function isFloorLine(face) {
  return !face.material && face.group === 0 && ['#ad8968', '#b4afa4'].includes(face.hex)
    && face.points.every(point => point[1] >= .0059 && point[1] <= .0081);
}

// The period is the width of one source image in meters. Strength controls the
// amount of linear-light modulation around the measured RGB mean.
const details = {
  plank: ['WoodFloor051', 2.1, .68, [.3310, .2002, .1142]],
  tile: ['Tiles074', 4.2, .24, [.1618, .1210, .0912]],
  wood: ['Wood049', 1.25, .55, [.2020, .1287, .0774]],
  stone: ['Marble012', 1.45, .66, [.4247, .4306, .4743]],
  fabric: ['Fabric030', .24, .72, [.1114, .1108, .1116]],
  plaster: ['PaintedPlaster017', 1.15, .45, [.5161, .5207, .4945]],
};

export async function loadDetailTextures(anisotropy) {
  const loader = new TextureLoader();
  const textures = new Map();
  try {
    const results = await Promise.allSettled(Object.entries(details).map(async ([kind, [name]]) => {
      const texture = await loader.loadAsync(new URL(`../texturas/${name}.webp`, import.meta.url).href);
      texture.colorSpace = SRGBColorSpace;
      texture.wrapS = texture.wrapT = RepeatWrapping;
      texture.generateMipmaps = true;
      texture.minFilter = LinearMipmapLinearFilter;
      texture.anisotropy = anisotropy;
      textures.set(kind, texture);
    }));
    if (results.some(result => result.status === 'rejected')) {
      const missing = Object.entries(details).filter(([kind]) => !textures.has(kind)).map(([, [name]]) => name);
      throw new Error(`Texturas indisponíveis: ${missing.join(', ')}`);
    }
    return textures;
  } catch (error) {
    for (const texture of textures.values()) texture.dispose();
    throw error;
  }
}

export function applyDetail(material, kind, texture, atlasFace = false) {
  const [, period, strength, mean] = details[kind];
  const clean = { plank: .87, tile: .88, stone: .9, wood: .64, fabric: .45, plaster: .4 }[kind];
  material.customProgramCacheKey = () => `detail-${atlasFace}`;
  material.onBeforeCompile = shader => {
    shader.uniforms.detailMap = { value: texture };
    shader.uniforms.detailMean = { value: new Vector3(...mean) };
    shader.uniforms.detailScale = { value: 1 / period };
    shader.uniforms.detailStrength = { value: strength };
    shader.uniforms.atlasClean = { value: clean };
    const varyings = `
      varying vec3 detailPosition;
      varying vec3 detailNormal;
      ${atlasFace ? 'varying vec4 detailAtlasBounds;' : ''}
    `;
    shader.vertexShader = varyings
      + (atlasFace ? 'attribute vec4 atlasBounds;\n' : '')
      + shader.vertexShader.replace('#include <project_vertex>', `
        detailPosition = (modelMatrix * vec4(transformed, 1.0)).xyz;
        detailNormal = transpose(inverse(mat3(modelMatrix))) * normal;
        ${atlasFace ? 'detailAtlasBounds = atlasBounds;' : ''}
        #include <project_vertex>
      `);
    shader.fragmentShader = varyings + shader.fragmentShader.replace('#include <map_pars_fragment>', `
      #include <map_pars_fragment>
      uniform sampler2D detailMap;
      uniform vec3 detailMean;
      uniform float detailScale;
      uniform float detailStrength;
      uniform float atlasClean;
      ${atlasFace ? `
      #ifdef USE_MAP
      vec3 filteredAtlas(vec2 uv) {
        vec2 inset = min(0.5 / vec2(textureSize(map, 0)), detailAtlasBounds.zw * 0.5);
        vec2 lower = detailAtlasBounds.xy - detailAtlasBounds.zw + inset;
        vec2 upper = detailAtlasBounds.xy + detailAtlasBounds.zw - inset;
        vec2 stepUV = min(detailAtlasBounds.zw * 0.35, 16.0 / vec2(textureSize(map, 0)));
        vec3 average = (
          texture2D(map, clamp(uv + stepUV, lower, upper)).rgb +
          texture2D(map, clamp(uv - stepUV, lower, upper)).rgb +
          texture2D(map, clamp(uv + vec2(stepUV.x, -stepUV.y), lower, upper)).rgb +
          texture2D(map, clamp(uv + vec2(-stepUV.x, stepUV.y), lower, upper)).rgb
        ) * 0.25;
        return mix(texture2D(map, clamp(uv, lower, upper)).rgb, average, atlasClean);
      }
      #endif
      ` : ''}
    `).replace('#include <color_fragment>', `
      #include <color_fragment>
      ${atlasFace ? `
      #ifdef USE_MAP
        diffuseColor.rgb = diffuse * filteredAtlas(vMapUv);
      #endif
      ` : ''}
      vec3 weight = pow(abs(normalize(detailNormal)), vec3(8.0));
      weight /= weight.x + weight.y + weight.z;
      vec3 p = detailPosition * detailScale;
      vec3 albedo = texture2D(detailMap, p.zy).rgb * weight.x
                  + texture2D(detailMap, p.xz).rgb * weight.y
                  + texture2D(detailMap, p.xy).rgb * weight.z;
      diffuseColor.rgb *= mix(vec3(1.0), albedo / detailMean, detailStrength);
    `);
  };
  material.needsUpdate = true;
}
