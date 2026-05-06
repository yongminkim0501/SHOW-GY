export interface MetricSample {
  name: string;
  labels: Record<string, string>;
  value: number;
}

const LINE_RE = /^(?<name>[a-zA-Z_:][a-zA-Z0-9_:]*)(?:\{(?<labels>[^}]*)\})?\s+(?<value>-?[\d.eE+\-]+|NaN|\+Inf|-Inf)\s*(?:#.*)?$/;
const LABEL_RE = /([a-zA-Z_][a-zA-Z0-9_]*)="((?:\\"|[^"])*)"/g;

export function parsePrometheus(text: string): MetricSample[] {
  const samples: MetricSample[] = [];
  for (const rawLine of text.split('\n')) {
    const line = rawLine.trim();
    if (!line || line.startsWith('#')) continue;
    const m = line.match(LINE_RE);
    if (!m || !m.groups) continue;
    const labels: Record<string, string> = {};
    if (m.groups.labels) {
      let lm: RegExpExecArray | null;
      LABEL_RE.lastIndex = 0;
      while ((lm = LABEL_RE.exec(m.groups.labels)) !== null) {
        labels[lm[1]] = lm[2].replace(/\\"/g, '"');
      }
    }
    const v = m.groups.value;
    let value: number;
    if (v === 'NaN') value = NaN;
    else if (v === '+Inf') value = Infinity;
    else if (v === '-Inf') value = -Infinity;
    else value = parseFloat(v);
    samples.push({ name: m.groups.name, labels, value });
  }
  return samples;
}

function labelsMatch(s: MetricSample, filter?: Record<string, string>): boolean {
  if (!filter) return true;
  for (const k of Object.keys(filter)) {
    if (s.labels[k] !== filter[k]) return false;
  }
  return true;
}

export function sumCounter(
  samples: MetricSample[],
  name: string,
  filter?: Record<string, string>,
): number {
  return samples
    .filter((s) => s.name === name && labelsMatch(s, filter))
    .reduce((acc, s) => acc + (Number.isFinite(s.value) ? s.value : 0), 0);
}

/** Prometheus histogram에서 quantile 추정.
 * `<name>_bucket` (le 라벨) 누적분포에서 q에 해당하는 le 찾기.
 * 정확한 quantile은 아니고 bucket 경계 기반 추정. */
export function estimateHistogramQuantile(
  samples: MetricSample[],
  name: string,
  q: number,
  filter?: Record<string, string>,
): number {
  const bucketName = `${name}_bucket`;
  const buckets = samples
    .filter((s) => s.name === bucketName && labelsMatch(s, filter))
    .map((s) => ({ le: s.labels.le, value: s.value }))
    .filter((b) => b.le !== undefined);
  if (buckets.length === 0) return 0;

  const total =
    buckets.find((b) => b.le === '+Inf')?.value ??
    Math.max(...buckets.map((b) => b.value));
  if (total === 0) return 0;

  const target = q * total;
  const sorted = buckets
    .map((b) => ({ le: b.le === '+Inf' ? Infinity : parseFloat(b.le), value: b.value }))
    .sort((a, b) => a.le - b.le);
  for (const b of sorted) {
    if (b.value >= target) {
      return Number.isFinite(b.le) ? b.le : sorted[sorted.length - 2]?.le ?? 0;
    }
  }
  return sorted[sorted.length - 1]?.le ?? 0;
}
