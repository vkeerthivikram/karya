import { useLocation, useNavigate } from "react-router-dom";
import { AuthShell, Field, Submit, Factor } from "./AuthShell";
import React, { useState } from "react";
import { initializeApp } from "firebase/app";
import {
  getAuth,
  signInWithPopup,
  GoogleAuthProvider,
  signInWithEmailAndPassword,
  createUserWithEmailAndPassword,
  sendEmailVerification,
  sendPasswordResetEmail,
  signOut,
  multiFactor,
  TotpMultiFactorGenerator,
  getMultiFactorResolver,
  inMemoryPersistence,
  setPersistence,
} from "firebase/auth";
export let auth: any;
export function Login({ config, ready, confirming = false }) {
  const location = useLocation(),
    navigate = useNavigate();
  const register = !confirming && location.pathname === "/register";
  const [msg, M] = useState(""),
    [info, I] = useState<any>(null),
    [busy, B] = useState(false);
  async function go(e) {
    e.preventDefault();
    B(true);
    M("");
    let { email, password, code } = e.target.elements;
    let action = e.nativeEvent.submitter?.value || "Sign in";
    try {
      auth ??= getAuth(initializeApp(config));
      await setPersistence(auth, inMemoryPersistence);
      if (info?.secret) {
        await multiFactor(auth.currentUser).enroll(
          TotpMultiFactorGenerator.assertionForEnrollment(
            info.secret,
            code.value,
          ),
          "Karya",
        );
        await signOut(auth);
        I(null);
        M("Authenticator enrolled. Sign in again.");
        return;
      }
      if (info) {
        await info.resolveSignIn(
          TotpMultiFactorGenerator.assertionForSignIn(
            info.hints.find((h) => h.factorId === "totp").uid,
            code.value,
          ),
        );
        try {
          const r = await fetch("/api/session", {
            method: "POST",
            headers: {
              "X-Karya": "1",
              Authorization: "Bearer " + (await auth.currentUser.getIdToken()),
              ...(confirming ? { "X-Karya-Reauth": "1" } : {}),
            },
            body: "{}",
          });
          if (!r.ok) throw Error((await r.json()).detail || "Sign in again");
        } finally {
          I(null);
          await signOut(auth);
        }
        await ready();
        return;
      }
      if (action === "Reset password") {
        await sendPasswordResetEmail(auth, email.value);
        M("Check your inbox.");
        return;
      }
      let { user } =
        action === "Google"
          ? await signInWithPopup(auth, new GoogleAuthProvider())
          : await (
              action === "Register"
                ? createUserWithEmailAndPassword
                : signInWithEmailAndPassword
            )(auth, email.value, password.value);
      if (!user.emailVerified) {
        await sendEmailVerification(user);
        await signOut(auth);
        if (register)
          navigate("/login", { replace: true, state: location.state });
        M("Verify your email, then sign in.");
        return;
      }
      let secret = await TotpMultiFactorGenerator.generateSecret(
        await multiFactor(user).getSession(),
      );
      I({ secret });
    } catch (err: any) {
      if (err.code === "auth/multi-factor-auth-required")
        I(getMultiFactorResolver(auth, err));
      else M(err.code || err.message);
    } finally {
      B(false);
    }
  }
  return (
    <AuthShell
      title={
        info
          ? "Authenticator"
          : confirming
            ? "Confirm your identity"
            : register
              ? "Request access"
              : "Welcome back"
      }
      hint={
        info
          ? info.secret
            ? "Scan with your authenticator, then enter the six-digit code."
            : "Enter your authenticator code."
          : confirming
            ? "Sign in with the same account to finish your admin action."
            : register
              ? "Verify your email, then wait for admin approval."
              : "Sign in to your Karya workspace."
      }
    >
      <form onSubmit={go}>
        {info ? (
          <>
            {info.secret && (
              <Factor
                secret={info.secret.secretKey}
                email={auth.currentUser.email}
              />
            )}
            <label className="authField">
              Authenticator code
              <input
                name="code"
                inputMode="numeric"
                autoComplete="one-time-code"
                required
              />
            </label>
            <Submit op="Verify" busy={busy}>
              Verify
            </Submit>
          </>
        ) : (
          <>
            <Field name="email" label="Work email" />
            <Field name="password" label="Password" password />
            <Submit op={register ? "Register" : "Sign in"} busy={busy}>
              {register ? "Request access" : "Sign in"}
            </Submit>
            <button formNoValidate disabled={busy} value="Google">
              Continue with Google
            </button>
            {!confirming && (
              <section>
                <button
                  className="link"
                  type="button"
                  onClick={() =>
                    navigate(register ? "/login" : "/register", {
                      state: location.state,
                    })
                  }
                  disabled={busy}
                >
                  {register ? "Back to sign in" : "Register"}
                </button>
                <button
                  className="link"
                  formNoValidate
                  value="Reset password"
                  disabled={busy}
                >
                  Reset password
                </button>
              </section>
            )}
          </>
        )}
        {msg && <p role="status">{msg}</p>}
      </form>
    </AuthShell>
  );
}
