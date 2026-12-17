import Link from "next/link";
import AuthForm from "@/components/auth-form";

export default async function LoginPage({ searchParams }: { searchParams: Promise<{ callbackURL?: string }> }) {
  const params = await searchParams;
  const callback = params.callbackURL?.startsWith("/") && !params.callbackURL.startsWith("//") ? params.callbackURL : "/dashboard";
  return <main className="shell"><header className="topbar"><Link className="brand" href="/">TransCore</Link><Link href="/register">Create account</Link></header><section className="card narrow"><h1>Log in</h1><p>Use your TransCore customer account.</p><AuthForm mode="login" callbackURL={callback} /><p className="muted">Forgot your password? <Link href="/forgot-password">Reset it</Link></p></section></main>;
}
