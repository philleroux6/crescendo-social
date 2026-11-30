import { Composition } from 'remotion';
import { Short, Long, dureeS, type PlanS } from './Social';
import plans from './plans.json';

const FPS = 30;

// plans.json est écrit par video.py : une entrée par vidéo à rendre ce jour-là.
export function Racine() {
  return (
    <>
      {Object.entries(plans as unknown as Record<string, PlanS>).map(([id, p]) => (
        <Composition key={id} id={id} component={p.format === 'short' ? Short : Long} defaultProps={{ plan: p }}
          durationInFrames={Math.ceil(dureeS(p) * FPS)} fps={FPS} width={p.format === 'short' ? 1080 : 1920} height={p.format === 'short' ? 1920 : 1080} />
      ))}
    </>
  );
}
