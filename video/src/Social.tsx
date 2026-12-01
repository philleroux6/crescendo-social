// Vidéos des réseaux de Crescendo. Copie de crescendo-video/src/Social.tsx (dépôt ClaudeCode) ;
// ici le plan vient de video.py (script Gemini → voix → minutage Whisper → src/plans.json).
//   Short : 1080×1920, montage nerveux, sous-titres 1-3 mots, visuel qui change à chaque phrase.
//   Long  : 1920×1080, chapitres, vrais écrans du CRM, sous-titres en bas.
import { AbsoluteFill, Audio, Easing, Img, Sequence, interpolate, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { loadFont as chargerTitre } from '@remotion/google-fonts/BricolageGrotesque';
import { loadFont as chargerTexte } from '@remotion/google-fonts/Inter';
import { lissage, type Boite } from './outils';

const { fontFamily: TITRE } = chargerTitre('normal', { weights: ['600', '800'], subsets: ['latin'] });
const { fontFamily: TEXTE } = chargerTexte('normal', { weights: ['500', '700'], subsets: ['latin'] });

const ENCRE = '#0B0F15', BLEU = '#0EA5E9', BLEU_VIF = '#38BDF8', BLEU_FONCE = '#0369A1', ROUGE = '#F87171', GRIS = '#94A3B8';

type Mot = { mot: string; debut: number; fin: number };
type Ligne = { debut: number; fin: number; texte: string; mots: Mot[] };
type Visuel =
  | { t: 'accroche'; texte: string }
  | { t: 'chiffre'; de: number; a: number; prefixe?: string; suffixe?: string; decimales?: number; etiquette?: string }
  | { t: 'ecran'; ecran: string; cible: string | null }
  | { t: 'liste'; items: string[] }
  | { t: 'chapitre'; n: number; titre: string }
  | { t: 'fin'; titre: string; lien: string };
type SceneS = { audio: string | null; duree: number; v: Visuel; sousTitres: Ligne[] };
export type PlanS = { id: string; format: 'short' | 'long'; titre: string; marche: string; ext?: string; ecrans: Record<string, { h: number; cibles: Record<string, Boite> }>; scenes: SceneS[] };

const REGLAGES = {
  short: { depart: 0.15, pause: 0.12, fin: 1.8 },
  long: { depart: 0.4, pause: 0.45, fin: 3 },
};
function debutsDe(plan: PlanS) {
  const r = REGLAGES[plan.format];
  const d: number[] = [];
  let acc = r.depart;
  for (const s of plan.scenes) { d.push(acc); acc += s.duree + r.pause; }
  return { debuts: d, total: acc + r.fin };
}
export const dureeS = (plan: PlanS) => debutsDe(plan).total;

const pince = { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' } as const;

// ---------- Visuels ----------

/** Texte avec *mots surlignés* (un trait bleu qui se dessine derrière). */
function Surligne({ texte, local, taille, couleur = '#fff' }: { texte: string; local: number; taille: number; couleur?: string }) {
  return (
    <>
      {texte.split('\n').map((ligne, i) => (
        <div key={i} style={{ fontFamily: TITRE, fontWeight: 800, fontSize: taille, lineHeight: 1.05, color: couleur, letterSpacing: -1,
          opacity: interpolate(local, [i * 0.12, i * 0.12 + 0.2], [0, 1], pince),
          transform: `translateY(${interpolate(local, [i * 0.12, i * 0.12 + 0.25], [30, 0], { ...pince, easing: Easing.out(Easing.cubic) })}px)` }}>
          {ligne.split(/(\*[^*]+\*)/).map((bout, j) => {
            if (!bout.startsWith('*')) return <span key={j}>{bout}</span>;
            const u = interpolate(local, [0.35 + i * 0.12, 0.75 + i * 0.12], [0, 1], { ...pince, easing: Easing.out(Easing.cubic) });
            return (
              <span key={j} style={{ position: 'relative', display: 'inline-block', isolation: 'isolate', color: u > 0.5 ? ENCRE : '#fff', padding: '0 0.12em' }}>
                <span style={{ position: 'absolute', left: 0, top: '8%', bottom: '4%', width: `${u * 100}%`, background: BLEU_VIF, borderRadius: 10, zIndex: -1 }} />
                {bout.slice(1, -1)}
              </span>
            );
          })}
        </div>
      ))}
    </>
  );
}

function Chiffre({ v, local, taille }: { v: Extract<Visuel, { t: 'chiffre' }>; local: number; taille: number }) {
  const u = interpolate(local, [0.1, 1.1], [0, 1], { ...pince, easing: Easing.out(Easing.cubic) });
  const val = v.de + (v.a - v.de) * u;
  const txt = val.toLocaleString('en-US', { minimumFractionDigits: v.decimales ?? 0, maximumFractionDigits: v.decimales ?? 0 });
  const rebond = interpolate(local, [1.05, 1.2, 1.4], [1, 1.06, 1], pince);
  return (
    <div style={{ textAlign: 'center', transform: `scale(${rebond})` }}>
      <div style={{ fontFamily: TITRE, fontWeight: 800, fontSize: taille, color: BLEU_VIF, lineHeight: 1, letterSpacing: -4, fontVariantNumeric: 'tabular-nums' }}>
        {v.prefixe}{txt}<span style={{ fontSize: taille * 0.42, color: '#fff', letterSpacing: 0 }}>{v.suffixe}</span>
      </div>
      {v.etiquette && <div style={{ marginTop: taille * 0.12, fontFamily: TEXTE, fontWeight: 700, fontSize: taille * 0.2, color: GRIS, textTransform: 'uppercase', letterSpacing: 4 }}>{v.etiquette}</div>}
    </div>
  );
}

function Liste({ items, local, duree, taille }: { items: string[]; local: number; duree: number; taille: number }) {
  const pas = Math.max(0.35, (duree * 0.85) / items.length);
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: taille * 0.45 }}>
      {items.map((brut, i) => {
        const mauvais = brut.startsWith('!');
        const item = mauvais ? brut.slice(1) : brut;
        const u = interpolate(local, [i * pas, i * pas + 0.3], [0, 1], { ...pince, easing: Easing.out(Easing.back(1.4)) });
        const actif = local >= i * pas && (i === items.length - 1 || local < (i + 1) * pas);
        return (
          <div key={i} style={{ opacity: u, transform: `translateX(${(1 - u) * -60}px)`, fontFamily: TITRE, fontWeight: 800, fontSize: taille,
            color: mauvais ? ROUGE : actif ? '#fff' : 'rgba(255,255,255,.45)', display: 'flex', alignItems: 'center', gap: taille * 0.4 }}>
            <span style={{ width: taille * 0.3, height: taille * 0.3, borderRadius: 99, background: mauvais ? ROUGE : actif ? BLEU_VIF : 'rgba(255,255,255,.25)', flex: 'none' }} />
            {item}
          </div>
        );
      })}
    </div>
  );
}

/** Capture du CRM qui part de la page entière et zoome sur la cible, avec un halo. */
function Ecran({ plan, v, local, W, H }: { plan: PlanS; v: Extract<Visuel, { t: 'ecran' }>; local: number; W: number; H: number }) {
  const e = plan.ecrans[v.ecran];
  const b = v.cible ? e.cibles[v.cible] : null;
  const u = lissage(Math.min(1, local / 1.2));
  const kLarge = W / 1440;
  const kSerre = b ? W / (W > 1200 ? Math.max(760, Math.min(1100, b.w * 1.5)) : Math.max(440, Math.min(760, b.w * 1.25))) : kLarge * (W > 1200 ? 1.12 : 1.6);
  const pousse = 1 + 0.015 * local;   // le plan continue de bouger
  const k = (kLarge + (kSerre - kLarge) * u) * pousse;
  const cx = b ? b.x + b.w / 2 : 720, cy = b ? b.y + b.h / 2 : Math.min(e.h, 900) / 2;
  const vw = W / k, vh = H / k;
  const x0 = Math.min(Math.max(0, cx - vw / 2), Math.max(0, 1440 - vw));
  const y0 = Math.min(Math.max(0, cy - vh / 2), Math.max(0, e.h - vh));
  const halo = b ? interpolate(local, [1.0, 1.4], [0, 1], pince) : 0;
  return (
    <div style={{ position: 'relative', width: W, height: H, borderRadius: 28, overflow: 'hidden', background: '#F8FAFC', boxShadow: '0 40px 100px rgba(0,0,0,.55), 0 0 0 2px rgba(255,255,255,.08)' }}>
      <Img src={staticFile(`${plan.marche}/${v.ecran}.${plan.ext ?? 'png'}`)} style={{ position: 'absolute', left: -x0 * u * k, top: -y0 * u * k, width: 1440 * k, height: e.h * k }} />
      {b && halo > 0 && (
        <div style={{ position: 'absolute', left: (b.x - x0 * u) * k - 12, top: (b.y - y0 * u) * k - 12, width: b.w * k + 24, height: b.h * k + 24, borderRadius: 18,
          border: `6px solid ${BLEU}`, boxShadow: `0 0 0 9999px rgba(11,15,21,${0.35 * halo}), 0 0 40px rgba(14,165,233,.7)`, opacity: halo }} />
      )}
      <div style={{ position: 'absolute', right: 18, top: 18, padding: '8px 16px', borderRadius: 99, background: 'rgba(11,15,21,.8)', color: '#fff', fontFamily: TEXTE, fontWeight: 700, fontSize: W > 1200 ? 20 : 24, letterSpacing: 2 }}>DEMO ACCOUNT</div>
    </div>
  );
}

function Logo({ taille }: { taille: number }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: taille * 0.3 }}>
      <svg width={taille} height={taille} viewBox="0 0 56 56">
        <rect width="56" height="56" rx="13" fill="#1C212B" />
        <polyline points="43,16 13,28 43,40" fill="none" stroke={BLEU} strokeWidth="6" strokeLinejoin="round" strokeLinecap="round" />
      </svg>
      <span style={{ fontFamily: TITRE, fontWeight: 800, fontSize: taille * 0.62, color: '#fff' }}>Crescendo</span>
    </div>
  );
}

function Fin({ v, local, grand }: { v: Extract<Visuel, { t: 'fin' }>; local: number; grand: number }) {
  const u = interpolate(local, [0, 0.4], [0, 1], { ...pince, easing: Easing.out(Easing.cubic) });
  return (
    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: grand * 0.5, opacity: u, transform: `scale(${0.94 + 0.06 * u})`, textAlign: 'center' }}>
      <Logo taille={grand * 0.9} />
      <div style={{ fontFamily: TITRE, fontWeight: 800, fontSize: grand, color: '#fff', lineHeight: 1.05, maxWidth: grand * 9 }}>{v.titre}</div>
      <div style={{ padding: `${grand * 0.22}px ${grand * 0.45}px`, borderRadius: 999, background: BLEU, color: '#fff', fontFamily: TEXTE, fontWeight: 700, fontSize: grand * 0.42 }}>{v.lien}</div>
    </div>
  );
}

function Chapitre({ v, local, total }: { v: Extract<Visuel, { t: 'chapitre' }>; local: number; total: number }) {
  const u = interpolate(local, [0, 0.5], [0, 1], { ...pince, easing: Easing.out(Easing.cubic) });
  return (
    <div style={{ textAlign: 'center' }}>
      <div style={{ fontFamily: TEXTE, fontWeight: 700, fontSize: 34, letterSpacing: 8, color: BLEU_VIF, opacity: u }}>PART {v.n} OF {total}</div>
      <div style={{ width: 520 * u, height: 6, background: BLEU, margin: '28px auto', borderRadius: 3 }} />
      <div style={{ fontFamily: TITRE, fontWeight: 800, fontSize: 128, color: '#fff', lineHeight: 1.02, opacity: u, transform: `translateY(${(1 - u) * 40}px)` }}>{v.titre}</div>
    </div>
  );
}

// ---------- Compositions ----------

function useScene(plan: PlanS) {
  const t = useCurrentFrame() / useVideoConfig().fps;
  const { debuts, total } = debutsDe(plan);
  const sc = Math.max(0, debuts.findLastIndex(d => d <= t));
  return { t, debuts, total, sc, scene: plan.scenes[sc], local: t - debuts[sc] };
}

function Pistes({ plan, debuts }: { plan: PlanS; debuts: number[] }) {
  const { fps } = useVideoConfig();
  return <>{plan.scenes.map((s, n) => !s.audio ? null : (
    <Sequence key={n} from={Math.round(debuts[n] * fps)} durationInFrames={Math.ceil((s.duree + 0.2) * fps)}><Audio src={staticFile(s.audio)} /></Sequence>
  ))}</>;
}

function Fond({ t }: { t: number }) {
  const x = 50 + 18 * Math.sin(t * 0.35), y = 35 + 12 * Math.cos(t * 0.27);
  return (
    <>
      <AbsoluteFill style={{ background: `radial-gradient(circle at ${x}% ${y}%, rgba(14,165,233,.22), transparent 55%), ${ENCRE}` }} />
      <AbsoluteFill style={{ opacity: 0.05, backgroundImage: 'linear-gradient(to right,#fff 1px,transparent 1px),linear-gradient(to bottom,#fff 1px,transparent 1px)', backgroundSize: '80px 80px' }} />
    </>
  );
}

export function Short({ plan }: { plan: PlanS }) {
  const { t, debuts, total, scene, local } = useScene(plan);
  const v = scene.v;
  // Coupe franche : le nouveau visuel arrive un peu trop gros et se pose (+ éclair blanc).
  const entree = interpolate(local, [0, 0.22], [1.12, 1], { ...pince, easing: Easing.out(Easing.cubic) });
  const eclair = interpolate(local, [0, 0.09], [0.35, 0], pince);
  const respire = 1 + 0.02 * local;
  const ligne = scene.sousTitres.find(l => local >= l.debut - 0.04 && local <= l.fin + 0.1) ?? null;
  const pop = ligne ? interpolate(local, [ligne.debut - 0.04, ligne.debut + 0.08], [0.8, 1], { ...pince, easing: Easing.out(Easing.back(2)) }) : 1;
  const estFin = v.t === 'fin';

  return (
    <AbsoluteFill style={{ fontFamily: TEXTE }}>
      <Pistes plan={plan} debuts={debuts} />
      <Fond t={t} />
      <div style={{ position: 'absolute', left: 0, top: 0, height: 10, width: `${(t / total) * 100}%`, background: BLEU }} />

      <div style={{ position: 'absolute', left: 0, right: 0, top: estFin ? 0 : 200, height: estFin ? 1920 : 1080, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '0 70px',
        transform: `scale(${entree * respire})` }}>
        {v.t === 'accroche' && <div style={{ textAlign: 'center' }}><Surligne texte={v.texte} local={local} taille={v.texte.length > 40 ? 104 : 132} /></div>}
        {v.t === 'chiffre' && <Chiffre v={v} local={local} taille={250} />}
        {v.t === 'liste' && <Liste items={v.items} local={local} duree={scene.duree} taille={66} />}
        {v.t === 'ecran' && <Ecran plan={plan} v={v} local={local} W={980} H={1000} />}
        {v.t === 'fin' && <Fin v={v} local={local} grand={104} />}
      </div>

      {ligne && !estFin && (
        <div style={{ position: 'absolute', left: 50, right: 50, top: 1390, display: 'flex', justifyContent: 'center' }}>
          <p style={{ margin: 0, textAlign: 'center', fontFamily: TITRE, fontSize: 108, lineHeight: 1.05, fontWeight: 800, color: '#fff', transform: `scale(${pop})`,
            WebkitTextStroke: '14px #000', paintOrder: 'stroke fill', letterSpacing: -1 }}>
            {ligne.mots.map((m, i) => (
              <span key={i} style={{ color: local >= m.debut - 0.03 && local <= m.fin + 0.06 ? BLEU_VIF : '#fff' }}>{m.mot}{' '}</span>
            ))}
          </p>
        </div>
      )}
      {!estFin && <p style={{ position: 'absolute', bottom: 90, width: '100%', textAlign: 'center', margin: 0, fontFamily: TEXTE, fontWeight: 700, fontSize: 32, color: 'rgba(255,255,255,.55)' }}>crescendoconsultation.ca</p>}
      <AbsoluteFill style={{ background: '#fff', opacity: eclair }} />
    </AbsoluteFill>
  );
}

export function Long({ plan }: { plan: PlanS }) {
  const { t, debuts, total, sc, scene, local } = useScene(plan);
  const v = scene.v;
  const entree = interpolate(local, [0, 0.4], [0, 1], { ...pince, easing: Easing.out(Easing.cubic) });
  const ligne = scene.sousTitres.find(l => local >= l.debut - 0.05 && local <= l.fin + 0.2) ?? null;
  const chap = plan.scenes.slice(0, sc + 1).map(s => s.v).filter(x => x.t === 'chapitre').at(-1) as Extract<Visuel, { t: 'chapitre' }> | undefined;
  const plein = v.t === 'chapitre' || v.t === 'fin';
  const nbChap = plan.scenes.filter(s => s.v.t === 'chapitre').length;
  // Repères des chapitres sur la barre de progression.
  const reperes = plan.scenes.map((s, i) => (s.v.t === 'chapitre' ? debuts[i] / total : null)).filter((x): x is number => x !== null);

  return (
    <AbsoluteFill style={{ fontFamily: TEXTE }}>
      <Pistes plan={plan} debuts={debuts} />
      <Fond t={t} />

      {chap && !plein && (
        <div style={{ position: 'absolute', left: 60, top: 40, display: 'flex', alignItems: 'center', gap: 16, fontFamily: TEXTE, fontWeight: 700, fontSize: 26, color: '#fff' }}>
          <span style={{ background: BLEU, borderRadius: 8, padding: '4px 14px' }}>{chap.n}/{nbChap}</span>{chap.titre}
        </div>
      )}
      {!plein && <div style={{ position: 'absolute', right: 60, top: 34 }}><Logo taille={44} /></div>}

      <div style={{ position: 'absolute', left: 0, right: 0, top: plein ? 0 : 110, height: plein ? 1080 : 790, display: 'flex', alignItems: 'center', justifyContent: 'center',
        opacity: entree, transform: `translateY(${(1 - entree) * 24}px)` }}>
        {v.t === 'accroche' && <div style={{ textAlign: 'center' }}><Surligne texte={v.texte} local={local} taille={96} /></div>}
        {v.t === 'chiffre' && <Chiffre v={v} local={local} taille={240} />}
        {v.t === 'liste' && <Liste items={v.items} local={local} duree={scene.duree} taille={62} />}
        {v.t === 'ecran' && <Ecran plan={plan} v={v} local={local} W={1400} H={780} />}
        {v.t === 'chapitre' && <Chapitre v={v} local={local} total={nbChap} />}
        {v.t === 'fin' && <Fin v={v} local={local} grand={96} />}
      </div>

      {ligne && v.t !== 'chapitre' && (
        <div style={{ position: 'absolute', left: 0, right: 0, bottom: 46, display: 'flex', justifyContent: 'center' }}>
          <p style={{ margin: 0, maxWidth: 1500, textAlign: 'center', fontSize: 42, lineHeight: 1.3, fontWeight: 500, color: '#fff', background: 'rgba(0,0,0,.6)', padding: '10px 26px', borderRadius: 12 }}>
            {ligne.mots.map((m, i) => (
              <span key={i} style={{ color: local >= m.debut - 0.03 && local <= m.fin + 0.06 ? BLEU_VIF : '#fff' }}>{m.mot}{' '}</span>
            ))}
          </p>
        </div>
      )}
      <div style={{ position: 'absolute', left: 0, bottom: 0, height: 8, width: '100%', background: 'rgba(255,255,255,.08)' }}>
        <div style={{ height: '100%', width: `${(t / total) * 100}%`, background: BLEU }} />
        {reperes.map((r, i) => <div key={i} style={{ position: 'absolute', left: `${r * 100}%`, top: 0, width: 4, height: 8, background: ENCRE }} />)}
      </div>
    </AbsoluteFill>
  );
}
