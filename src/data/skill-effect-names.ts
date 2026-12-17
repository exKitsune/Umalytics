export const effectNames: Readonly<Record<number, string>> = {
  1: 'Speed stat', 2: 'Stamina stat', 3: 'Power stat', 4: 'Guts stat', 5: 'Wit stat',
  6: 'Runaway', 8: 'Vision', 9: 'HP recovery', 10: 'Start-delay multiplier',
  13: 'Rushed timer reset', 14: 'Start-delay override',
  21: 'Current speed', 22: 'Current speed · coast',
  27: 'Target speed', 28: 'Lane speed', 29: 'Rushed chance', 31: 'Acceleration', 32: 'All five stats',
  35: 'Lane change', 37: 'Random gold activation', 42: 'Duration multiplier',
  501: 'Carnival legacy bonus', 502: 'Carnival status bonus', 503: 'Carnival motivation bonus',
};

export function effectName(type: number, value: number, usage: number): string {
  if (type === 9) {
    if (usage === 8 || usage === 9) return 'HP change';
    if (value < 0) return 'HP cost';
  }
  return effectNames[type] ?? `Effect ${type}`;
}
