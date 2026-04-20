import { z } from "zod";

export const loginSchema = z.object({
  email: z.string().email("Noto'g'ri email"),
  password: z.string().min(1, "Parol kiritilmadi"),
  totp_code: z.string().optional(),
});

export type LoginInput = z.infer<typeof loginSchema>;
