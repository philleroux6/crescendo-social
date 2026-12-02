// Gus, la mascotte de Crescendo (choix de Philippe le 2 déc. 2026 : proposition A, « plus réaliste et 3D »).
// SOURCE DE VÉRITÉ du personnage : mêmes volumes et couleurs partout ; seules l'expression et la pose changent.
// creerGus(racine) → { gus, poser({expr, bras, ag, ad, tel, x, y, rotY, teteZ, teteX, rebond, vibre}) }
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';

export function creerGus(racine) {
  // Matières
  const mat = (c, rough = 0.6, extra = {}) => new THREE.MeshPhysicalMaterial({ color: c, roughness: rough, ...extra });
  const PEAU = mat('#E9B48F', 0.55, { sheen: 0.4, sheenColor: new THREE.Color('#ffcfb0'), clearcoat: 0.05 });
  const TUQUE = mat('#F26B1D', 0.95, { sheen: 1, sheenRoughness: 0.8, sheenColor: new THREE.Color('#ffb07a') });
  const VESTE = mat('#1E3A5F', 0.85, { sheen: 0.5, sheenColor: new THREE.Color('#5b7fa8') });
  const BANDE = mat('#0EA5E9', 0.5);
  const PANTALON = mat('#6B7280', 0.9);
  const BOTTE = mat('#4A3020', 0.45, { clearcoat: 0.4 });
  const CUIR = mat('#8B5A2B', 0.6);
  const JAUNE = mat('#FACC15', 0.35, { clearcoat: 0.6 });
  const POIL = mat('#5A3A22', 0.9);
  const BLANC = mat('#ffffff', 0.25, { clearcoat: 0.8 });
  const NOIR = mat('#141414', 0.2, { clearcoat: 1 });
  const BOUCHE = mat('#6B1E1E', 0.6);
  const METAL = mat('#B8BDC4', 0.25, { metalness: 0.9 });

  const add = (g, m, p = [0, 0, 0], parent = racine, s = [1, 1, 1], rot = [0, 0, 0]) => {
    const o = new THREE.Mesh(g, m); o.position.set(...p); o.scale.set(...s); o.rotation.set(...rot);
    o.castShadow = true; o.receiveShadow = true; parent.add(o); return o;
  };
  const capsule = (rad, len) => new THREE.CapsuleGeometry(rad, len, 12, 32);
  const sphere = (rad) => new THREE.SphereGeometry(rad, 64, 48);

  const gus = new THREE.Group(); racine.add(gus);

  // Jambes, bottes
  for (const x of [-0.2, 0.2]) {
    add(capsule(0.17, 0.55), PANTALON, [x, 0.55, 0], gus);
    add(new RoundedBoxGeometry(0.34, 0.2, 0.5, 4, 0.08), BOTTE, [x, 0.1, 0.07], gus);
  }
  // Corps : veste bombée
  add(sphere(0.62), VESTE, [0, 1.38, 0], gus, [1, 0.95, 0.78]);
  add(capsule(0.5, 0.35), VESTE, [0, 1.15, 0], gus, [1.1, 1, 0.82]);
  add(new RoundedBoxGeometry(0.1, 0.95, 0.06, 3, 0.03), BANDE, [0, 1.3, 0.47], gus, [1, 1, 1], [-0.08, 0, 0]);
  // Col
  add(new THREE.TorusGeometry(0.3, 0.07, 16, 48), VESTE, [0, 1.92, 0.02], gus, [1, 1, 0.8], [Math.PI / 2, 0, 0]);
  // Ceinture à outils
  add(new THREE.TorusGeometry(0.6, 0.07, 16, 64), CUIR, [0, 0.95, 0], gus, [1, 1, 0.8], [Math.PI / 2, 0, 0]);
  add(new RoundedBoxGeometry(0.2, 0.26, 0.12, 3, 0.04), CUIR, [-0.42, 0.86, 0.36], gus, [1, 1, 1], [0, 0.5, 0]);
  add(new RoundedBoxGeometry(0.22, 0.22, 0.12, 4, 0.06), JAUNE, [0.43, 0.88, 0.35], gus, [1, 1, 1], [0, -0.5, 0]);
  add(new THREE.CylinderGeometry(0.06, 0.06, 0.13, 24), NOIR, [0.46, 0.88, 0.39], gus, [1, 1, 1], [Math.PI / 2, 0, -0.5]);
  add(new THREE.CylinderGeometry(0.02, 0.02, 0.4, 12), METAL, [-0.5, 1.05, 0.3], gus);

  // Bras (pivot à l'épaule)
  const POSES = { repos: [0.15, -0.15], salut: [0.15, -2.4], choc: [2.5, -2.5], pouce: [0.6, -1.2], tel: [0.15, -2.0], tete: [2.2, -2.2] };
  function bras(x, pouce) {
    const pivot = new THREE.Group(); pivot.position.set(x * 0.86, 1.74, 0); gus.add(pivot);
    add(sphere(0.17), VESTE, [0, 0, 0], pivot);
    add(capsule(0.14, 0.62), VESTE, [0, -0.38, 0], pivot);
    add(sphere(0.15), PEAU, [0, -0.82, 0.02], pivot, [1, 1.05, 0.9]);
    const p = pouce ? add(capsule(0.045, 0.1), PEAU, [0, -0.72, 0.1], pivot, [1, 1, 1], [0.3, 0, 0]) : null;
    return { pivot, pouce: p };
  }
  const BG = bras(-0.66, false), BD = bras(0.66, true);
  // Téléphone (dans la main droite)
  const tel = new THREE.Group(); tel.position.set(0, -0.86, 0.14); BD.pivot.add(tel);
  add(new RoundedBoxGeometry(0.2, 0.38, 0.05, 4, 0.04), NOIR, [0, 0, 0], tel);
  add(new RoundedBoxGeometry(0.17, 0.32, 0.01, 2, 0.01), mat('#38BDF8', 0.2, { emissive: new THREE.Color('#0EA5E9'), emissiveIntensity: 0.8 }), [0, 0, 0.03], tel);

  // Tête
  add(capsule(0.2, 0.15), PEAU, [0, 2.0, 0], gus);
  const tete = new THREE.Group(); tete.position.set(0, 2.42, 0.02); gus.add(tete);
  add(sphere(0.5), PEAU, [0, 0, 0], tete, [1, 1.05, 0.95]);
  for (const x of [-0.5, 0.5]) add(sphere(0.12), PEAU, [x, -0.02, -0.02], tete, [0.6, 1, 0.8]);
  add(sphere(0.12), PEAU, [0, -0.04, 0.48], tete, [1.1, 0.95, 1]);                       // nez
  for (const x of [-0.26, 0.26]) add(sphere(0.1), mat('#F0A08A', 0.7), [x, -0.12, 0.38], tete, [1, 0.7, 0.5]);
  for (const s of [-1, 1]) add(capsule(0.06, 0.2), POIL, [s * 0.12, -0.17, 0.46], tete, [1, 1, 0.8], [0, 0, s * 1.2]);
  // Un visage par expression (on affiche le bon)
  const EXPRS = { content: { y: 1, s: 0, b: 'sourire' }, choque: { y: 1.35, s: 0.035, b: 'o' },
                  rire: { y: 0.25, s: -0.02, b: 'rire' }, decu: { y: 0.85, s: -0.06, b: 'plat' } };
  const visages = {};
  for (const [nom, E] of Object.entries(EXPRS)) {
    const v = new THREE.Group(); tete.add(v); visages[nom] = v;
    for (const x of [-0.17, 0.17]) {
      add(sphere(0.085), BLANC, [x, 0.1, 0.42], v, [1, E.y, 0.6]);
      if (E.y > 0.5) add(sphere(0.045), NOIR, [x + 0.01, 0.09, 0.47], v, [1, E.y, 0.6]);
      add(capsule(0.03, 0.12), POIL, [x, 0.26 + E.s, 0.45], v, [1, 1, 1], [0, 0, Math.PI / 2 + (x < 0 ? 1 : -1) * (E.s < 0 ? -0.35 : 0.1)]);
    }
    if (E.b === 'sourire') add(new THREE.TorusGeometry(0.1, 0.022, 12, 32, Math.PI), BOUCHE, [0, -0.27, 0.43], v, [1, 1, 1], [0, 0, Math.PI]);
    if (E.b === 'rire') add(sphere(0.11), BOUCHE, [0, -0.3, 0.41], v, [1.2, 0.8, 0.5]);
    if (E.b === 'o') add(sphere(0.07), BOUCHE, [0, -0.31, 0.43], v, [1, 1.3, 0.5]);
    if (E.b === 'plat') add(capsule(0.02, 0.12), BOUCHE, [0, -0.29, 0.44], v, [1, 1, 1], [0, 0, Math.PI / 2]);
  }
  add(sphere(0.53), TUQUE, [0, 0.2, -0.02], tete, [1, 0.85, 1]).geometry =
    new THREE.SphereGeometry(0.53, 64, 32, 0, Math.PI * 2, 0, Math.PI / 2);
  add(new THREE.TorusGeometry(0.5, 0.09, 20, 64), TUQUE, [0, 0.22, -0.02], tete, [1, 1, 0.98], [Math.PI / 2, 0, 0]);
  const pompon = add(sphere(0.14), TUQUE, [0, 0.69, -0.02], tete);

  const poser = ({ expr = 'content', bras: b = 'repos', ag, ad, tel: avecTel = false, x = 0, y = 0, rotY = -0.25,
                    teteZ = 0.04, teteX = 0, rebond = 0, vibre = 0 } = {}) => {
    const [pg, pd] = POSES[b] || POSES.repos;
    BG.pivot.rotation.z = -(ag ?? pg); BD.pivot.rotation.z = -(ad ?? pd);
    BD.pouce.visible = b === 'pouce';
    tel.visible = avecTel; tel.rotation.z = vibre;
    for (const [n, v] of Object.entries(visages)) v.visible = n === expr;
    tete.rotation.set(teteX, 0, teteZ);
    gus.position.set(x, y + rebond, 0); gus.rotation.y = rotY;
    pompon.position.y = 0.69 + Math.max(0, rebond) * 0.15;
  };
  return { gus, poser };
}
