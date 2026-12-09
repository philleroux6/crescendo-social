// Montage d'archives (8 déc. 2026) : le format préféré de Philippe (New York 1930, Lewis Hine),
// rendu chaque nuit sur un nouveau sujet. Photos du domaine public (Wikimedia Commons), Ken Burns,
// grain, texte serif mot par mot, musique épique CC0, projecteur 16 mm. Sans voix.
import React from 'react';
import { AbsoluteFill, Audio, Img, Sequence, interpolate, staticFile, useCurrentFrame } from 'remotion';
import { loadFont } from '@remotion/google-fonts/Newsreader';
import { EASE, Grain, Vignette, ramp } from './fx/Polish';

// Même police sur le Mac et sur GitHub (Linux n'a pas Iowan).
const { fontFamily } = loadFont('normal', { weights: ['400'], subsets: ['latin'] });
loadFont('italic', { weights: ['400'], subsets: ['latin'] });
export const SERIF = `${fontFamily}, Georgia, serif`;
export const PLAN = 96; // 3,2 s par photo
export const FIN = 120;
export type Plan = { img: string; texte: string; de: [number, number, number]; a: [number, number, number] };
export type PropsArchives = { plans: Plan[]; fin: string; question: string; credit: string };
export const dureeArchives = (p: PropsArchives) => p.plans.length * PLAN + FIN;

const Photo: React.FC<{ s: Plan }> = ({ s }) => {
  const f = useCurrentFrame();
  const p = EASE.smooth(Math.min(1, f / (PLAN + 12)));
  const [z, x, y] = s.de.map((v, i) => v + (s.a[i] - v) * p);
  const flick = 0.92 + 0.08 * Math.abs(Math.sin(f * 2.7) * Math.cos(f * 1.3));
  const fondu = interpolate(f, [0, 8, PLAN + 4, PLAN + 12], [0, 1, 1, 0], { extrapolateRight: 'clamp' });
  const mots = s.texte.split(' ');
  return (
    <AbsoluteFill style={{ opacity: fondu }}>
      <Img src={staticFile(s.img)} style={{ position: 'absolute', height: '100%', minWidth: '100%', objectFit: 'cover', left: '50%', top: 0,
        transform: `translateX(-${x * 100}%) scale(${z})`, transformOrigin: `${x * 100}% ${y * 100}%`,
        filter: `grayscale(1) sepia(0.28) contrast(1.12) brightness(${flick})` }} />
      <AbsoluteFill style={{ background: 'linear-gradient(180deg, rgba(0,0,0,0) 45%, rgba(0,0,0,0.78) 100%)' }} />
      <div style={{ position: 'absolute', left: 90, right: 90, top: 1300, fontFamily: SERIF, fontSize: 92, lineHeight: 1.08, color: '#F5EFE3', letterSpacing: '-0.02em', textShadow: '0 4px 24px rgba(0,0,0,0.7)' }}>
        {mots.map((m, i) => { const q = ramp(f, 10 + i * 4, 18, EASE.out); return (
          <span key={i} style={{ display: 'inline-block', marginRight: '0.25em', opacity: q, transform: `translateY(${(1 - q) * 30}px)`, filter: `blur(${(1 - q) * 10}px)` }}>{m}</span>); })}
      </div>
    </AbsoluteFill>
  );
};

const Fin: React.FC<{ p: PropsArchives }> = ({ p }) => {
  const f = useCurrentFrame();
  const a = ramp(f, 6, 26, EASE.out), b = ramp(f, 34, 26, EASE.out), c = ramp(f, 70, 20, EASE.out);
  return (
    <AbsoluteFill style={{ background: '#0c0a08', alignItems: 'center', justifyContent: 'center', textAlign: 'center', fontFamily: SERIF, color: '#F5EFE3' }}>
      <div style={{ fontSize: 100, lineHeight: 1.05, padding: '0 90px', opacity: a, filter: `blur(${(1 - a) * 12}px)` }}>{p.fin}</div>
      <div style={{ marginTop: 60, fontSize: 40, padding: '0 90px', opacity: b * 0.75, fontStyle: 'italic' }}>{p.question}</div>
      <div style={{ position: 'absolute', bottom: 330, left: 90, right: 90, fontSize: 24, opacity: c * 0.45, fontFamily: 'Helvetica, Arial, sans-serif', letterSpacing: 2, textTransform: 'uppercase' }}>{p.credit}</div>
    </AbsoluteFill>
  );
};

export const Archives: React.FC<PropsArchives> = (p) => {
  const total = dureeArchives(p);
  return (
    <AbsoluteFill style={{ background: '#000' }}>
      {p.plans.map((s, i) => <Sequence key={i} from={i * PLAN} durationInFrames={PLAN + 12}><Photo s={s} /></Sequence>)}
      <Sequence from={p.plans.length * PLAN}><Fin p={p} /></Sequence>
      <Grain opacity={0.14} blend="overlay" />
      <Vignette strength={0.6} color="#000" inner={0.4} />
      <Audio src={staticFile('archives-audio/epique.mp3')} volume={(f) => interpolate(f, [0, 20, total - 40, total], [0, 0.9, 0.9, 0], { extrapolateRight: 'clamp' })} />
      <Audio src={staticFile('archives-audio/projecteur.mp3')} volume={0.18} loop />
    </AbsoluteFill>
  );
};
