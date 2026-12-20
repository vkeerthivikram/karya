import { Plane } from "./Character";
import { lazy, Suspense, useState } from "react";
import {
  Moon,
  Sun,
  Eye,
  EyeOff,
  LockKeyhole,
  Mail,
  ShieldCheck,
  ArrowRight,
} from "lucide-react";
const QRCodeSVG = lazy(() =>
  import("qrcode.react").then((module) => ({ default: module.QRCodeSVG })),
);
export function ThemeButton() {
  return (
    <button
      type="button"
      className="themeSwitch"
      aria-label="Theme"
      title="Switch light or dark mode"
      onClick={() => {
        const dark = document.documentElement.classList.toggle("dark");
        try {
          localStorage.setItem("theme", dark ? "dark" : "light");
        } catch {
          // Storage may be disabled. Keep the choice for this document.
        }
      }}
    >
      <Moon />
      <Sun />
    </button>
  );
}
export function Brand() {
  return (
    <div className="brand">
      <i aria-hidden="true" />
      Karya
    </div>
  );
}
export function AuthShell({ children, title, hint, step = 0 }) {
  return (
    <div className="entrance">
      <div className="entryLeft">
        <Brand />
        <ThemeButton />
        <div className="entryBody">
          <div className="entryMark" aria-hidden="true">
            <Plane />
          </div>
          <h1>
            {title === "Welcome back" ? (
              <>
                Welcome <em>back</em>
              </>
            ) : (
              title
            )}
          </h1>
          <p>{hint}</p>
          {!!step && (
            <ol className="steps" aria-label="Setup progress">
              {["Admin account", "Authenticator"].map((label, i) => (
                <li
                  key={label}
                  aria-current={step === i + 1 ? "step" : undefined}
                  className={step >= i + 1 ? "reached" : ""}
                >
                  <span>{i + 1}</span>
                  {label}
                </li>
              ))}
            </ol>
          )}
          {children}
        </div>
        <div className="trust">
          <ShieldCheck />
          Authenticator verification required
        </div>
      </div>
      <div className="valley" aria-hidden="true" />
    </div>
  );
}
export function Field({
  name,
  label,
  password = false,
  newPassword = false,
  locked = false,
}) {
  const [show, set] = useState(false);
  return (
    <label className="authField">
      {label}
      <span>
        {password ? <LockKeyhole /> : <Mail />}
        <input
          placeholder={
            password
              ? newPassword
                ? "At least 12 characters"
                : "Enter your password"
              : "name@company.com"
          }
          name={name}
          type={password ? (show ? "text" : "password") : "email"}
          autoComplete={
            password
              ? newPassword
                ? "new-password"
                : "current-password"
              : "email"
          }
          minLength={password && newPassword ? 12 : undefined}
          maxLength={password ? 128 : 254}
          required
          readOnly={locked}
        />
        {password && (
          <button
            type="button"
            aria-label={(show ? "Hide " : "Show ") + label.toLowerCase()}
            onClick={() => set(!show)}
          >
            {show ? <EyeOff /> : <Eye />}
          </button>
        )}
      </span>
    </label>
  );
}
export function Factor({ secret, email }) {
  const uri =
    "otpauth://totp/Karya:" +
    encodeURIComponent(email) +
    "?secret=" +
    secret +
    "&issuer=Karya";
  return (
    <div className="factor">
      <Suspense fallback={<span role="status">Preparing QR code…</span>}>
        <QRCodeSVG value={uri} size={144} marginSize={2} />
      </Suspense>
      <details>
        <summary>Enter the setup key manually</summary>
        <code>{secret}</code>
      </details>
    </div>
  );
}
export function Submit({ op, busy, children }) {
  return (
    <button value={op} className="primary enter" disabled={busy}>
      {busy ? "Please wait…" : children}
      <ArrowRight />
    </button>
  );
}
