import { requestState, scopeFor } from "./start";

// Match boot.ts exactly. Only consume the promise if the location still matches.
if (!["/login", "/register"].includes(location.pathname)) {
  const scope = scopeFor(location);
  const response = requestState(scope, undefined, true);
  response.catch(() => {});
  window.karyaInitial = { scope, response };
}
