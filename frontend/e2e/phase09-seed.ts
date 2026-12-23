// TEST-ONLY seed of the PHASE_09 dispatch permissions and a synthetic dispatch world (09.5 part A).
//
// No migration seeds a PHASE_09 permission: in the product every call answers 403 and page 27 shows the no-access state.
// `seedPermissions9` calls backend `tests/phase09_world.seed_permissions`, which reads the planned roles from the contract
// fragment. It cannot reach a real system: the helper refuses unless ALEEKHAN_ENV is "test" AND the database is named test_*,
// it lives in the test package, and it is started here from a console, never through the API. The E2E server itself runs with
// ALEEKHAN_ENV=dev, so only this one short process gets the test environment, and only on a throw-away test_* database.
// Every value is SYNTHETIC «محیط آزمایشی — داده ساختگی».
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

const backendDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../backend");

/** Runs Python in `manage.py shell` and returns the JSON after `<tag>:`. */
export function shell9(code: string, tag: string, env: NodeJS.ProcessEnv = process.env): unknown {
  const python = process.env.E2E_PYTHON;
  if (!python) throw new Error("E2E_PYTHON not set (run through scripts/e2e.sh)");
  const r = spawnSync(python, ["manage.py", "shell", "-c", code], { cwd: backendDir, encoding: "utf8", env });
  if (r.status !== 0) throw new Error(`${tag} failed (exit ${String(r.status)}): ${r.stderr.slice(-1500)}`);
  const line = r.stdout.split(/\r?\n/).find((l) => l.startsWith(`${tag}:`));
  if (!line) throw new Error(`${tag} printed no result`);
  return JSON.parse(line.slice(tag.length + 1));
}

export function seedPermissions9(): void {
  if (!(process.env.PGDATABASE ?? "").startsWith("test_")) throw new Error("page 27 needs a throw-away database named test_* (set E2E_DB=test_...): its permission seed refuses any other");
  shell9(`
from platform_core.dispatch.commands import PERMISSION
from platform_core.identity.models import Permission
from platform_core.tests.phase09_world import seed_permissions
assert not Permission.objects.filter(action__in=set(PERMISSION.values())).exists(), "a PHASE_09 permission is seeded already"
seed_permissions()
print('P9PERM:{"ok": true}')
`, "P9PERM", { ...process.env, ALEEKHAN_ENV: "test" });
}

/** Python: three shipments of one customer in the states part A knows, with their sales issues, and two locations. */
export const fidelity9Py = `
from platform_core.devtools import phase09_factories as f9
l9 = f9.order_lines(3)
f9.location(code="SYN-FG-1"); f9.location(code="SYN-FG-Q", kind="QUARANTINE")
f9.cancel(f9.shipment_for(l9[0], 2))
f9.shipment_for(l9[1], 7)
f9.match(f9.shipment_for(l9[2], 3), [f9.document_for(l9[2], 10)])
`;
