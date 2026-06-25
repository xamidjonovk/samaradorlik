import { cookies } from "next/headers";
import { redirect } from "next/navigation";

export default async function RootPage() {
  const jar = await cookies();
  const hasSession = !!jar.get("refresh_token")?.value;
  redirect(hasSession ? "/dashboard" : "/login");
}
