import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { MailCheck } from "lucide-react";
import api, { getErrorMessage } from "../api";
import { useAuth } from "../context/AuthContext";

export default function VerifyOTP() {
  const [searchParams] = useSearchParams();
  const [email, setEmail] = useState((searchParams.get("email") || "").trim().toLowerCase());
  const [otp, setOtp] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const { saveAuth } = useAuth();
  const navigate = useNavigate();

  const handleVerify = async (e) => {
    e.preventDefault();
    setError("");
    setMessage("");
    setLoading(true);
    try {
      const res = await api.post("/auth/verify-otp/", {
        email: email.trim().toLowerCase(),
        otp: otp.trim(),
      });
      await saveAuth(res.data.tokens, res.data.user);
      navigate("/organizations");
    } catch (err) {
      setError(getErrorMessage(err, "Invalid or expired OTP."));
    } finally {
      setLoading(false);
    }
  };

  const handleResend = async () => {
    setError("");
    setMessage("");
    try {
      const res = await api.post("/auth/resend-otp/", { email: email.trim().toLowerCase() });
      setMessage(res.data.message);
    } catch (err) {
      setError(getErrorMessage(err, "Could not resend OTP."));
    }
  };

  return (
    <div className="auth-wrapper">
      <div className="auth-card">
        <div className="auth-header">
          <div className="auth-logo">
            <MailCheck size={26} />
          </div>
          <h1>Verify Your Email</h1>
          <p>Enter the 6-digit OTP sent to your email</p>
        </div>
        {error && <div className="alert alert-error">{error}</div>}
        {message && <div className="alert alert-success">{message}</div>}
        <form onSubmit={handleVerify}>
          <div className="form-group">
            <label>Email Address</label>
            <input
              type="email"
              className="form-control"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>
          <div className="form-group">
            <label>6-Digit OTP</label>
            <input
              type="text"
              className="form-control"
              value={otp}
              onChange={(e) => setOtp(e.target.value)}
              placeholder="123456"
              maxLength={6}
              required
            />
          </div>
          <button type="submit" className="btn btn-primary btn-full" disabled={loading}>
            {loading ? "Verifying..." : "Verify & Continue"}
          </button>
        </form>
        <div className="auth-footer">
          Didn't receive it?{" "}
          <button
            type="button"
            onClick={handleResend}
            style={{ background: "none", border: "none", color: "var(--blue-600)", fontWeight: 600, cursor: "pointer" }}
          >
            Resend OTP
          </button>
          <div style={{ marginTop: "0.6rem" }}>
            <Link to="/login">Back to Sign In</Link>
          </div>
        </div>
      </div>
    </div>
  );
}
