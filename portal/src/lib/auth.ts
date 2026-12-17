import { betterAuth } from "better-auth";
import { Resend } from "resend";
import { db } from "@/lib/db";

const resend = new Resend(process.env.RESEND_API_KEY);
const baseURL = process.env.BETTER_AUTH_URL || process.env.NEXT_PUBLIC_APP_URL || "http://localhost:3000";

async function sendAuthEmail(to: string, subject: string, url: string, label: string) {
  if (!process.env.RESEND_API_KEY || !process.env.AUTH_EMAIL_FROM) {
    throw new Error("Email delivery is not configured. Set RESEND_API_KEY and AUTH_EMAIL_FROM.");
  }
  const result = await resend.emails.send({
    from: process.env.AUTH_EMAIL_FROM,
    to,
    subject,
    html: `<p>${label}</p><p><a href="${url}">Continue to TransCore</a></p><p>If you did not request this, ignore this message.</p>`,
  });
  if (result.error) throw new Error(`Email delivery failed: ${result.error.message}`);
}

export const auth = betterAuth({
  database: db,
  baseURL,
  secret: process.env.BETTER_AUTH_SECRET,
  trustedOrigins: [baseURL],
  emailAndPassword: {
    enabled: true,
    requireEmailVerification: true,
    sendResetPassword: async ({ user, url }) => {
      await sendAuthEmail(user.email, "Reset your TransCore password", url, "Use this link to reset your password.");
    },
  },
  emailVerification: {
    sendOnSignUp: true,
    autoSignInAfterVerification: true,
    sendVerificationEmail: async ({ user, url }) => {
      await sendAuthEmail(user.email, "Verify your TransCore account", url, "Verify your email address to finish creating your account.");
    },
  },
  rateLimit: {
    enabled: true,
    window: 60,
    max: 10,
  },
});
