// Line diff of two scripts (LCS; the scripts are short). Returns [{t: ' '|'-'|'+', line}] with unchanged runs
// cut to `context` lines around each change.
export function lineDiff(a, b, context = 2) {
  const x = a.split('\n'), y = b.split('\n')
  const n = x.length, m = y.length
  const L = Array.from({ length: n + 1 }, () => new Int32Array(m + 1))
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) L[i][j] = x[i] === y[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1])
  const out = []
  let i = 0, j = 0
  while (i < n || j < m) {
    if (i < n && j < m && x[i] === y[j]) { out.push({ t: ' ', line: x[i] }); i++; j++ }
    else if (i < n && (j >= m || L[i + 1][j] >= L[i][j + 1])) { out.push({ t: '-', line: x[i] }); i++ }   // removals first
    else { out.push({ t: '+', line: y[j] }); j++ }
  }
  const near = out.map((_, k) => out.slice(Math.max(0, k - context), k + context + 1).some((d) => d.t !== ' '))
  const cut = []
  out.forEach((d, k) => { if (near[k]) cut.push(d); else if (cut.at(-1)?.t !== '…') cut.push({ t: '…', line: '' }) })
  return cut
}
