// Shared by the project hooks. The per-folder facts (services, checks, test layout, migration
// triggers) come from project.json, written by /project: the hooks themselves know no stack.
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';

export function input() {
  try {
    return JSON.parse(fs.readFileSync(0, 'utf8') || '{}');
  } catch {
    return {};
  }
}

export const root = (data) => process.env.CLAUDE_PROJECT_DIR || data.cwd || process.cwd();

export function config(dir) {
  return JSON.parse(fs.readFileSync(path.join(dir, '.claude', 'hooks', 'project.json'), 'utf8'));
}

// The edited file relative to the project root, with forward slashes, or '' when outside it.
export function relative(dir, file) {
  if (!file) return '';
  const rel = path.relative(dir, path.resolve(dir, file)).split(path.sep).join('/');
  return rel.startsWith('..') ? '' : rel;
}

// `**/` matches any depth (or none), `*` anything but a slash.
export function glob(pattern) {
  const re = pattern
    .split(/(\*\*\/|\*)/)
    .map((part) => (part === '**/' ? '(?:.*/)?' : part === '*' ? '[^/]*' : part.replace(/[.+?^${}()|[\]\\]/g, '\\$&')))
    .join('');
  return new RegExp(`^${re}$`);
}

export function run(cmd, args, cwd) {
  const r = spawnSync(cmd, args, { cwd, encoding: 'utf8', env: { ...process.env, CI: '1' }, shell: process.platform === 'win32', windowsHide: true });
  return { ok: r.status === 0, out: `${r.stdout || ''}${r.stderr || ''}${r.error ? r.error.message : ''}` };
}

export const dockerUp = (cwd) => run('docker', ['info'], cwd).ok;

// Exit 2 feeds the message back to Claude.
export function block(message) {
  process.stderr.write(`${message}\n`);
  process.exit(2);
}

export const tail = (text) => text.slice(-2500);
