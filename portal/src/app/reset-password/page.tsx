import Link from "next/link";
import ResetPasswordForm from "@/components/reset-password-form";

export default function ResetPasswordPage() {
  return <main className="shell"><header className="topbar"><Link className="brand" href="/">TransCore</Link></header><section className="card narrow"><h1>Choose a new password</h1><ResetPasswordForm /></section></main>;
}
