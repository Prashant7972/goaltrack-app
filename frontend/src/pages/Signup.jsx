import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { UserPlus } from "lucide-react";
import api, { runApi } from "../api";
import AuthCard from "../components/AuthCard";

export default function Signup() {
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    const res = await runApi(setError, "Signup failed.", () =>
      api.post("/auth/signup/", { full_name: fullName, email, password })
    );
    setLoading(false);
    if (res) navigate(`/verify-otp?email=${encodeURIComponent(email)}`);
  };

  return (
    <AuthCard
      icon={<UserPlus size={26} />}
      title="Create Account"
      subtitle="We'll send a 6-digit OTP to your email"
      error={error}
      footer={<>Already have an account? <Link to="/login">Sign in</Link></>}
    >
      <form onSubmit={handleSubmit}>
        <div className="form-group">
          <label>Full Name</label>
          <input type="text" className="form-control" value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Jane Doe" required />
        </div>
        <div className="form-group">
          <label>Email Address</label>
          <input type="email" className="form-control" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" required />
        </div>
        <div className="form-group">
          <label>Password</label>
          <input type="password" className="form-control" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="At least 8 characters" minLength={8} required />
        </div>
        <button type="submit" className="btn btn-primary btn-full" disabled={loading}>
          {loading ? "Sending OTP..." : "Sign Up"}
        </button>
      </form>
    </AuthCard>
  );
}
