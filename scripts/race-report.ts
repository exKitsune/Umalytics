import { analyzeRace } from '../src/data/analytics.ts';
import { inferCourse } from '../src/data/course-inference.ts';
import type { ReferenceData } from '../src/data/reference.ts';
import { importRaceFile } from './offline-analysis.ts';

export async function raceReport(input: string, reference: ReferenceData) {
  const races = await importRaceFile(input);
  return races.map(race => {
    const courseInference = inferCourse(race, reference);
    return { courseId: race.courseId, distance: race.distance, courseIdentity: race.courseIdentity, distanceEvidence: race.distanceEvidence,
      courseInference, analysis: analyzeRace(race, reference, race.courseId ?? courseInference?.courseId) };
  });
}
