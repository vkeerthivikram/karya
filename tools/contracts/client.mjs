import { readFileSync } from "node:fs";
import openapiTS, { astToString } from "openapi-typescript";

const spec = JSON.parse(readFileSync(0, "utf8"));
const commands = Object.keys(spec.paths)
  .filter((path) => path.startsWith("/api/do/"))
  .map((path) => JSON.stringify(path.slice("/api/do/".length)));
const types = await openapiTS({ ...spec, paths: {} });
console.log("export type Command =\n  | " + commands.join("\n  | ") + ";");
console.log(astToString(types, { formatOptions: { removeComments: true } }).trim());
