import { Composition } from 'remotion';
import { Short, Long, dureeS, type PlanS } from './Social';
import plans from './plans.json';
import { Archives, dureeArchives, type PropsArchives } from './Archives';

const FPS = 30;

// plans.json est écrit par video.py : une entrée par vidéo à rendre ce jour-là.
export function Racine() {
  return (
    <>
      {Object.entries(plans as unknown as Record<string, PlanS>).map(([id, p]) => (
        <Composition key={id} id={id} component={p.format === 'short' ? Short : Long} defaultProps={{ plan: p }}
          durationInFrames={Math.ceil(dureeS(p) * FPS)} fps={FPS} width={p.format === 'short' ? 1080 : 1920} height={p.format === 'short' ? 1920 : 1080} />
      ))}
      <Composition id="Archives" component={Archives} fps={FPS} width={1080} height={1920} durationInFrames={300}
        defaultProps={{ plans: [], fin: '', question: '', credit: '' } as PropsArchives}
        calculateMetadata={({ props }) => ({ durationInFrames: dureeArchives(props) })} />
    </>
  );
}
