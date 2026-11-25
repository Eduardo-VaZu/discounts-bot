// PreToolUse(Bash): Claude Code's config is edited by the user, by hand.
// permissions.deny covers Edit and Write; this covers the Bash route (sed, echo >, rm, mv...).
// Only a single plain read may name the protected paths.
import { input, block } from './lib.mjs';

const cmd = String((input().tool_input || {}).command || '');
const PROTECTED = /\.claude[\\/]+(?:settings[\w.-]*\.json|hooks(?:[\\/]|\b))/;
const READ_ONLY = /^\s*(?:cat|ls|head|tail|grep|wc|git\s+(?:diff|status|log|show))\b/;
const CHAINED = /[>;&|`]|\$\(/;

if (PROTECTED.test(cmd) && !(READ_ONLY.test(cmd) && !CHAINED.test(cmd))) {
  block('Blocked: .claude/settings*.json and .claude/hooks/ are edited by the user by hand. Only single plain reads are allowed.');
}
