import {simulationLandmarks} from './effect-sampling';
import type { Race, Runner, RunnerSample } from './types';
import type { CourseReference } from './reference';

export interface CornerPathAnalysis {
  extraDistance: number | null;
  equivalentTime: number | null;
  assessedExtraDistance: number | null;
  assessedEquivalentTime: number | null;
  cornerDistance: number | null;
  assessedCornerDistance: number;
  timedCornerDistance: number;
  coverage: number | null;
  timeCoverage: number | null;
  evidence: 'estimated' | 'unknown';
  detail: string;
}
const help = 'Reference-path comparison against lane 0, using decoded lane × 11.25 m and heading changes from this course’s game path, only within its corner ranges. Adjacent retained samples are interpolated; gaps over 2 s remain unassessed. Seconds divide extra path by recorded actual speed. This is curvature-only extra path, excluding lateral weaving, body clearance, blocking and changed race decisions; it is not causal finish-time loss. The native replay-to-world transform is unverified.';
// Uniform cell boundaries are j * step. Store just the signed curvature.
const cellsCache = new WeakMap<CourseReference, Float64Array | null>();
function interpolate(a: number, b: number, offset: number, length: number) {
  return a + (b - a) * offset / length;
}
const angleDifference = (a: number, b: number) => Math.atan2(Math.sin(a - b), Math.cos(a - b));
function cellsFor(course: CourseReference): Float64Array | null {
  if (cellsCache.has(course)) return cellsCache.get(course)!;
  const path = course.gameGeometry?.path, direction = course.turn === 1 ? -1 : course.turn === 2 ? 1 : null;
  if (!path || path.distance !== course.distance || path.points.length < 4 || direction === null) { cellsCache.set(course, null); return null; }
  const points = path.points, step = course.distance / (points.length - 1), headings: number[] = [];
  for (let i = 0; i < points.length; i++) {
    const a = points[Math.max(0, i - 1)], b = points[Math.min(points.length - 1, i + 1)];
    if (Math.hypot(b[0] - a[0], b[2] - a[2]) < 1e-6) { cellsCache.set(course, null); return null; }
    headings.push(Math.atan2(b[2] - a[2], b[0] - a[0]));
  }
  // Centered tangents reduce rounded-coordinate noise; extrapolate endpoint
  // tangents so a corner starting at the first point does not lose half a cell.
  headings[0] = headings[1] - angleDifference(headings[2], headings[1]);
  headings[headings.length - 1] = headings.at(-2)! + angleDifference(headings.at(-2)!, headings.at(-3)!);
  const cells = new Float64Array(headings.length - 1);
  for (let i = 0; i < cells.length; i++) cells[i] = direction * angleDifference(headings[i + 1], headings[i]) / step;
  // Signed turn integration preserves small reverse bends instead of inflating
  // total turning by taking absolute values of every noisy sample. No heading
  // change outside the declared corner ranges contributes.
  cellsCache.set(course, cells); return cells;
}
function rangesFor(course: CourseReference): { start: number; end: number }[] {
  const ranges = course.corners.map(c => ({ start: Math.max(0, c.start), end: Math.min(course.distance, c.start + c.length) }))
    .filter(c => c.end > c.start).sort((a, b) => a.start - b.start), union: typeof ranges = [];
  for (const range of ranges) { const last = union.at(-1); if (last && range.start <= last.end) last.end = Math.max(last.end, range.end); else union.push({ ...range }); }
  return union;
}
function sampleAt(frame: Race['frames'][number], slot: number, id: string) {
  const sample = frame.runners[slot];
  return sample?.runnerId === id ? sample : frame.runners.find(s => s.runnerId === id);
}
function validLane(s: RunnerSample, maximum: number) {
  return s.lane !== null && Number.isFinite(s.lane) && s.lane >= 0 && s.lane <= maximum;
}
function progressValid(race: Race, runner: Runner, stop: number) {
  const slot = race.runners.indexOf(runner);
  let priorDistance = -Infinity;
  for (let i = 0; i < race.frames.length; i++) {
    const frame = race.frames[i];
    if (frame.time > stop) break;
    const distance = sampleAt(frame, slot, runner.id)?.distance;
    if (distance == null) continue;
    if (!Number.isFinite(distance) || distance < priorDistance) return false;
    priorDistance = distance;
  }
  return true;
}
// Keep the short curved segments separate from the long straight runs.
// The same endpoint interpolation is used for distance and Simpson time.
function addSegment(sum: Float64Array, cells: Float64Array, step: number, lo: number, hi: number,
  a: RunnerSample, b: RunnerSample, length: number, knownSpeed: boolean) {
  const last = Math.min(cells.length, Math.ceil(hi / step) + 1);
  for (let j = Math.max(0, Math.floor(lo / step) - 1); j < last; j++) {
    const left = Math.max(lo, j * step), right = Math.min(hi, (j + 1) * step); if (right <= left) continue;
    const turning = cells[j] * (right - left), l = left - a.distance!, r = right - a.distance!;
    const laneLeft = interpolate(a.lane!, b.lane!, l, length) * 11.25, laneRight = interpolate(a.lane!, b.lane!, r, length) * 11.25;
    sum[0] += (laneLeft + laneRight) / 2 * turning;
    if (knownSpeed) {
      const mid = (left + right) / 2 - a.distance!;
      const ratioLeft = laneLeft / interpolate(a.speed!, b.speed!, l, length);
      const ratioMid = interpolate(a.lane!, b.lane!, mid, length) * 11.25 / interpolate(a.speed!, b.speed!, mid, length);
      const ratioRight = laneRight / interpolate(a.speed!, b.speed!, r, length);
      sum[1] += turning / 6 * (ratioLeft + 4 * ratioMid + ratioRight);
    }
  }
}
function integrateCorners(race: Race, runner: Runner, course: CourseReference, ranges: ReturnType<typeof rangesFor>,
  cells: Float64Array, step: number, maximum: number, stop: number, result: CornerPathAnalysis) {
  const slot = race.runners.indexOf(runner);
  const sum = new Float64Array(2);
  let b = race.frames.length ? sampleAt(race.frames[0], slot, runner.id) : undefined;
  for (let i = 1; i < race.frames.length; i++) {
    const fa = race.frames[i - 1], fb = race.frames[i], a = b, dt = fb.time - fa.time;
    b = sampleAt(fb, slot, runner.id);
    if (fa.time >= stop || dt <= 0 || dt > 2 || !a || !b || a.distance === null || b.distance === null || b.distance <= a.distance || !validLane(a, maximum) || !validLane(b, maximum)) continue;
    const end = Math.min(course.distance, a.distance + (b.distance - a.distance) * Math.min(1, (stop - fa.time) / dt)), start = Math.max(0, a.distance);
    if (end <= start) continue;
    const length = b.distance - a.distance;
    if (end <= ranges[0].start || start >= ranges[ranges.length - 1].end) continue;
    const knownSpeed = a.speed !== null && b.speed !== null && Number.isFinite(a.speed) && Number.isFinite(b.speed) && a.speed > 0 && b.speed > 0;
    for (let r = 0; r < ranges.length; r++) {
      const range = ranges[r];
      if (range.start >= end) break;
      if (range.end <= start) continue;
      const lo = Math.max(start, range.start), hi = Math.min(end, range.end); if (hi <= lo) continue;
      result.assessedCornerDistance += hi - lo; if (knownSpeed) result.timedCornerDistance += hi - lo;
      addSegment(sum, cells, step, lo, hi, a, b, length, knownSpeed);
    }
  }
  return { metres: sum[0], seconds: sum[1] };
}
export function cornerPathFor(race: Race, runner: Runner, course: CourseReference | null): CornerPathAnalysis {
  const result: CornerPathAnalysis = { extraDistance: null, equivalentTime: null, assessedExtraDistance: null, assessedEquivalentTime: null,
    cornerDistance: null, assessedCornerDistance: 0, timedCornerDistance: 0, coverage: null, timeCoverage: null, evidence: 'unknown', detail: help };
  if (!course || race.distance !== course.distance) return { ...result, detail: 'Course identity/distance unavailable. ' + help };
  const ranges = rangesFor(course), total = ranges.reduce((sum, range) => sum + range.end - range.start, 0); result.cornerDistance = total;
  if (total === 0) return { ...result, extraDistance: 0, equivalentTime: 0, assessedExtraDistance: 0, assessedEquivalentTime: 0, coverage: 1, timeCoverage: 1, evidence: 'estimated' };
  const cells = cellsFor(course), maximum = course.laneMax === null ? null : course.laneMax / 10000;
  if (!cells || maximum === null || maximum <= 0) return { ...result, detail: 'Game-path geometry or lane bounds unavailable. ' + help };
  // Geometry cells are uniformly spaced. Bracket the overlapping segment
  // with a guard cell on both sides for floating-point boundary rounding.
  const step = course.distance / cells.length;
  const stop = runner.finishTimeRaw ?? null;
  if (stop === null) return { ...result, detail: 'Recorded simulation finish unavailable. ' + help };
  if (!(simulationLandmarks(race,runner.id)?.progressValid ?? progressValid(race, runner, stop))) return { ...result, detail: 'Runner distance history is invalid or reverses; repeated progress must not duplicate corner coverage. ' + help };
  const { metres, seconds } = integrateCorners(race, runner, course, ranges, cells, step, maximum, stop, result);
  result.coverage = Math.min(1, result.assessedCornerDistance / total); result.timeCoverage = Math.min(1, result.timedCornerDistance / total);
  if (metres < -.01 || seconds < -.001) return { ...result, detail: 'Path winding conflicts with the declared course direction. ' + help };
  result.assessedExtraDistance = result.assessedCornerDistance > 0 ? Math.max(0, metres) : null;
  result.assessedEquivalentTime = result.timedCornerDistance > 0 ? Math.max(0, seconds) : null;
  if (Math.abs(result.assessedCornerDistance - total) < .001) result.extraDistance = result.assessedExtraDistance;
  if (Math.abs(result.timedCornerDistance - total) < .001) result.equivalentTime = result.assessedEquivalentTime;
  result.evidence = result.assessedCornerDistance > 0 ? 'estimated' : 'unknown'; return result;
}
