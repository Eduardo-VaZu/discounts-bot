// PreToolUse(Bash): dependencies are installed inside the images, never on the host.
// A package manager run on the host writes a lockfile from another platform, or a phantom
// manifest at the root; `make add-<folder> pkg=<name>` updates the manifest and the lockfile
// in a container and rebuilds the image.
import { input, root, config, block } from './lib.mjs';

const data = input();
const cmd = String((data.tool_input || {}).command || '');
// Inside a container is where installs belong.
if (!/\bdocker\s+compose\s+(?:run|exec)\b/.test(cmd)) {
  const matching = Object.entries(config(root(data)).folders)
    .filter(([, folder]) => folder.install && new RegExp(folder.install.pattern).test(cmd));
  if (matching.length) {
    // The folder the command names (cd frontend && pnpm add x), else the first that matches.
    const [dir, folder] = matching.find(([d]) => new RegExp(`(?:^|[\\s/'"])${d}\\b`).test(cmd)) || matching[0];
    block(`Blocked: dependencies of ${dir}/ are installed in its container, not on the host. Use \`make ${folder.install.target} pkg=<name>\`, or \`make lock\` after editing the manifest by hand.`);
  }
}
