import { fileURLToPath } from "node:url";
import path from "node:path";

const here = path.dirname(fileURLToPath(import.meta.url));
// Absolute config path so Tailwind works regardless of the process working directory.
export default { plugins: { tailwindcss: { config: path.join(here, "tailwind.config.js") }, autoprefixer: {} } };
