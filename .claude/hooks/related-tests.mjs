// PostToolUse(Edit|Write): run the unit test that covers the edited file, in its container.
// The test is the file itself when it is one, else the one the folder's layout puts beside it
// (an index file is named after its folder). A pass, no test or Docker not running stays silent.
import fs from 'node:fs';
import path from 'node:path';
import { input, root, config, relative, glob, run, dockerUp, block, tail } from './lib.mjs';

const data = input();
const dir = root(data);
const rel = relative(dir, (data.tool_input || {}).file_path);

for (const [d, folder] of Object.entries(config(dir).folders)) {
  const t = folder.tests;
  if (!t || !rel.startsWith(`${d}/${t.source}`)) continue;
  const inner = rel.slice(d.length + 1);
  if (folder.generated.some((g) => glob(g).test(inner)) || !t.extensions.some((e) => inner.endsWith(e))) break;
  const isTest = t.isTest.some((p) => glob(p).test(path.posix.basename(inner)));
  let test = isTest ? inner : null;
  if (!test) {
    const parent = path.posix.dirname(inner);
    const ext = path.posix.extname(inner);
    let stem = path.posix.basename(inner, ext);
    if (stem === 'index') stem = path.posix.basename(parent);
    test = t.beside
      .map((p) => path.posix.join(parent, p.replace('{stem}', stem)))
      .find((candidate) => fs.existsSync(path.join(dir, d, candidate))) || null;
  }
  if (!test || !dockerUp(dir)) break;
  const r = run('docker', ['compose', 'run', '--rm', '-T', '--no-deps', '--entrypoint', 'sh', folder.service, '-c', t.runFile.replace('{file}', test)], dir);
  if (!r.ok) block(`The unit test of ${rel} fails (${d}/${test}):\n${tail(r.out)}`);
  break;
}
