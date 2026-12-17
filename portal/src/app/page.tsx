import Link from "next/link";

export default function Home() {
  return <main className="shell">
    <header className="topbar"><Link className="brand" href="/">TransCore</Link><nav className="nav"><Link href="/login">Log in</Link><Link href="/register">Create account</Link></nav></header>
    <section className="card" style={{ padding: "48px 34px" }}>
      <p className="muted">Customer access</p>
      <h1>Sign in to manage your TransCore access</h1>
      <p>Create an account and request access. After TransCore staff approve it, sign in on the website to get an activation key for your Windows app.</p>
      <div className="row" style={{ marginTop: 24 }}><Link href="/register"><button>Create account</button></Link><Link href="/login"><button className="secondary">Log in</button></Link></div>
    </section>
  </main>;
}
