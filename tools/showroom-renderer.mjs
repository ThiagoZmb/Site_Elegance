import {
  ACESFilmicToneMapping, BufferAttribute, BufferGeometry, CanvasTexture, Color, DoubleSide,
  LinearFilter, LinearMipmapLinearFilter, Mesh, MeshBasicMaterial, MeshPhysicalMaterial, OrthographicCamera,
  PerspectiveCamera, PMREMGenerator, Scene, SRGBColorSpace, Texture, Vector3, WebGLRenderer,
  PlaneGeometry, DirectionalLight, HemisphereLight, RepeatWrapping, PCFShadowMap,
} from 'three';
import { veneerCanvas, veneerUV, wardrobeContactCanvas } from '../dist/assets/showroom/roupeiro.mjs';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { applyDetail, classifyFaceDetail, isFloorLine, loadDetailTextures } from './showroom-detail.mjs';

const scratch = new Vector3();
const target = new Vector3();
const triangles = [0, 1, 2, 0, 2, 3];

function surfaceKind(face) {
  if (face.pane) return 'glass';
  if (face.group === 5 || face.group === 6) return 'strip';
  if (face.material === 'espelho') return 'mirror';
  if (face.material === 'metal' || face.hex === '#292724' || face.hex === '#232625') return 'aluminum';
  if (face.hex === '#f7d69d') return 'lamp';
  return 'baked';
}

function orderedCorners(face) {
  const [a, b, c, d] = face.points.map(point => new Vector3(...point));
  const normal = b.clone().sub(a).cross(c.clone().sub(a));
  return normal.dot(scratch.fromArray(face.normal)) >= 0
    ? triangles : a.distanceToSquared(d) < .0000001 ? [2, 1, 0] : [2, 1, 0, 3, 2, 0];
}

function setPixels(image) {
  const texture = new Texture(image);
  texture.colorSpace = SRGBColorSpace;
  texture.magFilter = LinearFilter;
  texture.minFilter = LinearFilter;
  texture.generateMipmaps = false;
  texture.needsUpdate = true;
  return texture;
}

function disposeLivingRoom(model, materials = new Set()) {
  const geometries = new Set();
  const textures = new Set();
  const images = new Set();
  model.traverse(node => {
    if (node.geometry) geometries.add(node.geometry);
    if (node.material) {
      for (const material of [].concat(node.material)) materials.add(material);
    }
  });
  for (const material of materials) {
    for (const value of Object.values(material)) {
      if (value?.isTexture) textures.add(value);
    }
    material.dispose();
  }
  for (const texture of textures) {
    images.add(texture.source.data);
    texture.dispose();
  }
  for (const image of images) image?.close?.();
  for (const geometry of geometries) geometry.dispose();
}

function createContactShadow(source) {
  const image = source ?? document.createElement('canvas');
  if (!source) paintOverviewShadow(image);
  const texture = new CanvasTexture(image);
  texture.colorSpace = SRGBColorSpace;
  const shadow = new Mesh(new PlaneGeometry(21, 15), new MeshBasicMaterial({
    map: texture, transparent: true, depthWrite: false, toneMapped: false,
  }));
  shadow.rotation.x = -Math.PI / 2;
  shadow.position.set(7.2, -.29, 5.18);
  return shadow;
}

function paintOverviewShadow(image) {
  image.width = image.height = 128;
  const ctx = image.getContext('2d');
  const gradient = ctx.createRadialGradient(64, 64, 13, 64, 64, 63);
  gradient.addColorStop(0, '#231d17a8');
  gradient.addColorStop(.66, '#231d175d');
  gradient.addColorStop(1, '#231d1700');
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 128, 128);

}

export function createShowroomRenderer(canvas, context, faces) {
  const renderer = new WebGLRenderer({ canvas, context, antialias: true, alpha: false });
  renderer.outputColorSpace = SRGBColorSpace;
  renderer.toneMapping = ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.02;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = PCFShadowMap;
  const anisotropy = renderer.capabilities.getMaxAnisotropy();

  const scene = new Scene();
  scene.background = new Color('#c4b7a5');
  const room = new RoomEnvironment();
  const generator = new PMREMGenerator(renderer);
  const environment = generator.fromScene(room, .04);
  scene.environment = environment.texture;
  scene.environmentIntensity = .83;
  const window = new Mesh(new PlaneGeometry(2.4, 2), new MeshBasicMaterial({
    color: new Color('#e6f3ff').multiplyScalar(3), side: DoubleSide,
  }));
  window.position.set(5, 1.5, 1);
  window.rotation.y = -Math.PI / 2;
  room.add(window);
  const wardrobeEnvironment = generator.fromScene(room, .025);
  room.remove(window);
  window.geometry.dispose();
  window.material.dispose();
  room.dispose();
  generator.dispose();

  const wood = new CanvasTexture(veneerCanvas());
  wood.colorSpace = SRGBColorSpace;
  wood.wrapS = wood.wrapT = RepeatWrapping;
  wood.anisotropy = anisotropy;
  const roomFill = new HemisphereLight('#edf5ff', '#806956', .65);
  scene.add(roomFill);
  const sun = new DirectionalLight('#fff0dd', 1.45);
  sun.position.set(3.4, 4.7, .95);
  sun.target.position.set(.63, .74, 2.53);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024);
  Object.assign(sun.shadow.camera, { left: -2, right: 2, top: 2, bottom: -2, near: .3, far: 8 });
  sun.shadow.normalBias = .018;
  sun.shadow.bias = -.00025;
  scene.add(sun, sun.target);
  const contact = createContactShadow(wardrobeContactCanvas());
  contact.scale.set(1.26 / 21, 2.43 / 15, 1);
  contact.position.set(.64, .012, 2.53);
  scene.add(contact);

  const shadow = createContactShadow();
  scene.add(shadow);
  const perspective = new PerspectiveCamera(60, 1, .065, 60);
  const overview = new OrthographicCamera(-9, 9, 6, -6, .065, 60);

  const batches = new Map();
  for (const [index, face] of faces.entries()) {
    const kind = face.wardrobe && face.material === 'madeira' ? 'veneer' : surfaceKind(face);
    const detail = kind === 'baked' ? classifyFaceDetail(face) : null;
    const floorLine = isFloorLine(face);
    // The driver sorts the individual glass panes during the transmission pass.
    const finish = kind === 'aluminum' || kind === 'mirror' || kind === 'glass' || kind === 'veneer' ? face.hex : '';
    const key = kind === 'glass' ? `glass-${index}` : `${face.group}-${kind}-${finish}-${face.living}-${detail}-${floorLine}`;
    if (!batches.has(key)) batches.set(key, {
      kind, finish, detail, floorLine, group: face.group, wardrobe: face.wardrobe, living: face.living, corners: [],
    });
    for (const corner of orderedCorners(face)) batches.get(key).corners.push({ face, index, corner });
  }

  const meshes = [];
  const textured = [];
  const materials = {};
  const materialFor = (patch) => {
    const { kind, group, finish, wardrobe, detail } = patch;
    const key = `${kind}-${kind === 'strip' ? group : 0}-${finish}-${wardrobe && kind === 'glass' ? 'roupeiro' : ''}-${detail}`;
    if (materials[key]) return materials[key];
    if (kind === 'glass') {
      const clear = finish === '#aebcb6';
      materials[key] = new MeshPhysicalMaterial({
        color: wardrobe ? '#d6e4d9' : clear ? '#e8efe9' : '#b59b83', transmission: wardrobe ? .94 : clear ? .97 : .79, roughness: wardrobe ? .075 : clear ? .08 : .16, thickness: wardrobe ? .004 : .012,
        ior: 1.48, attenuationColor: clear ? '#d8e8df' : '#9c8067', attenuationDistance: .56,
        side: DoubleSide, envMap: wardrobe ? wardrobeEnvironment.texture : null, envMapIntensity: wardrobe ? 1.05 : .74,
      });
    } else if (kind === 'veneer') {
      materials[key] = new MeshPhysicalMaterial({
        color: finish, map: wood, roughness: .62, clearcoat: .06,
        envMapIntensity: .55, side: DoubleSide,
      });
    } else if (kind === 'aluminum') {
      materials[key] = new MeshPhysicalMaterial({
        color: finish || '#34302b', metalness: .79, roughness: .32, clearcoat: .17,
        clearcoatRoughness: .34, envMapIntensity: 1.0, side: DoubleSide,
      });
    } else if (kind === 'mirror') {
      materials[key] = new MeshPhysicalMaterial({
        color: finish || '#b9bdb8', metalness: 1, roughness: .09, side: DoubleSide, envMapIntensity: .91,
      });
    } else if (kind === 'lamp' || kind === 'strip') {
      materials[key] = new MeshBasicMaterial({ color: '#ffe2ad', toneMapped: false, side: DoubleSide });
    } else {
      materials[key] = new MeshBasicMaterial({ vertexColors: true, toneMapped: false, side: DoubleSide });
      textured.push(materials[key]);
    }
    return materials[key];
  };
  for (const patch of batches.values()) {
    const { corners, group } = patch;
    const vertices = new Float32Array(corners.length * 3);
    const normals = new Float32Array(vertices.length);
    const colors = new Float32Array(vertices.length);
    const uvs = new Float32Array(corners.length * 2);
    for (const [i, { face, corner }] of corners.entries()) {
      vertices.set(face.points[corner],i*3);
      normals.set(face.smoothNormals?.[corner] ?? face.normal,i*3);
      if (patch.kind === 'veneer') uvs.set(veneerUV(face.points[corner], face.normal), i*2);
      const tint = new Color().setRGB(...face.tint, SRGBColorSpace);
      colors.set(tint.toArray(),i*3);
    }
    const geometry = new BufferGeometry();
    geometry.setAttribute('position',new BufferAttribute(vertices,3));
    geometry.setAttribute('normal',new BufferAttribute(normals,3));
    geometry.setAttribute('color',new BufferAttribute(colors,3));
    geometry.setAttribute('uv',new BufferAttribute(uvs,2));
    if (patch.detail) geometry.setAttribute('atlasBounds', new BufferAttribute(new Float32Array(corners.length * 4), 4));
    const mesh = new Mesh(geometry,materialFor(patch));
    mesh.castShadow = mesh.receiveShadow = patch.kind === 'veneer';
    if (group >= 2 && group <= 4) mesh.frustumCulled = false;
    if (patch.kind === 'glass') {
      geometry.computeBoundingSphere();
      const center = geometry.boundingSphere.center.clone();
      mesh.position.copy(center);
      geometry.translate(-center.x,-center.y,-center.z);
      patch.center = center;
    }
    scene.add(mesh);
    meshes.push({ ...patch, mesh });
  }

  let textures;
  let layouts;
  let renderMode;
  let lastPose;
  let livingRoom;
  let livingRoomLoad;
  let detailTextures;
  let detailLoad;
  let disposed = false;
  const tallNodes = [];
  const ledMaterials = new Map();
  const livingDetailMaterials = new Map();
  let previousWidth = 0;
  let previousHeight = 0;
  let previousRatio = 0;

  return {
    async loadDetails() {
      if (disposed || detailTextures) return;
      detailLoad ??= loadDetailTextures(anisotropy);
      try {
        const loaded = await detailLoad;
        if (detailTextures === loaded) return;
        if (disposed) {
          for (const texture of loaded.values()) texture.dispose();
          return;
        }
        detailTextures = loaded;
        for (const { mesh, detail } of meshes) {
          if (detail) applyDetail(mesh.material, detail, loaded.get(detail), true);
        }
        for (const [material, kind] of livingDetailMaterials) applyDetail(material, kind, loaded.get(kind));
        renderMode = undefined;
      } finally {
        detailLoad = undefined;
      }
    },
    async loadLivingRoom(url) {
      if (disposed || livingRoom) return;
      livingRoomLoad ??= (async () => {
        let model;
        try {
          ({ scene: model } = await new GLTFLoader().loadAsync(url));
        } catch (error) {
          if (!disposed) throw new Error(error?.message || `Falha ao carregar ${url}`, { cause: error });
          return;
        }
        if (disposed) {
          disposeLivingRoom(model);
          return;
        }

        model.traverse(node => {
          if (node.name.startsWith('alto_')) tallNodes.push(node);
          if (!node.material) return;
          let led = false;
          for (let parent = node; parent; parent = parent.parent) {
            if (parent.name.startsWith('led_')) {
              led = true;
              break;
            }
          }
          const prepareMaterial = material => {
            if (material.isMeshBasicMaterial) material.toneMapped = false;
            if (material.map && !material.map.isCompressedTexture) {
              material.map.generateMipmaps = true;
              material.map.minFilter = LinearMipmapLinearFilter;
              material.map.anisotropy = anisotropy;
              material.map.needsUpdate = true;
            }
            const detail = /^luz-\d+_(wood|fabric|stone)$/.exec(material.name)?.[1];
            if (detail && !livingDetailMaterials.has(material)) {
              livingDetailMaterials.set(material, detail);
              if (detailTextures) applyDetail(material, detail, detailTextures.get(detail));
            }
            if (!led) return material;
            if (!ledMaterials.has(material)) {
              const strip = material.clone();
              const color = strip.isMeshBasicMaterial ? strip.color : strip.emissive;
              if (!color) return material;
              ledMaterials.set(material, { strip, color, fullColor: color.clone() });
            }
            return ledMaterials.get(material).strip;
          };
          node.material = Array.isArray(node.material)
            ? node.material.map(prepareMaterial) : prepareMaterial(node.material);
        });
        scene.add(model);
        livingRoom = model;
        for (const { mesh, living } of meshes) {
          if (living) mesh.visible = false;
        }
        renderMode = lastPose = undefined;
      })();
      try {
        await livingRoomLoad;
      } finally {
        livingRoomLoad = undefined;
      }
    },
    setAtlas(atlas) {
      textures?.forEach(texture => texture.dispose());
      textures = [setPixels(atlas.exterior), setPixels(atlas.interior)];
      layouts = [atlas.plan, atlas.walk];
      renderMode = undefined;
    },
    draw({ view, width, height, ratio, poses, mechanicalPose, emission }) {
      if (width !== previousWidth || height !== previousHeight || ratio !== previousRatio) {
        renderer.setPixelRatio(ratio);
        renderer.setSize(width,height,false);
        previousWidth = width;
        previousHeight = height;
        previousRatio = ratio;
      }
      const { inside, eye, up, forward, scale } = view;
      const inBedroom = inside && eye[0] < 4.2 && eye[2] < 4.2;
      sun.visible = roomFill.visible = inBedroom;
      contact.visible = inBedroom;
      if (renderMode !== inside) {
        renderMode = inside;
        for (const material of textured) {
          material.vertexColors = !textures;
          material.map = textures?.[Number(inside)] ?? null;
          material.needsUpdate = true;
        }
        const layout = layouts?.[Number(inside)];
        if (layout) {
          for (const { kind, mesh, corners } of meshes) {
            if (kind !== 'baked') continue;
            const uv = mesh.geometry.getAttribute('uv');
            const bounds = mesh.geometry.getAttribute('atlasBounds');
            corners.forEach(({ index, corner }, i) => {
              const [x, y, w, h] = layout.faces[index];
              uv.setXY(i,
                (x + (corner === 1 || corner === 2 ? w : 0)) / layout.size,
                1 - (y + (corner >= 2 ? h : 0)) / layout.size);
              bounds?.setXYZW(i, (x + w / 2) / layout.size, 1 - (y + h / 2) / layout.size,
                w / 2 / layout.size, h / 2 / layout.size);
            });
            uv.needsUpdate = true;
            if (bounds) bounds.needsUpdate = true;
          }
        }
        shadow.visible = !inside;
        for (const { mesh, group, living, floorLine } of meshes) {
          if (group === 1) mesh.scale.y = inside ? 1 : .34;
          mesh.visible = !(living && livingRoom) && (group !== 7 || inside) && !(floorLine && detailTextures);
        }
        for (const node of tallNodes) node.visible = inside;
      }
      const poseKey = poses.join(',');
      if (lastPose !== poseKey) {
        lastPose = poseKey;
        for (const { color, fullColor } of ledMaterials.values()) {
          color.copy(fullColor).multiplyScalar(emission(5));
        }
        for (const {mesh,group,corners,kind,center} of meshes) {
          if (kind === 'strip') {
            const value = emission(group);
            mesh.material.color.setRGB(value, value*.76, value*.39, SRGBColorSpace);
          }
          if (group < 2 || group > 4) continue;
          const position = mesh.geometry.getAttribute('position');
          const normal = mesh.geometry.getAttribute('normal');
          if (center) mesh.position.fromArray(mechanicalPose(center.toArray(),group));
          const reference = mechanicalPose([0,0,0],group);
          corners.forEach(({face,corner},i) => {
            const [x,y,z] = mechanicalPose(face.points[corner],group);
            position.setXYZ(i,x-(center ? mesh.position.x : 0),y-(center ? mesh.position.y : 0),z-(center ? mesh.position.z : 0));
            const direction = mechanicalPose(face.normal,group);
            normal.setXYZ(i,direction[0]-reference[0],direction[1]-reference[1],direction[2]-reference[2]);
          });
          position.needsUpdate = normal.needsUpdate = true;
        }
      }
      const camera = inside ? perspective : overview;
      camera.position.fromArray(eye);
      camera.up.fromArray(up);
      camera.lookAt(target.fromArray(forward).add(camera.position));
      if (inside) {
        perspective.fov = Math.atan(1 / scale[1]) * 360 / Math.PI;
        perspective.aspect = scale[1] / scale[0];
      } else {
        Object.assign(overview,{ left: -1/scale[0], right: 1/scale[0], top: 1/scale[1], bottom: -1/scale[1] });
      }
      camera.updateProjectionMatrix();
      renderer.render(scene,camera);
    },
    dispose() {
      if (disposed) return;
      disposed = true;
      if (livingRoom) {
        scene.remove(livingRoom);
        disposeLivingRoom(livingRoom, new Set(ledMaterials.keys()));
        livingRoom = undefined;
        tallNodes.length = 0;
        ledMaterials.clear();
      }
      for (const { mesh } of meshes) mesh.geometry.dispose();
      Object.values(materials).forEach(material => material.dispose());
      textures?.forEach(texture => texture.dispose());
      detailTextures?.forEach(texture => texture.dispose());
      environment.dispose();
      wardrobeEnvironment.dispose();
      wood.dispose();
      sun.shadow.dispose();
      contact.geometry.dispose();
      contact.material.map.dispose();
      contact.material.dispose();
      shadow.geometry.dispose();
      shadow.material.map.dispose();
      shadow.material.dispose();
      renderer.dispose();
    },
  };
}
