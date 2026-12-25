import { useState } from "react";
import {
  ArrowRight,
  Eye,
  EyeOff,
  Leaf,
  LockKeyhole,
  Mail,
  ShieldCheck,
  UserRound,
} from "lucide-react";

function Login({ onLogin }) {
  const [mode, setMode] = useState("signin");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [remember, setRemember] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  function switchMode(nextMode) {
    setMode(nextMode);
    setError("");
    setSuccess("");
    setPassword("");
    setConfirmPassword("");
  }

  function readAccounts() {
    let accounts;

    try {
      accounts = JSON.parse(
        window.localStorage.getItem("agrishield_accounts") || "[]",
      );
    } catch {
      setError("Saved accounts could not be read. Please clear your browser data and try again.");
      return null;
    }

    if (!Array.isArray(accounts)) {
      setError("Saved accounts could not be read. Please clear your browser data and try again.");
      return null;
    }

    return accounts;
  }

  function handleSignUp(event) {
    event.preventDefault();
    setError("");
    setSuccess("");

    if (!name.trim() || !email.trim() || !password || !confirmPassword) {
      setError("Please fill in all the fields.");
      return;
    }

    if (password.length < 8) {
      setError("Your password must be at least 8 characters.");
      return;
    }

    if (password !== confirmPassword) {
      setError("Those passwords don't match. Please try again.");
      return;
    }

    const accounts = readAccounts();

    if (!accounts) return;

    const normalizedEmail = email.trim().toLowerCase();
    const existingAccount = accounts.find(
      (account) =>
        typeof account?.email === "string" &&
        account.email.toLowerCase() === normalizedEmail,
    );

    if (existingAccount) {
      setError("An account with this email already exists. Please sign in.");
      return;
    }

    const newAccount = {
      name: name.trim(),
      email: normalizedEmail,
      password,
    };

    try {
      window.localStorage.setItem(
        "agrishield_accounts",
        JSON.stringify([...accounts, newAccount]),
      );
    } catch {
      setError("Your account couldn't be saved. Please enable browser storage and try again.");
      return;
    }

    setMode("signin");
    setName("");
    setPassword("");
    setConfirmPassword("");
    setSuccess("Your account is ready. Sign in to continue.");
  }

  function handleSignIn(event) {
    event.preventDefault();
    setError("");
    setSuccess("");

    if (!email.trim() || !password) {
      setError("Enter your email address and password to continue.");
      return;
    }

    const accounts = readAccounts();

    if (!accounts) return;

    const normalizedEmail = email.trim().toLowerCase();
    const account = accounts.find(
      (item) =>
        typeof item?.email === "string" &&
        item.email.toLowerCase() === normalizedEmail &&
        item.password === password,
    );

    if (!account) {
      setError("That email and password don't match an account. Please try again.");
      return;
    }

    try {
      onLogin({
        name: account.name,
        email: account.email,
        remember,
      });
    } catch {
      setError("We couldn't save your sign-in on this device. Please enable browser storage and try again.");
    }
  }

  const isSignIn = mode === "signin";

  return (
    <main className="login-page">
      <section className="login-visual" aria-label="About AgriShield">
        <a className="login-visual-brand" href="/" aria-label="AgriShield home">
          <span className="login-logo">
            <ShieldCheck size={24} strokeWidth={2.2} />
          </span>
          <span>AgriShield</span>
        </a>

        <div className="login-visual-copy">
          <span className="login-eyebrow">
            <Leaf size={14} />
            FARMING IN HARMONY WITH NATURE
          </span>
          <h1>
            Protect your farm.
            <br />
            <span>Respect the wild.</span>
          </h1>
          <p>
            One place to monitor wildlife activity, understand risks, and help
            your community thrive.
          </p>
        </div>

        <div className="login-visual-footer">
          <span className="login-status-dot" />
          Smarter monitoring for a safer tomorrow
        </div>
      </section>

      <section className="login-content">
        <div className="login-card">
          <div className="login-mobile-brand">
            <span className="login-logo">
              <ShieldCheck size={22} strokeWidth={2.2} />
            </span>
            <span>AgriShield</span>
          </div>

          <div className="login-heading">
            <span className="login-kicker">
              {isSignIn ? "YOUR FARM, IN GOOD HANDS" : "GROW WITH AGRISHIELD"}
            </span>
            <h2>{isSignIn ? "Welcome back" : "Create your account"}</h2>
            <p>
              {isSignIn
                ? "Sign in to continue to your monitoring dashboard."
                : "Join us in protecting farms and the wildlife around them."}
            </p>
          </div>

          <div className="auth-tabs" role="tablist" aria-label="Account access">
            <button
              id="signin-tab"
              type="button"
              role="tab"
              aria-selected={isSignIn}
              aria-controls="auth-form"
              className={isSignIn ? "active" : ""}
              onClick={() => switchMode("signin")}
            >
              Sign in
            </button>
            <button
              id="signup-tab"
              type="button"
              role="tab"
              aria-selected={!isSignIn}
              aria-controls="auth-form"
              className={!isSignIn ? "active" : ""}
              onClick={() => switchMode("signup")}
            >
              Create account
            </button>
          </div>

          <form
            id="auth-form"
            role="tabpanel"
            aria-labelledby={isSignIn ? "signin-tab" : "signup-tab"}
            onSubmit={isSignIn ? handleSignIn : handleSignUp}
          >
            {!isSignIn && (
              <div className="login-field">
                <label htmlFor="full-name">Full name</label>
                <div className="login-input">
                  <UserRound size={18} aria-hidden="true" />
                  <input
                    id="full-name"
                    type="text"
                    placeholder="Jane Farmer"
                    value={name}
                    onChange={(event) => setName(event.target.value)}
                    autoComplete="name"
                    required
                  />
                </div>
              </div>
            )}

            <div className="login-field">
              <label htmlFor="email-address">Email address</label>
              <div className="login-input">
                <Mail size={18} aria-hidden="true" />
                <input
                  id="email-address"
                  type="email"
                  placeholder="you@example.com"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  autoComplete="email"
                  required
                />
              </div>
            </div>

            <div className="login-field">
              <label htmlFor="account-password">Password</label>
              <div className="login-input">
                <LockKeyhole size={18} aria-hidden="true" />
                <input
                  id="account-password"
                  type={showPassword ? "text" : "password"}
                  placeholder={isSignIn ? "Enter your password" : "At least 8 characters"}
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  autoComplete={isSignIn ? "current-password" : "new-password"}
                  minLength={isSignIn ? undefined : 8}
                  required
                />
                <button
                  type="button"
                  className="password-toggle"
                  onClick={() => setShowPassword((visible) => !visible)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
            </div>

            {!isSignIn && (
              <div className="login-field">
                <label htmlFor="confirm-password">Confirm password</label>
                <div className="login-input">
                  <LockKeyhole size={18} aria-hidden="true" />
                  <input
                    id="confirm-password"
                    type={showConfirmPassword ? "text" : "password"}
                    placeholder="Re-enter your password"
                    value={confirmPassword}
                    onChange={(event) => setConfirmPassword(event.target.value)}
                    autoComplete="new-password"
                    required
                  />
                  <button
                    type="button"
                    className="password-toggle"
                    onClick={() =>
                      setShowConfirmPassword((visible) => !visible)
                    }
                    aria-label={
                      showConfirmPassword
                        ? "Hide confirm password"
                        : "Show confirm password"
                    }
                  >
                    {showConfirmPassword ? (
                      <EyeOff size={18} />
                    ) : (
                      <Eye size={18} />
                    )}
                  </button>
                </div>
              </div>
            )}

            {isSignIn && (
              <label className="remember-option">
                <input
                  type="checkbox"
                  checked={remember}
                  onChange={(event) => setRemember(event.target.checked)}
                />
                <span>Remember me on this device</span>
              </label>
            )}

            {error && (
              <p className="login-message login-error" role="alert">
                {error}
              </p>
            )}
            {success && (
              <p className="login-message login-success" role="status">
                {success}
              </p>
            )}

            <button type="submit" className="login-button">
              {isSignIn ? "Sign in to AgriShield" : "Create my account"}
              <ArrowRight size={18} aria-hidden="true" />
            </button>
          </form>

          <p className="login-demo-note">
            Demo access only. Accounts are stored in this browser; connect a
            secure authentication service before production use.
          </p>

          <div className="login-footer">
            <span>AgriShield © 2026</span>
            <span>Monitor · Identify · Protect</span>
          </div>
        </div>
      </section>
    </main>
  );
}

export default Login;
