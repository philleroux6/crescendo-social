export type Boite = { x: number; y: number; w: number; h: number } | null;
export const lissage = (u: number) => (u <= 0 ? 0 : u >= 1 ? 1 : u * u * (3 - 2 * u));
