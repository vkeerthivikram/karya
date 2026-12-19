import { requestState, scopeFor } from "./start";
import "./style.css";
import "./features.css";
import "./entrance.css";
import "./workspace.css";
import "./interior.css";
import "./rose.css";
import "./character.css";

// Signed-in visits get the public client configuration with the first
// workspace read. Keep the separate read for sign-in and older API servers.
const scope = scopeFor(location);
const getConfig = () => fetch("/api/config").then((r) => r.json());
const signingIn = ["/login", "/register"].includes(location.pathname);
const initial = async () => {
  const [response, loginConfig] = await Promise.all([
    requestState(scope, undefined, !signingIn),
    signingIn ? getConfig() : undefined,
  ]);
  const body = await response.json();
  const settings = loginConfig ?? body.bootstrap ?? (await getConfig());
  return { response, body, settings };
};
Promise.all([initial(), import("./app")])
  .then(([state, ui]) => ui.mount(state.settings, scope, state))
  .catch(() => {
    document.getElementById("root")!.textContent =
      "Could not load Karya. Check your connection and reload.";
  });
