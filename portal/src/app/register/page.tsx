import Link from "next/link";
import AuthForm from "@/components/auth-form";

export default async function RegisterPage({ searchParams }: { searchParams: Promise<{ callbackURL?: string }> }) {
  const params = await searchParams;
  const callback = params.callbackURL?.startsWith("/") && !params.callbackURL.startsWith("//") ? params.callbackURL : "/dashboard";
  return <main className="shell"><header className="topbar"><Link className="brand" href="/">TransCore</Link><Link href="/login">Log in</Link></header><section className="card narrow"><h1>Create your account</h1><p>Verify your email. TransCore staff will review your access request and set the demo term.</p><AuthForm mode="register" callbackURL={callback} /></section></main>;
}
