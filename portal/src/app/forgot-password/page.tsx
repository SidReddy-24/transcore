import Link from "next/link";
import ForgotPasswordForm from "@/components/forgot-password-form";

export default function ForgotPasswordPage() {
  return <main className="shell"><header className="topbar"><Link className="brand" href="/">TransCore</Link><Link href="/login">Log in</Link></header><section className="card narrow"><h1>Reset password</h1><p>We’ll email a reset link if the address belongs to an account.</p><ForgotPasswordForm /></section></main>;
}
