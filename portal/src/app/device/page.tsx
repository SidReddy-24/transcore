import Link from "next/link";
import DeviceAuthorize from "@/components/device-authorize";

export default async function DevicePage({ searchParams }: { searchParams: Promise<{ user_code?: string }> }) {
  const params = await searchParams;
  const code = (params.user_code || "").replace(/[^0-9a-f]/gi, "").toUpperCase();
  const valid = /^[0-9A-F]{16}$/.test(code);
  return <main className="shell"><header className="topbar"><Link className="brand" href="/">TransCore</Link><Link href="/dashboard">My account</Link></header><section className="card narrow"><h1>Authorize Windows app</h1><p>Pair the TransCore app on this computer with your approved customer account.</p>{valid ? <DeviceAuthorize userCode={code} /> : <div className="notice error">Pairing code is invalid or missing. Start sign-in again from the TransCore app.</div>}</section></main>;
}
