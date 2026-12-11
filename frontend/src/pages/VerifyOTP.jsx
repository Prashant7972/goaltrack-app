import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { MailCheck } from "lucide-react";
import api, { runApi } from "../api";
import { useAuth } from "../context/AuthContext";
import AuthCard from "../components/AuthCard";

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
    setMessage("");
    setLoading(true);
    await runApi(setError, "Invalid or expired OTP.", async () => {
      const res = await api.post("/auth/verify-otp/", {
        email: email.trim().toLowerCase(),
        otp: otp.trim(),
      });
      await saveAuth(res.data.tokens, res.data.user);
      navigate("/organizations");
    });
    setLoading(false);
  };

  const handleResend = () => {
    setMessage("");
    runApi(setError, "Could not resend OTP.", async () => {
      const res = await api.post("/auth/resend-otp/", { email: email.trim().toLowerCase() });
      setMessage(res.data.message);
    });
  };

  return (
    <AuthCard
      icon={<MailCheck size={26} />}
      title="Verify Your Email"
      subtitle="Enter the 6-digit OTP sent to your email"
      error={error}
      message={message}
      footer={
        <>
          Didn't receive it?{" "}
          <button type="button" onClick={handleResend} style={{ background: "none", border: "none", color: "var(--blue-600)", fontWeight: 600, cursor: "pointer" }}>
            Resend OTP
          </button>
          <div style={{ marginTop: "0.6rem" }}>
            <Link to="/login">Back to Sign In</Link>
          </div>
        </>
      }
    >
      <form onSubmit={handleVerify}>
        <div className="form-group">
          <label>Email Address</label>
          <input type="email" className="form-control" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </div>
        <div className="form-group">
          <label>6-Digit OTP</label>
          <input type="text" className="form-control" value={otp} onChange={(e) => setOtp(e.target.value)} placeholder="123456" maxLength={6} required />
        </div>
        <button type="submit" className="btn btn-primary btn-full" disabled={loading}>
          {loading ? "Verifying..." : "Verify & Continue"}
        </button>
      </form>
    </AuthCard>
  );
}
