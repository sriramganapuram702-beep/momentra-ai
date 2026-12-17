import crypto from "node:crypto";
import { NextResponse } from "next/server";
import nodemailer from "nodemailer";

export const runtime = "nodejs";

function verifySecret(provided: string | null, expected: string): boolean {
  if (!provided || !expected) return false;
  const a = Buffer.from(provided, "utf-8");
  const b = Buffer.from(expected, "utf-8");
  if (a.length !== b.length) return false;
  return crypto.timingSafeEqual(a, b);
}

export async function POST(request: Request) {
  const expectedSecret = process.env.INTERNAL_EMAIL_SECRET || "";
  const providedSecret = request.headers.get("x-internal-email-secret");

  if (!verifySecret(providedSecret, expectedSecret)) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  }

  const smtpUser = process.env.SMTP_USER || "";
  const smtpPassword = process.env.SMTP_PASSWORD || "";
  if (!smtpUser || !smtpPassword) {
    return NextResponse.json(
      { error: "SMTP credentials not configured on Vercel" },
      { status: 503 }
    );
  }

  try {
    const body = (await request.json()) as {
      from?: string;
      to?: string;
      subject?: string;
      html?: string;
      text?: string;
    };

    if (!body.to || !body.subject || (!body.html && !body.text)) {
      return NextResponse.json({ error: "Missing email fields" }, { status: 400 });
    }

    const port = Number(process.env.SMTP_PORT || "465");
    const transporter = nodemailer.createTransport({
      host: process.env.SMTP_HOST || "smtp.gmail.com",
      port,
      secure: port === 465,
      auth: {
        user: smtpUser,
        pass: smtpPassword,
      },
    });

    await transporter.sendMail({
      from: body.from || `MOMENTRA AI <${smtpUser}>`,
      to: body.to,
      subject: body.subject,
      html: body.html,
      text: body.text,
    });

    return NextResponse.json({ ok: true });
  } catch (err) {
    const message = err instanceof Error ? err.message : "Email send failed";
    return NextResponse.json({ error: message }, { status: 502 });
  }
}
