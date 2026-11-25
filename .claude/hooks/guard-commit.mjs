// PreToolUse(Bash): block `git commit` while lint, typecheck or the unit tests fail.
// Runs the same make targets as CI, in Docker, only for the folders with pending changes.
// The integration tests need the database and stay out; CI and `make test` run them.
import { input, root, config, run, dockerUp, block, tail } from './lib.mjs';

const data = input();
const cmd = String((data.tool_input || {}).command || '');
if (/\bgit\s+commit\b/.test(cmd)) {
  const dir = root(data);
  const status = run('git', ['status', '--porcelain'], dir).out;
  const changed = new Set(status.split('\n').filter(Boolean).map((l) => l.slice(3).replace(/^"/, '').split('/')[0]));
  const pending = Object.entries(config(dir).folders).filter(([d, f]) => changed.has(d) && f.checks.length);
  if (pending.length) {
    if (!dockerUp(dir)) block('Commit blocked: Docker is not running, and the checks run in Docker. Start Docker Desktop.');
    for (const [d, f] of pending) {
      for (const target of f.checks) {
        const r = run('make', [target], dir);
        if (!r.ok) block(`Commit blocked: \`make ${target}\` fails (${d}/). Fix it first.\n${tail(r.out)}`);
      }
    }
  }
}
