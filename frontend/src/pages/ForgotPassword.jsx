import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { KeyRound } from "lucide-react";
import api, { runApi } from "../api";
import AuthCard from "../components/AuthCard";

export default function ForgotPassword() {
  const [step, setStep] = useState(1);
  const [email, setEmail] = useState("");
  const [otp, setOtp] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  const submit = async (e, fallback, fn, onDone) => {
    e.preventDefault();
    setMessage("");
    setLoading(true);
    const res = await runApi(setError, fallback, fn);
    setLoading(false);
    if (res) onDone(res);
  };

  return (
    <AuthCard
      icon={<KeyRound size={26} />}
      title="Reset Password"
      subtitle={step === 1 ? "Enter your email to receive a 6-digit OTP" : "Enter the OTP and your new password"}
      error={error}
      message={message}
      footer={<Link to="/login">Back to Sign In</Link>}
    >
      {step === 1 ? (
        <form
          onSubmit={(e) =>
            submit(
              e,
              "Could not send reset OTP.",
              () => api.post("/auth/forgot-password/", { email: email.trim().toLowerCase() }),
              (res) => {
                setMessage(res.data.message);
                setStep(2);
              }
            )
          }
        >
          <div className="form-group">
            <label>Email Address</label>
            <input type="email" className="form-control" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" required />
          </div>
          <button type="submit" className="btn btn-primary btn-full" disabled={loading}>
            {loading ? "Sending OTP..." : "Send Reset OTP"}
          </button>
        </form>
      ) : (
        <form
          onSubmit={(e) =>
            submit(
              e,
              "Password reset failed.",
              () => api.post("/auth/reset-password/", { email: email.trim().toLowerCase(), otp: otp.trim(), new_password: newPassword }),
              () => navigate("/login")
            )
          }
        >
          <div className="form-group">
            <label>6-Digit OTP</label>
            <input type="text" className="form-control" value={otp} onChange={(e) => setOtp(e.target.value)} placeholder="123456" maxLength={6} required />
          </div>
          <div className="form-group">
            <label>New Password</label>
            <input type="password" className="form-control" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} placeholder="At least 8 characters" minLength={8} required />
          </div>
          <button type="submit" className="btn btn-primary btn-full" disabled={loading}>
            {loading ? "Resetting..." : "Reset Password"}
          </button>
        </form>
      )}
    </AuthCard>
  );
}
