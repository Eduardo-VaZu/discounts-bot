// PostToolUse(Edit|Write): a model edit changes only the code's mapping; the schema changes
// only through a migration. The hook reminds; it never generates one (the migrations skill
// says why: the generated file has to be read).
import { input, root, config, relative, glob, block } from './lib.mjs';

const data = input();
const dir = root(data);
const rel = relative(dir, (data.tool_input || {}).file_path);

for (const [d, folder] of Object.entries(config(dir).folders)) {
  if (!rel.startsWith(`${d}/`)) continue;
  if (folder.migrationTriggers.some((g) => glob(g).test(rel.slice(d.length + 1)))) {
    block(`Reminder (not an error): ${rel} is mapped by the ORM. If the mapped columns changed, follow the migrations skill: \`make migrate\`, then \`make migration-generate name=<DescriptiveName>\`, read the generated file, \`make migrate\`.`);
  }
}
